#-------------------------------------------------------
# basic test on how to run a sparkplug b 
# connection with one edge node and multi-devices
#-------------------------------------------------------

from loguru import logger
import threading
from threading import Thread
import pykka
from unsbiobank.service_layer import handlers, unit_of_work, messagebus, config
from unsbiobank.domain import events, commands, util
import time
from mqtt_spb_wrapper import MqttSpbEntityEdgeNodeWithDevices, MqttSpbPayload, MqttSpbEntityDevice, MqttSpbEntityScada
import datetime
import json
from dataclasses import asdict
from icecream import ic
import funcy


class TestMe():
    def __init__(self):
        self.conf = config.configfile["test"]

        self.app = MqttSpbEntityEdgeNodeWithDevices(spb_group_name = self.conf["mqtt_redis"]["group_name"],
                                    spb_eon_name = self.conf["mqtt_redis"]["edge_node"],
                                    debug_info = True)
        self.app.edgenode.commands.set_value("STXRequest", "{ }")
        
        #assign list of devices under the edge node app:
        self.devices = ["TTLSWNPR149153", "TTLSWNPR149071", "Interface11", "Storage11", "TubePicker11", "Interface12", "Storage12", "TubePicker12", \
            "Lift", "Interface21", "Storage21", "TubePicker21", "Interface22", "Storage22", "TubePicker22"]

        #setattr(x, 'foo', 123) is equivalent to x.foo = 123
        for device in self.devices:
            
            if "TTLS" in device: #devices for Liconic host metadata
                setattr(self, device, MqttSpbEntityDevice(self.conf["mqtt_redis"]["group_name"], \
                    self.conf["mqtt_redis"]["edge_node"], \
                        device, True, edge_node_w_devices = True))
                tmpdev = getattr(self, device)
                for title in ["CmdResponse", "Heartbeat", "Queue_Length", "Last_Job_Sent", "Last_Job_Status"]:
                    tmpdev.data.set_value(title, "0")
                    
            else: #devices for Liconic devices
                setattr(self, device.lower(), MqttSpbEntityDevice(self.conf["mqtt_redis"]["group_name"], \
                    self.conf["mqtt_redis"]["edge_node"], \
                        device, True,  edge_node_w_devices = True))
                tmpdev = getattr(self, device.lower())
                for item in ["init", "busy", "ready", "error", "door", "disabled"]:
                    tmpdev.data.set_value(item, 0)
                
            self.app.add_device(tmpdev)
                        
        logger.info(self.TTLSWNPR149153)
        # logger.info(self.app)
        _connected = []
        while not _connected:
            _connected.append( self.app.connect(self.conf["mqtt_redis"]["hostname"], self.conf["mqtt_redis"]["port"], \
                self.conf["mqtt_redis"]["username"], self.conf["mqtt_redis"]["password"], timeout = 60) )
            logger.info(_connected)
            if False in _connected:
                _connected = []
                logger.warning("One or more devices is not connected yet. Trying agian")
                time.sleep(1)
                
        #TODO publishing app should also publish birth for any nodes underneath it        
        self.app.publish_all_births()
        time.sleep(1)
                
        self.TTLSWNPR149153.data.set_value("Heartbeat", str(7))
        logger.info(self.TTLSWNPR149153)
        self.TTLSWNPR149153.publish_data(send_all = True)

        self.TTLSWNPR149071.data.set_value("Heartbeat", str(9))
        logger.info(self.TTLSWNPR149071)
        self.TTLSWNPR149071.publish_data(send_all = True)
        
        time.sleep(1)
        input("***press any key to end terminal***")
        self.app.disconnect()
        
apprun=TestMe()