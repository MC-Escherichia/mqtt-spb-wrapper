import pytest
from unsbiobank.entrypoints import mqtt_eventconsumer
from unsbiobank.service_layer import handlers, unit_of_work
from unsbiobank.domain import commands
from unsbiobank.adapters import mqtt_eventpublisher
from icecream import ic  
import json
import xml.etree.ElementTree as ET
from unsbiobank import bootstrap

json_file = '''{
    "STXRequest": {
        "Command": {
            "ID": "00093457A",
            "Cmd": "StorePlate",
            "User": "ADMIN",
            "Partition": "A",
            "Transferstation": "1"
        },
        "Plates": {
            "PltBCR": "00900935",
            "PltMat": "Serum",
            "PltTPos": {
                "PX": "1",
                "PY": "1",
                "PYA": "A",
                "PTV": "0"
            },
            "PltType": "0"
        }
    }
}'''

@pytest.mark.integration
def test_import_handle(mqtt_client):
    
    client = mqtt_client()
    client.handle_message(json_file)
        
    assert False
