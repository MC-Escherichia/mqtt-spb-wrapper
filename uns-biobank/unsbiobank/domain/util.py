#functions for python to xml and vice versa conversion logic
#converts python dataclasses to xml and vice versa
from loguru import logger
from icecream import ic
import json
import xml.etree.ElementTree as ET

def json_to_xml(json_data):
    json_dict = json.loads(json_data)
    xml_element = ET.Element('json_data')
    for key, val in json_dict.items():
        child = ET.SubElement(xml_element, key)
        child.text = str(val)
    xml_data = ET.tostring(xml_element, encoding = 'unicode', method='xml')
    return xml_data