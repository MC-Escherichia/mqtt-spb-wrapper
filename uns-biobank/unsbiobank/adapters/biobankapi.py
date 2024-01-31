import sys
import abc
import os
from loguru import logger
from icecream import ic
import json
import xml.etree.ElementTree as ET

#generate xml from python json objects in mqtt sub
#receives UNS commmand requests and converts to xml and POSTS to liconic api
class ToBioBankAPI():
    json_data: str 
    xml_data: str
    #takes json structure made from mqtt's cmd request
    def __init__(self, json_data):
        json_dict = json.loads(json_data)
        xml_element = ET.Element('json_data')
        for key, val in json_dict.items():
            child = ET.SubElement(xml_element, key)
            child.text = str(val)
        self.xml_data = ET.tostring(xml_element, encoding = 'unicode', method='xml')
        #pass
    
    def get_xml_data(self):
        return self.xml_data
    
    def send_xml_command(self):
        #call handler to force flask app POST to liconic api
        pass
    
    def await_response(self):
        #in case we want to receive or handle liconic api cmd response in here
        pass
    
    
    
# json_string = '{"name": "Jason", "age": 26}'
# my_class = ToBioBankAPI(json_string)
# logger.info(my_class.get_xml_data())