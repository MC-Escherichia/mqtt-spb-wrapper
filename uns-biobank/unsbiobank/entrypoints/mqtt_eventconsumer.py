#from biobank.adapters.mqtt_eventpublisher import HiveMQTTClient
#import paho.mqtt.client as mqtt
from loguru import logger
import threading
from threading import Thread
import pykka
from unsbiobank.service_layer import handlers, unit_of_work, messagebus, config
from unsbiobank.domain import events, commands, util
import time
from mqtt_spb_wrapper import MqttSpbEntityEdgeNodeWithDevices, MqttSpbPayload, MqttSpbEntityEdgeNode, MqttSpbEntityDevice, MqttSpbEntityScada
import datetime
import json
from dataclasses import asdict
from icecream import ic
import funcy

#TODO: create self.config.py to gather username/password and spb edge node information

#Subscribing for messages to MQTT HiveMQ using the REDIS style connector 
class HiveMQSubscribe():

    def __init__(self, broker_address, port, development = True, bus = None):
        super().__init__()
        self.conf = config.configfile["dev"] #TODO: change depending on where application is placed
        
        self.app = MqttSpbEntityEdgeNode(spb_group_name = self.conf["mqtt_redis"]["group_name"],
                               spb_eon_name = self.conf["mqtt_redis"]["edge_node"],
                               debug_info = True) #debug is true
        self.liconicapi1 = MqttSpbEntityDevice(self.conf["mqtt_redis"]["group_name"], \
            self.conf["mqtt_redis"]["edge_node"], \
                self.conf["liconicapi1"]["hostname"], True)
        self.liconicapi2 = MqttSpbEntityDevice(self.conf["mqtt_redis"]["group_name"], \
            self.conf["mqtt_redis"]["edge_node"], \
                self.conf["liconicapi2"]["hostname"], True)
        
        #making rest of devices for hostname TTLSWNPR149153 for statuses
        #setattr(x, 'foo', 123) is equivalent to x.foo = 123
        #setattr(self, )
        self.devices = ["Interface11", "Storage11", "TubePicker11", "Interface12", "Storage12", "TubePicker12", "Lift", \
            "Interface21", "Storage21", "TubePicker21", "Interface22", "Storage22", "TubePicker22"
            ]
        
        for device in self.devices:
            setattr(self, device.lower(), \
                MqttSpbEntityDevice(self.conf["mqtt_redis"]["group_name"], \
                    self.conf["mqtt_redis"]["edge_node"], \
                        device if "Lift" == device else device, True) #_153 is for the first hostname need to do second one still
                )
        
        #only using this to simulate NCMD messages for pytests/development
        self.devscada = MqttSpbEntityScada(self.conf["mqtt_redis"]["group_name"], \
            "devscada", True)
        
        #TODO: web socket information to be published as DDATA make a new setup for that
        #TODO: we will need to figure out how to send specific information per device as DDATA
        # some devices need to be made per biobank to cover interface 11, storage 11, etc
        
        
        self.app.on_connect = self.on_connect
        self.app.on_message = self.on_message
        self.app.on_command = self.on_command
        self.app.on_disconnect = self.on_disconnect
        self.bus = bus
        logger.info("initializing MQTT subscriber")
            
        # Create the parser for messages from spB entity object - namespace/group_id/message_type/edge_node_id/[device_id]        
        self.DECODE_PAYLOAD = True #enable/disable payload
        self._payload_parser = MqttSpbPayload()
        self.run()
    
    #DO NOT use this function in production. only in dev to check for bdseq or seq!
    def preview_birth(self, node):
        logger.info(node.deserialize_payload_birth(node.serialize_payload_birth()))
        return
    
    def connect_all_nodes(self):
        _connected = []
        while not _connected:
            _connected.append( self.app.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"], timeout = 60) )
            _connected.append( self.devscada.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            _connected.append( self.liconicapi1.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            _connected.append( self.liconicapi2.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            
            for device in self.devices:
                dev = getattr(self, device.lower())
                _connected.append(dev.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]))
            logger.info(_connected)
            if False in _connected:
                _connected = []
                logger.warning("One or more devices is not connected yet. Trying agian")
                time.sleep(1)
    
    def run(self):
        logger.info(f"initializing subscriber at: {threading.current_thread()}")

        # _connected = []
        # while not _connected:
        #     _connected.append( self.app.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"], timeout = 60) )
        #     _connected.append( self.devscada.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
        #     _connected.append( self.liconicapi1.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
        #     _connected.append( self.liconicapi2.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            
        #     for device in self.devices:
        #         dev = getattr(self, device.lower())
        #         _connected.append(dev.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]))
        #     logger.info(_connected)
        #     if False in _connected:
        #         _connected = []
        #         logger.warning("One or more devices is not connected yet. Trying agian")
        #         time.sleep(1)
 
        #setting up command/data/attribute metrics for messages
        self.app.commands.set_value("STXRequest", "{ }")
        self.app.commands.set_value("Node Control/Rebirth", False)
        
        # self.app.data.set_value("CmdResponse", "0")
        
        self.devscada.commands.set_value("unsbiobank", "{ } ")
        
        #all possible titles of metric should be made in array:
        for title in ["CmdResponse", "Heartbeat", "Queue_Length", "Last_Job_Sent", "Last_Job_Status"]:
                self.liconicapi1.data.set_value(title, "0")
                self.liconicapi2.data.set_value(title, "0")
        
        
        for device in self.devices: #take ws device tags and publish val as null
            dev = getattr(self, device.lower())
            for item in ["init", "busy", "ready", "error", "door", "disabled"]:
                dev.data.set_value(item, 0)
            # logger.info(dev)
            # dev.publish_birth()
        
        self.connect_all_nodes()
        
        logger.info(self.app)
        self.app.publish_birth(QoS = 0)
        #self.app.publish_data(send_all = True)
        while True:
            if self.app.is_birth_published:
                break
        time.sleep(.2)
        
        #self.preview_birth(self.devscada)
        self.devscada.publish_birth()
        self.liconicapi1.publish_birth()
        self.liconicapi2.publish_birth()
        for device in self.devices:
            dev = getattr(self, device.lower())
            dev.publish_birth()
        
    def on_connect(self, rc):
        logger.info("You are subscribed to the MQTT broker")
        logger.info("Connected with result code " + str(rc))
        
    def on_disconnect(self, rc):
        logger.warning("Restarting the SPB client:")
        
            
    # ---------------------------------------------------------------
    #     MQTT Subscriber functions
    # ---------------------------------------------------------------
    #TODO: use this to process as ndata/ddata messages
    def on_message(self, topic, msg):        
        _data = ""
        logger.info(msg)
        logger.info(str(topic))
        if str(topic) == "spBv1.0/"+self.conf["mqtt_redis"]["group_name"] + "/NCMD/unsbiobank":                
            cmds = msg["metrics"]
            logger.info(cmds)
            rebirthcmd = funcy.first(funcy.where(cmds, name = "Node Control/Rebirth" ))
            ic(rebirthcmd)
            if rebirthcmd is not None and rebirthcmd["value"]:
                
                logger.info("Republishing node birth now: ")
                logger.info(self.app.get_dictionary())
                # self.app.disconnect()
                # self.app.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"], timeout = 60)
                #self.preview_birth(self.app)
                self.app.publish_birth()
                # time.sleep(.3)
                self.liconicapi1.publish_birth()
                self.liconicapi2.publish_birth()
                for device in self.devices: #take ws device tags and publish val as null
                    dev = getattr(self, device.lower())
                    dev.publish_birth()
                    
        if "NCMD" in str(topic): 
            return None
        
        if self.DECODE_PAYLOAD:
            _data = msg if isinstance(msg, str) else json.dumps(msg) #covers dictionary cmds
            print("RECEIVED PAYLOAD: \n" + datetime.datetime.utcnow().isoformat() + " " + str(topic) + "\n\t\t" + _data)
        
        decodemsg = str(_data)
        self.handle_message(decodemsg, False)
    
    #TODO: take ncmd/dcmd requests from Hivemq (use for moving into bus/events.py)
    def on_command(self, payload):
        print(f"Received CMD: {payload}")
        for cmd in payload['metrics']:
            name = cmd["name"]
            value = cmd["value"]
            
            if name == "STXRequest" and value:
                logger.info(value)
                self.handle_message(value, True) #sending command's request json to handle for bus    
    
    def handle_message(self, msg, iscommand):
        logger.info(f"Handling message: {msg}")
        logger.info(f"subscriber handler starting at: {threading.current_thread()}")
        if iscommand:
            msgcompact = ''.join(msg.split()).lower()
            
            #need to figure out how to determine MQTT request to event request type:
            if  'storeplate' in msgcompact: #import one plate
                self.bus.tell(events.ImportRequest(None, None, []).from_json(msg))
                #self.bus.handle(events.ImportRequest(None, None, []).from_json(msg))
            elif 'retrieveplate' in msgcompact: #export one plate
                self.bus.tell(events.ExportRequest(None, None).from_json(msg))
            elif 'picktube' in msgcompact:
                self.bus.tell(events.PickRequest().from_json(msg))
            else:
                logger.info("no command found, skipping handling msg - ")
            return
        
        
    # ---------------------------------------------------------------
    #     MQTT Publisher functions
    # ---------------------------------------------------------------  
    
    # publishing responses back to hivemq as DDATA
    def publish_response(self, msg, device = None):
        #self.app.data.set_value("CmdResponse", msg)
        # self.app.publish_data(send_all = True)
        if device == 1:
            self.liconicapi1.data.set_value("CmdResponse", msg)
            self.liconicapi1.publish_data(send_all = True)
        elif device == 2:
            self.liconicapi2.data.set_value("CmdResponse", msg)
            self.liconicapi2.publish_data(send_all = True)
        else:
            logger.error("Issue handling response. This should not happen.")
            return 
        
        
        
    def publish_status(self, evt: events.BiobankStatusChange, device = None):
        dict = asdict(evt) 
        for key, val in dict.items():  
            if key != "device" or key != "hostname":
                equip = getattr(self, evt.device.lower()) #getting self.<device> variable
                if equip is not None:
                    
                    if not evt.ready == None and ("Interface" in evt.device or "Storage" in evt.device or "TubePicker" in evt.device):
                        d = equip.get_dictionary()
                        logger.info(d)
                        for datatag in d["data"]:
                            if "name" in datatag and datatag["name"] == "ready":
                                sys_device = getattr(self, "liconicapi" + str(device)) #gets liconicapi1/2
                                prev = datatag["value"] #if busy is 0, done/free is 1
                                if evt.ready == 1 and prev == 0:
                                    sys_device.data.set_value("Last_Job_Status", "Success")
                                    sys_device.publish_data(send_all=True)
                                elif evt.ready == 0 and prev == 1:
                                    sys_device.data.set_value("Last_Job_Status", "Busy")
                                    sys_device.publish_data(send_all=True)
                                elif evt.ready == 1 and prev == 1:
                                    sys_device.data.set_value("Last_Job_Status", "Waiting for Job")
                                    #sys_device.publish_data(send_all=True)
                                elif evt.ready == 0 and prev == 0:
                                    logger.info(prev)
                                    logger.info(evt.ready)
                                    sys_device.data.set_value("Last_Job_Status", "Waiting to complete job")
                                    sys_device.publish_data(send_all=True)
                                else: #TODOonly happens when evt.ready is None 
                                    break
                    
                    equip.data.set_value(key, val)
                    #equip.publish_birth()
                    equip.publish_data(send_all = True)
                
    
    def publish_custom_cmd(self, msg):
        self.devscada.publish_command_edge_node(self.conf["mqtt_redis"]["edge_node"], msg)  
        
    def publish_heartbeat_dev(self, ctr, device):
        if self.app.is_birth_published:
            if device == 1:
                self.liconicapi1.data.set_value("Heartbeat", str(ctr))
                # self.liconicapi1.publish_birth()
                # self.preview_birth(self.liconicapi1)
                self.liconicapi1.publish_data(send_all = True)
            elif device == 2:
                self.liconicapi2.data.set_value("Heartbeat", str(ctr))
                # self.liconicapi2.publish_birth()
                self.liconicapi2.publish_data(send_all = True)
            else:
                logger.error("Incorrect device chosen.  This should not happen!")
            return
     
    def publish_queue_data(self, queuelen, device, jobid):
        logger.info("checking if queue data is being posted here")
        if device == 1: #for .5ml plttype commands
            self.liconicapi1.data.set_value("Queue_Length", str(queuelen))
            self.liconicapi1.data.set_value("Last_Job_Sent", jobid)
            # self.liconicapi1.publish_birth()
            self.liconicapi1.publish_data(send_all = True)
        elif device == 2: #for 1.9ml plttype commands
            self.liconicapi2.data.set_value("Queue_Length", str(queuelen))
            self.liconicapi2.data.set_value("Last_Job_Sent", jobid)
            #self.liconicapi2.data.set_value("Last_Job_Sent", util.nearest_second()) #TODO: do we want the jobid for last job OR the time it was sent?
            # self.liconicapi2.publish_birth()
            self.liconicapi2.publish_data(send_all = True)
        else:
            logger.error("Incorrect hostname set! Should not happen.")
        
    # publishing NCMD data messages
    def publish_spb_import(self):
        #how command is constructed: make a dictionary for the metrics of the payload
        #first item would be the name of the command itself followed by its value as a string
        #STXRequest to be changed in future
        json_struct = {
            "STXRequest": '''{
                "Command": {
                    "Cmd": "StorePlate",
                    "User": "PMPDBiobank_user",
                    "Partition": "Test_21",
                    "Transferstation": "1"
                },
                "Plates": [
                    {
                    "PltBCR": "00900943",
                    "PltMat": "Serum",
                    "PltTPos": [{
                        "PX": "1",
                        "PY": "1",
                        "PYA": "A",
                        "PTV": "2",
                        "TbBCR": "0090094311"
                    }],
                    "PltType": "1.9ml"
                }
                ]
            }'''.replace("\n", '')
        }
        #sample type: protein lot, upstream/downstream sample name as replacement for partition
        #want to store sample types in layout of the biobank
        #need mapping of sample type to partition
        #need to publish a command value message:
        self.devscada.publish_command_edge_node(self.conf["mqtt_redis"]["edge_node"], json_struct)  
    
    def publish_spb_export(self):
        json_struct = {
            "STXRequest": '''{
                "Command": {
                    "Cmd": "RetrievePlate",
                    "User": "PMPDBiobank_user",
                    "Transferstation": "1",
                    "PltType": "1.9ml", 
                    "Parameters": [{
                        "Parameter": "Target Partition",
                        "Value": "Test_21"
                    }]
                },
                "Plates": {
                    "PltBCR": "00900941"
                }
            }'''
            }      
        
        self.devscada.publish_command_edge_node(self.conf["mqtt_redis"]["edge_node"], json_struct)
    
    def publish_spb_pick(self):
        json_struct = {
            "STXRequest": '''{
                "Command": {
                    "Cmd": "PickTubes",
                    "User": "PMPDBiobank_user",
                    "PltType" : "1.9ml",  
                    "Parameters": [{
                        "Parameter": "Target Partition",
                        "Value": "Interface_21"
                    },
                    {
                        "Parameter": "Source Partition",
                        "Value": "Test_21"
                    },
                    {
                        "Parameter": "Consolidation"
                    }
                    ]
                },
                "Tubes": [{
                        "Tube": "0090094311",
                        "PlateBCR": "00900943",
                        "PltTPos": {
                            "PX": "1",
                            "PY": "2",
                            "PYA": "A"
                        },
                        "PltType": "1.9ml"
                    }
                    ]
            }'''
        }
        
        self.devscada.publish_command_edge_node(self.conf["mqtt_redis"]["edge_node"], json_struct)
#clientsub = HiveMQSubscribe("tarpmpdapp03d", 1883)
