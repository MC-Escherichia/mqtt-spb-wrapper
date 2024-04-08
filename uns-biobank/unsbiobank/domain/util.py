#functions for python to xml and vice versa conversion logic
#converts python dataclasses to xml and vice versa
from loguru import logger
from icecream import ic
import json
import xml.etree.ElementTree as ET
from datetime import datetime
import xmltodict

def compare_non_underscore(cls):

    def compare_without_underscore(this, that):
        this_keys = sorted([k for k in this.__dict__.keys() if k.find("_") != 0])
        that_keys = sorted([k for k in that.__dict__.keys() if k.find("_") != 0])
        return this_keys == that_keys and all(map(lambda k: this.__dict__[k] == that.__dict__[k], this_keys)) 

    cls.__eq__ = compare_without_underscore

    return cls

#directly converts a json dumps and returns xml
def json_to_xml(json_data):
    # json_dict = json.loads(json_data)
    # xml_element = ET.Element('json_data')
    # for key, val in json_dict.items():
    #     child = ET.SubElement(xml_element, key)
    #     child.text = str(val)
    # xml_data = ET.tostring(xml_element, encoding = 'unicode', method='xml')
    # return xml_data
    return f'{xmltodict.unparse(json.loads(json_data))}'


def xml_to_json(xml_data):
    try:
        return json.dumps(xmltodict.parse(ic(xml_data)))
    except Exception as e: #covers when Liconic server is broken or off
        logger.error(e)
        result = {"Error": xml_data}
        ic(result)
        return json.dumps(result)

#generating the timestamp portion of command id
def nearest_second():
    now = datetime.now()
    return datetime(now.year, now.month, now.day, now.hour, now.minute, now.second).strftime("%m%d%Y_%H%M%S")
