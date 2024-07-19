#from biobank.adapters.mqtt_eventpublisher import HiveMQTTClient
#import paho.mqtt.client as mqtt
from loguru import logger
import threading
from threading import Thread
import pykka
from unsbiobank.service_layer import handlers, unit_of_work, messagebus, config
from unsbiobank.domain import events, commands
import time
from mqtt_spb_wrapper import MqttSpbPayload, MqttSpbEntityDevice, MqttSpbEntityEdgeNode, MqttSpbEntityScada
import datetime
import json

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
        
        #only using this to simulate NCMD messages for pytests/development
        self.devscada = MqttSpbEntityScada(self.conf["mqtt_redis"]["group_name"], \
            "devscada", True)
        
        self.app.on_connect = self.on_connect
        self.app.on_message = self.on_message
        self.app.on_command = self.on_command
        self.bus = bus
        logger.info("initializing MQTT subscriber")
            
        # Create the parser for messages from spB entity object - namespace/group_id/message_type/edge_node_id/[device_id]        
        self.DECODE_PAYLOAD = True #enable/disable payload
        self._payload_parser = MqttSpbPayload()
        self.run()
        
    def run(self):
        logger.info(f"initializing subscriber at: {threading.current_thread()}")
        #we will run connections for devices and edge node here:
        _connected = []
        while not _connected:
            _connected.append( self.app.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            _connected.append( self.liconicapi1.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            _connected.append( self.liconicapi2.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            _connected.append( self.devscada.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            
            if False in _connected:
                logger.info(" ERROR: no connection made.  Trying again: ")
            time.sleep(1.5)
        #setting up command/data/attribute metrics for messages
        self.app.commands.set_value("STXRequest", '')
        self.liconicapi1.data.set_value("Response", "")
        self.liconicapi2.data.set_value("Response", "")
        self.liconicapi1.attributes.set_value("Info", "") #using this for other metadata outside of a request response
        self.liconicapi2.attributes.set_value("Info", "")
        
        # self.app.publish_birth()
        # self.liconicapi1.publish_birth()
        # self.liconicapi2.publish_birth()
        
        
    def on_connect(self, rc):
        logger.info("You are subscribed to the MQTT broker")
        logger.info("Connected with result code " + str(rc))
    
    # ---------------------------------------------------------------
    #     MQTT Subscriber functions
    # ---------------------------------------------------------------
    #TODO: use this to process as ndata/ddata messages
    def on_message(self, topic, msg):        
        _data = ""
        logger.info(topic)
        if "NCMD" in str(topic): 
            return None
        if self.DECODE_PAYLOAD:
            # try:
            #     logger.info(msg)
            #     if not isinstance(msg, str):
            #         _data = str(self._payload_parser.parse_payload(msg.payload))
            #     else:
            _data = msg if isinstance(msg, str) else json.dumps(msg) #covers dictionary cmds
            print("RECEIVED PAYLOAD: \n" + datetime.datetime.utcnow().isoformat() + " " + str(topic) + "\n\t\t" + _data)
            # except:
            #     pass
        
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
        if device == 1:
            self.liconicapi1.data.set_value("Response", msg)
            self.liconicapi1.publish_data()
        elif device == 2:
            self.liconicapi2.data.set_value("Response", msg)
            self.liconicapi2.publish_data()
        else:
            logger.error("Issue handling response. This should not happen.")
            return 
    
    def publish_custom_cmd(self, msg):
        self.devscada.publish_command_edge_node(self.conf["mqtt_redis"]["edge_node"], msg)  
     
    # publishing NCMD data messages
    def publish_spb_import(self):
        #how command is constructed: make a dictionary for the metrics of the payload
        #first item would be the name of the command itself followed by its value as a string
        #STXRequest to be changed in future
        json_struct = {
            "STXRequest": '''{
                "Command": {
                    "Cmd": "StorePlate",
                    "User": "ADMIN1",
                    "Partition": "Storage11",
                    "Transferstation": "1"
                },
                "Plates": [
                    {
                    "PltBCR": "00900940",
                    "PltMat": "Serum",
                    "PltTPos": [{
                        "PX": "1",
                        "PY": "1",
                        "PYA": "A",
                        "PTV": "1",
                        "TbBCR": "0090094011"
                    }],
                    "PltType": "0.5ml"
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
                    "User": "ADMIN1",
                    "Transferstation": "1",
                    "PltType": "0.5ml", 
                    "Parameters": [{
                        "Parameter": "Target Partition",
                        "Value": "Storage11"
                    }]
                },
                "Plates": {
                    "PltBCR": "00900939"
                }
            }'''
            }      
        
        self.devscada.publish_command_edge_node(self.conf["mqtt_redis"]["edge_node"], json_struct)
    
    def publish_spb_pick(self):
        json_struct = {
            "STXRequest": '''{
                "Command": {
                    "ID": "20201",
                    "Cmd": "PickTubes",
                    "User": "ADMIN1",
                    "PltType" : "0.5ml", 
                    "Parameters": [{
                        "Parameter": "Target Partition",
                        "Value": "Storage11"
                    },
                    {
                        "Parameter": "Source Partition",
                        "Value": "Interface11"
                    },
                    {
                        "Parameter": "Consolidation"
                    }
                    ]
                },
                "Tubes": [{
                        "Tube": "0090093911",
                        "PlateBCR": "00900939",
                        "PltTPos": {
                            "PX": "1",
                            "PY": "1",
                            "PYA": "A"
                        },
                        "PltType": "FluidX 0.5ml"
                    }
                    ],
                "Plates": {
                    "PltType": "0.5ml"
                }
            }'''
        }
        
        self.devscada.publish_command_edge_node(self.conf["mqtt_redis"]["edge_node"], json_struct)
#clientsub = HiveMQSubscribe("tarpmpdapp03d", 1883)
