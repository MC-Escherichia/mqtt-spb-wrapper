import sys
import abc
import os
from loguru import logger
from icecream import ic
import json
import xml.etree.ElementTree as ET
from unsbiobank.domain.util import json_to_xml

#generate xml from python json objects in mqtt sub
#receives UNS commmand requests and converts to xml and POSTS to liconic api
class LiconicBioBankAPI():
    
    #takes json structure made from mqtt's cmd request
    def __init__(self, url):
        self.url = url
        
        
    def importing(self, cmd):
        #use util definition to convert to xml
        json_to_xml(cmd)
        #returns a response from the reqeuest as import sends the request to the url
        pass
    
    def export(self, cmd):
        pass
    
    def pick(self, cmd):
        pass
    
    
    
# json_string = '{"name": "Jason", "age": 26}'
# my_class = ToBioBankAPI(json_string)
# logger.info(my_class.get_xml_data())