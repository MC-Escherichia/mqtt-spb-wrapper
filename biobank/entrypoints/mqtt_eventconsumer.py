#from biobank.adapters.mqtt_eventpublisher import HiveMQTTClient
import paho.mqtt.client as mqtt
from loguru import logger
import threading
# from biobank.service_layer import handlers, unit_of_work, messagebus
# from biobank.domain import events, commands

#Subscribing for messages to MQTT HiveMQ using the REDIS style connector 
class HiveMQSubscribe(threading.Thread):
    #TODO: will need a bus for accessing handlers? need handlers to determine 
    #which job we use and how to process message from that answer 
    def __init__(self, broker_address, port, development = False):
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        logger.info("connecting now:")
        self.client.connect(broker_address, port,  60)
        if development:
            self.client.subscribe("biobank/dev/#") #replace path at some point
        else:
            self.client.subscribe("biobank/prod/#")
            self.client.subscribe("biobank/prod/#")
        
    def on_connect(self, client, userdata, flags, rc):
        logger.info("Connected with result code " + str(rc))
        
    def on_message(self, client, userdata, msg):
        #print("On topic: " + msg.topic)
        decodemsg = msg.payload.decode()
        logger.info(f"Received message: {decodemsg}")
        self.handle_message(decodemsg)
        
    def run(self):
        self.client.loop_start()
        
    def handle_message(self, msg):
        logger.info(f"Handling message: {msg}")
        #bus.handle(events.CurrentJob(msg))
        pass
        
    
#clientsub = HiveMQSubscribe("tarpmpdapp03d", 1883)
