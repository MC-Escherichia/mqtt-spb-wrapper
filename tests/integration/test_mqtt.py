import pytest
#from biobank.entrypoints import mqtt_eventconsumer
from icecream import ic  
import json
import xml.etree.ElementTree as ET

# @pytest.mark.integration
# def test_mqtt_connection(mqtt_subscriber, mqtt_publisher):
#     clientsub = mqtt_subscriber()
#     assert False

@pytest.mark.integration
def test_xml_to_json(import_job_localfile):
    #with open("tests/static/Import.xml") as xmlfile:
    tree = ET.parse(import_job_localfile)
    root = tree.getroot()
    json_data = ic(json.dumps(root))
    assert False
        #assert json_data is not None