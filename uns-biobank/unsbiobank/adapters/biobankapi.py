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
from websockets import connect
import pykka
import time
import asyncio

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
    
class BiobankWebSocket_1():
    url: str
    def __init__(self, uow): #need uow to take biobankqueue and process new bus enqueues: 
        # super().__init__()
        conf = config.configfile["dev"]["liconicapi1"]
        self.url = f'ws://{conf["hostname"]}:{conf["port"]}/stcdriver/eventsws'
        self.status = "open"
        self.uow = uow
        #asyncio.run(self.start_ws())
    
    def on_receive(self, message):
        pass
    
    async def start_ws(self):
        while True:
            try:
                async with connect(self.url) as websocket:
                    message = await websocket.recv()
                    logger.info(json.loads(message)["Device"]["ready"])
                    if json.loads(message)["Device"]["ready"] == 1:
                        logger.info("open to send jobs")
                        self.status = "open"
                        with self.uow:
                            nextjob = self.uow.biobankqueue.send_job()
                            logger.info(f"next job is: {str(nextjob)}")
                            self.uow.enqueue(nextjob)
                    else: 
                        self.status = "closed"
                    print(f"RECEIVED: {message}")
            except ConnectionError as e:
                logger.warning(e)
                time.sleep(3)
                continue
                
#TODO: reserve web socket for second Liconic server
class BiobankWebSocket_2():
    url: str
    def __init__(self, uow): #need bus to: 
        conf = config.configfile["dev"]["liconicapi2"]
        self.url = f'ws://{conf["hostname"]}:{conf["port"]}/stcdriver/eventsws'
        self.status = "open"
        self.uow = uow
        #asyncio.run(self.start_ws())
    
    def start_ws(self):
        while True:
            with connect(self.url) as websocket:
                message = websocket.recv()
                if json.loads(message)["Device"]["ready"] == 1:
                    self.status = "open"
                    nextjob = self.uow.biobankqueue.send_job()
                    self.uow.enqueue(nextjob)
                else: 
                    self.status = "closed"
                print(f"RECEIVED: {message}")
    