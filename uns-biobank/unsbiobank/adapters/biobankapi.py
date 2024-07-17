import sys
import abc
import os
from loguru import logger
from icecream import ic
import json
import xml.etree.ElementTree as ET
from unsbiobank.domain import util
import requests
from unsbiobank.domain import commands
from unsbiobank.service_layer import config, unit_of_work
import xml.dom.minidom
from websockets.sync.client import connect
import pykka
import time
import asyncio
import websocket
import rel
from icecream import ic

#TODO: two biobankapi's to represent the two hostnames based on tube/plate size (1.9 , .5 ) 

#receives UNS json commmand requests and converts to xml and POSTS to liconic api
#covers tube size of 0.5ml
class LiconicBioBankAPI():
    url: str
    def __init__(self):
        self.conf = config.configfile["dev"]["liconicapi1"] #TODO: change depending on where application is placed
        self.url = f'http://{self.conf["hostname"]}:{self.conf["port"]}/Scheduler/webresources/xml/'
        logger.info(f"url set as {self.url}")
        pass
        
    def send_liconic_cmd(self, xmlcommand, cmdname: str):
        try:
            response = requests.post(self.url + cmdname, data=xmlcommand, \
            headers={'Content-type': 'application/xml; charset=UTF-8'})
        except Exception as e:
            logger.warning(e)
            return "Connection to the Liconic API is broken.  Please check if Liconic system is running Apache server."
        return response.content
            
        
    def importing(self, cmd: commands.ImportCommand):
        #use util definition to convert python command to xml
        #self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/import' 
        
        logger.info("sending import command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = ic(dom.toprettyxml())
        response = self.send_liconic_cmd(xmlcommand, 'import')
        return response
          
    def exporting(self, cmd: commands.ExportCommand):
        #self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/export' 
        logger.info("sending export command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = ic(dom.toprettyxml())
        response = self.send_liconic_cmd(xmlcommand, 'export')
        return response
    
    def picking(self, cmd: commands.PickCommand):
        #self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/pick' 
        logger.info("sending pick command")
        xmlcommand = cmd.toxml()
        dom = xml.dom.minidom.parseString(xmlcommand) # or xml.dom.minidom.parseString(xml_string)
        pretty_xml_as_string = ic(dom.toprettyxml())
        response = self.send_liconic_cmd(xmlcommand, 'pick')
        return response

#covers second tube size of 1.9ml
class LiconicBiobankAPI_2():
    url: str
    #takes json structure made from mqtt's cmd request
    def __init__(self):
        pass
        
    def send_liconic_cmd(self, xmlcommand):
        try:
            response = requests.post(self.url, data=xmlcommand, \
            headers={'Content-type': 'application/xml; charset=UTF-8'})
        except Exception as e:
            logger.warning(e)
            return "Connection to the Liconic API is broken.  Please check if Liconic system is running Apache server."
        return response.content
            
        
    def importing(self, cmd: commands.ImportCommand):
        #use util definition to convert python command to xml
        #returns a response from the reqeuest as import sends the request to the url
        self.url = 'http://TTLSWNPR149153:8080/Scheduler/webresources/xml/import' 
        
        logger.info("sending import command")
        xmlcommand = ic(cmd.toxml())
        response = self.send_liconic_cmd(xmlcommand)
        return response
          
    def exporting(self, cmd: commands.ExportCommand):
        logger.info("sending export command")
        xmlcommand = ic(cmd.toxml())
        response = self.send_liconic_cmd(xmlcommand)
        return response
    
    def picking(self, cmd: commands.PickCommand):
        logger.info("sending pick command")
        xmlcommand = ic(cmd.toxml())
        response = self.send_liconic_cmd(xmlcommand)
        return response
    
class BiobankWebSocket_1(pykka.ThreadingActor):
    url: str
    def __init__(self, uow, bus): #need uow to take biobankqueue and process new bus enqueues: 
        super().__init__()
        websocket.enableTrace(True)
        conf = config.configfile["dev"]["liconicapi1"]
        self.url = f'ws://{conf["hostname"]}:{conf["port"]}/stcdriver/eventsws'
        self.imp_status = "open"
        self.exp_status = "open"
        self.pick_status = "open"
        self.status = "open" #helps soft-force cmds to run one at a time
        self.uow = uow
        self.bus = bus
            
    def reset_status(self, message):
        ic("reached reset status hello")
        if message == "import":
            ic("reached")
            self.imp_status = "open"
            self.status = "open"
        elif message == "export":
            self.exp_status = "open"
            self.status = "open" 
        elif message == "pick":
            self.pick_status = "open"
            self.status = "open" 
        else:
            logger.warning("incorrect message value. please correct in development.")
    
    #how the web socket in Liconic works
    #upon connection, liconic sends bunch of messages: 1 status from every device
    #liconic api will stop sending messages UNTIl app sends out a new command
    #basically sends messages when needing to react to new cmds
    #TODO: have start_ws able to deal with current statuses and progress queue
    #TODO: take statuses of all objects and return a spb message to publish back to uns
    #creates the events/commands for handlers to respond on
    #TODO: remodel just to do a events for the biobankstatus change
    def start_ws(self):
        logger.info("starting web socket")
        while True:
            try:                    
                with connect(self.url) as websocket:
                    while True:
                        #decide before receiving message if nextjob up could be run based on dev status
                        #if conditions meet close the dev status and run the correlating job
                        #TODO: change closed/open to boolean open=1 
                        def check_devices():
                            ic(nextjob)
                            if isinstance(nextjob, commands.ImportCommand) and self.imp_status == "open" :
                                self.imp_status = "closed"
                                self.status = "closed"
                            elif isinstance(nextjob, commands.ExportCommand) and self.exp_status == "open":
                                self.exp_status = "closed"
                                self.status = "closed"
                            elif isinstance(nextjob, commands.PickCommand) and self.pick_status == "open":
                                self.pick_status = "closed"
                                self.status = "closed"
                            else: 
                                logger.info("not sending job, device not ready yet. resetting web socket?")
                                return 'break'
                                # return
                            if self.status == "closed":
                                logger.info(f"sending job: {str(nextjob)}")
                                #self.uow.enqueue(self.uow.biobankqueue.send_job())
                                self.bus.tell(self.uow.biobankqueue.send_job())
                                self.status = "open"                                
                        
                        #grab current job to be run     
                        #if job has content move to function  
                        nextjob = self.uow.biobankqueue.check_job()
                        # ic(nextjob)
                        # ic(self.status)
                        check = ''
                        if nextjob is not None:
                            check = check_devices()
                            if check == 'break':
                                break
                        
                        #running web socket recv with timeout: no msg === exception
                        try:
                            message = json.loads(websocket.recv(timeout = 2))
                        except Exception as e:
                            #logger.warning("No messages received")
                            continue
                        
                        # check for device type in msg
                        # if device involves a job device, check if ready and assign open statuses
                        id = message["Device"]["id"]
                        if message["Device"]["ready"] == 1 and id in ["Interface11", "TubePicker11", "Storage11"]:
                            logger.info("open to send jobs")
                            self.status = "open"
                            with self.uow:
                                #need to check if device to run job is ready
                                # nextjob = self.uow.biobankqueue.check_job()
                                if id == "Interface11":
                                    self.imp_status = "open"
                                elif id == "Storage11":
                                    self.exp_status = "open"
                                elif id == "TubePicker11":
                                    self.pick_status = "open"

                        if "closed" in [self.imp_status, self.exp_status, self.pick_status]: 
                            self.status = "closed" 
                        else:
                            self.status = "open"
                            
                        print(f"RECEIVED: {message}")
                        
                    #this exception should only raise when inner while loop breaks due to error received
                    # from command being sent
                    raise Exception('breaking because of command error')
            except ConnectionError as e:
                logger.warning(e)
                time.sleep(3)
                continue
            except Exception as e:
                logger.warning(e)
                break
        time.sleep(1)
        ic("resetting nowwww")
        self.start_ws()
                
                
    
                
                
#TODO: reserve web socket for second Liconic server
class BiobankWebSocket_2():
    url: str
    def __init__(self, uow, bus): #need uow to take biobankqueue and process new bus enqueues: 
        super().__init__()
        websocket.enableTrace(True)
        conf = config.configfile["dev"]["liconicapi2"]
        self.url = f'ws://{conf["hostname"]}:{conf["port"]}/stcdriver/eventsws'
        self.imp_status = "open"
        self.exp_status = "open"
        self.pick_status = "open"
        self.status = "open"
        self.uow = uow
        self.bus = bus
    
    def start_ws(self):
        pass
    