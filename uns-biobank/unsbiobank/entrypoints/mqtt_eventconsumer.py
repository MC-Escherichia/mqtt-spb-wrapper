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
    #which job we use and how to process message from that answer 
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
        
        self.devscada = MqttSpbEntityScada(self.conf["mqtt_redis"]["group_name"], \
            "devscada", True)
        
        # self.app = mqtt.Client()
        self.app.on_connect = self.on_connect
        self.app.on_message = self.on_message
        self.app.on_command = self.on_command
        self.bus = bus
        logger.info("initializing MQTT subscriber")
        #self.app.connect(conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"], 60)
        
        self.DECODE_PAYLOAD = True #enable/disable payload
        # Create the spB entity object - namespace/group_id/message_type/edge_node_id/[device_id]        
        
        self._payload_parser = MqttSpbPayload()
        
        # if development:
        #     self.app.subscribe("biobank/dev/#") #replace path at some point
        # else:
        #     self.app.subscribe("biobank/prod/#")
            
        logger.info(f"initializing subscriber at: {threading.current_thread()}")

        self.run()
        
    def run(self):
        #we will run connections for devices and edge node here:
        logger.info(threading.current_thread())
        _connected = []
        while not _connected:
            _connected.append( self.app.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            _connected.append( self.liconicapi1.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            _connected.append( self.liconicapi2.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            _connected.append( self.devscada.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"],  self.conf["mqtt_redis"]["username"],  self.conf["mqtt_redis"]["password"]) )
            
            if False in _connected:
                logger.info(" ERROR: no connection made.  Trying again: ")
            time.sleep(1.5)
        self.app.commands.set_value("STXRequest", '')
        self.app.publish_birth()
        
        #self.app.loop_start()
    
    # def on_receive(self):
    #     logger.info("You are subscribed to the MQTT broker")
        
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
        self.handle_message(decodemsg)
    
    #TODO: take ncmd/dcmd requests from Hivemq (use for moving into bus/events.py)
    def on_command(self, payload):
        print(f"Received CMD: {payload}")
        for cmd in payload['metrics']:
            name = cmd["name"]
            value = cmd["value"]
            
            if name == "request" and value:
                logger.info(value)
                self.handle_message(value) #sending command's request json to handle for bus    
    
    def handle_message(self, msg):
        logger.info(f"Handling message: {msg}")
        logger.info(f"subscriber handler starting at: {threading.current_thread()}")
        msgcompact = ''.join(msg.split()).lower()
        #msgcompact = ''.join(msg["metrics"][0]["stringValue"].split()).lower()
        
        #need to figure out how to determine MQTT request to event request type:
        # if  'storeplate' in msgcompact: #import one plate
        #     self.bus.tell(events.ImportRequest(None, None, []).from_json(msg))
        #     #self.bus.handle(events.ImportRequest(None, None, []).from_json(msg))
        # elif 'retrieveplate' in msgcompact: #export one plate
        #     self.bus.tell(events.ExportRequest(None, None).from_json(msg))
        # elif 'picktube' in msgcompact:
        #     self.bus.tell(events.PickRequest().from_json(msg))
        # else:
        #     logger.info("no command found, skipping handling msg - ")
        # return
        
    # ---------------------------------------------------------------
    #     MQTT Publisher functions
    # ---------------------------------------------------------------   
    #tests publishing n/d data messages
    def publish_spb_message(self):
        #how command is constructed: make a dictionary for the metrics of the payload
        #first item would be the 
        json_struct = {
            "STXRequest": '''{
                "Command": {
                    "Cmd": "StorePlate",
                    "User": "ADMIN",
                    "Partition": "Storage11",
                    "Transferstation": "1"
                },
                "Plates": [
                    {
                    "PltBCR": "00900939",
                    "PltMat": "Serum",
                    "PltTPos": [{
                        "PX": "1",
                        "PY": "1",
                        "PYA": "A",
                        "PTV": "1",
                        "TbBCR": "0090093911"
                    }],
                    "PltType": "0.5ml"
                }
                ]
            }'''
        }
        #need to set a command value message:
        # self.app.commands.set_value("STXRequest", '')
        self.devscada.publish_command_edge_node(self.conf["mqtt_redis"]["edge_node"], json_struct)  
        # self.app.publish_command_device(self.conf["liconicapi1"]["hostname"], json_struct)
    
    def publish_spb_import(self):
        
        
        pass
    
#clientsub = HiveMQSubscribe("tarpmpdapp03d", 1883)
