import paho.mqtt.client as mqtt
from loguru import logger
#from unsbiobank.service_layer import unit_of_work

#--------------------------------------
# THIS MODULE IS NOW REPLACED BY mqtt_eventconsumer.py in entrypoints/ folder!!! 
# DISREGARD THIS MODULE IN THE MEANTIME
#--------------------------------------


#using hivemqttclient as a inhertited class for the pub and sub classes
# class HiveMQTTClient():
#     def __init__(self, broker_address, port):
#         self.client = mqtt.Client()
#         self.client.on_connect = self.on_connect
#         self.client.on_message = self.on_message
#         logger.info("connecting now:")
#         self.client.connect(broker_address, port,  60)
    
#     def on_connect(self, client, userdata, flags, rc):
#         logger.info("Connected with result code " + str(rc))
        
#     def on_message(self, client, userdata, msg):
#         print("On topic: " + msg.topic)
#         logger.info("Received message: %s", msg.payload.decode())

#Publishing to MQTT HiveMQ using the REDIS style connector 
class HiveMQPublish():
    def __init__(self, broker_address, port, development = True):
        super().__init__()
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        logger.info("initializing MQTT publisher")
        self.client.connect(broker_address, port,  60)
        #assign landing topic here:
        self.topic = "biobank/dev/" if development else "biobank/prod"
    
    def __enter__(self):
        self.start()
        #return super().__enter__()
    
    def __exit__(self, *args):
        self.client.loop_stop()
    
    def on_connect(self, client, userdata, flags, rc):
        logger.info("MQTT Publisher Connected with result code " + str(rc))
            
    def start(self):
        self.client.loop_start()
        while not self.client.is_connected():
            pass
    
    # def publish_xmlfile(self, filepath, topic):
    #     #self.start()
    #     with open(filepath, "rb") as f:
    #         file_content = f.read()
    #         self.client.publish(topic, file_content)
    #     #self.client.loop_stop()
        
    def publish_entry(self, topic, msg):
        #self.start()
        newtopic = self.topic + topic
        print(f"publishing to topic {newtopic}: {msg}")
        self.client.publish(newtopic, msg, retain=True)
        #self.client.loop_stop()
        
    def clear_entry(self, topic):
        newtopic = self.topic + topic
        print(f"removing entry from topic {newtopic}")
        #self.start()
        (result, _) = self.client.publish(newtopic, "", retain=True)
        logger.info("Message success with result: " + str(result))
        #self.client.loop_stop()

    def publish_test_import(self, topic = 'test'):
        #TODO figure out final request outlook for all commands 
        #should we assume PltTPos from UNS will be stored as a dict of json structs?
        json_struct = '''{
    "STXRequest": {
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
    }
}'''
        self.publish_entry(topic, json_struct)
        
    def publish_test_export(self):
        #for repeating keys like parameters, we should assume coming in from UNS is that they are stored as a dictionary of json structs
        json_struct = '''
        {"STXRequest": {
            "Command": {
                "Cmd": "RetrievePlate",
                "User": "ADMIN",
                "Transferstation": "1",
                "PltType": "0.5ml", 
                "Parameters": [{
                    "Parameter": "Target Partition",
                    "Value": "Storage11"
                }]
            },
            "Plates": {
                "PltBCR": "00900938"
            }
            }
        }'''    
        self.publish_entry('test', json_struct)
        
    def publish_test_pick(self):
        #for repeating keys like parameters, we should assume coming in from UNS is that they are stored as a dictionary of json structs
        json_struct = '''
        {"STXRequest": {
            "Command": {
                "ID": "20201",
                "Cmd": "PickTubes",
                "User": "ADMIN",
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
            }
        }'''    
        #may need to refactor tubes can have plate, and pltTPos with it
        self.publish_entry('test', json_struct)
        
        
        
#using without a class based architecture
# client = mqtt.Client()
# client.on_connect = on_connect
# client.on_message = on_message
# client.connect("tarpmpduns04d", 1883, 60)
# client.loop_start()


# client1 = HiveMQPublish("tarpmpduns04d", 1883)
# with client1:
#     client1.publish_entry("biobank/dev", "Hello World")
#     client1.clear_entry("biobank/dev")