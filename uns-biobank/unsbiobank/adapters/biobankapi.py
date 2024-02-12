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

#generate xml from python json objects in mqtt sub
#receives UNS commmand requests and converts to xml and POSTS to liconic api
class LiconicBioBankAPI():
    url: str
    #takes json structure made from mqtt's cmd request
    def __init__(self):
        pass
        
    def importing(self, cmd: commands.ImportCommand):
        #use util definition to convert python command to xml
        #returns a response from the reqeuest as import sends the request to the url
        self.url = f'TTLSWNPR149153:8080/Scheduler/webresources/xml/import' 
        headers = {'Content-type': 'application/xml; charset=UTF-8'}
        
        #response = requests.post(self.url, data=ic(cmd.toxml()), \
        #    headers=headers)
        logger.info("time to send command:")
        
        
        response = 'response made it here:'
        return response
          
    def exporting(self, cmd):
        pass
    
    def picking(self, cmd):
        pass
    
    
    
# json_string = '{"name": "Jason", "age": 26}'
# my_class = ToBioBankAPI(json_string)
# logger.info(my_class.get_xml_data())