#from biobank.adapters.mqtt_eventpublisher import HiveMQTTClient
import paho.mqtt.client as mqtt
from loguru import logger
import threading
from threading import Thread
import pykka
from unsbiobank.service_layer import handlers, unit_of_work, messagebus, config
from unsbiobank.domain import events, commands
import time
from mqtt_spb_wrapper import MqttSpbPayload, MqttSpbEntityDevice
import datetime

#TODO: create config.py to gather username/password and spb edge node information

#Subscribing for messages to MQTT HiveMQ using the REDIS style connector 
class HiveMQSubscribe(pykka.ThreadingActor):
    #which job we use and how to process message from that answer 
    def __init__(self, broker_address, port, development = True, bus = None):
        super().__init__()
        conf = config.configfile["dev"] #TODO: change depending on where application is placed
        if not conf["mqtt_redis"]["password"] == "":
            self.client.username_pw_set(conf["mqtt_redis"]["username"], conf["mqtt_redis"]["password"])
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.bus = bus
        logger.info("initializing MQTT subscriber")
        self.client.connect(broker_address, port,  60)
        
        
        self.DECODE_PAYLOAD = True #enable/disable payload
        # Create the spB entity object - namespace/group_id/message_type/edge_node_id/[device_id]
        # group_name = "ignition"
        # edge_node_name = "unsbiobank"
        # device_name = "LiconicAPI"
        _debug = True
        device = MqttSpbEntityDevice(conf["mqtt_redis"]["group_name"], \
            conf["mqtt_redis"]["edge_node"], \
                conf["mqtt_redis"]["device"], _debug)
        logger.info(device)
        
        self._payload_parser = MqttSpbPayload()
        
        if development:
            self.client.subscribe("biobank/dev/#") #replace path at some point
        else:
            self.client.subscribe("biobank/prod/#")
            
        logger.info(f"initializing subscriber at: {threading.current_thread()}")
        # thread1 = threading.Thread(target=self.run(), name="runThread")
        # thread1.start()
        self.run()
    
    def on_receive(self):
        logger.info("You are subscribed to the MQTT broker")
        
    def on_connect(self, client, userdata, flags, rc):
        logger.info("Connected with result code " + str(rc))
        
    def on_message(self, client, userdata, msg):        
        _data = ""
        if self.DECODE_PAYLOAD:
            try:
                _data = str(self._payload_parser.parse_payload(msg.payload))
                print("RECEIVED PAYLOAD: \n" + datetime.datetime.utcnow().isoformat() + " " + msg.topic + "\n\t\t" + _data)
            except:
                pass
        
        decodemsg = str(msg.payload.decode())
        self.handle_message(decodemsg)
        
    def run(self):
        logger.info(threading.current_thread())
        self.client.loop_start()
        
    def handle_message(self, msg):
        logger.info(f"Handling message: {msg}")
        logger.info(f"subscriber handler starting at: {threading.current_thread()}")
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
        
    
#clientsub = HiveMQSubscribe("tarpmpdapp03d", 1883)
