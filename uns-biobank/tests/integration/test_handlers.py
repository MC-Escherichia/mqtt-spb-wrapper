import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import xmltodict
from unittest.mock import call
import time
            
#need to call try, finally in order to stop thread 
#TODO: works as intended make other tests be defined based on stub bus instead of other versions
@pytest.mark.integration
def test_importrequest_stub_bus(stub_bus):
    bus, evt_stub, _, stop = stub_bus(events.ImportRequest)
    try:
        bus.tell(events.ImportRequest('1', 'A', []))
        time.sleep(1)
        evt_stub.assert_called_once_with(events.ImportRequest('1', 'A', []))
        #assert True
    finally:
        stop()


#testing command implementation
@pytest.mark.integration
def test_importcmd_stub_bus(stub_bus):
    bus, _, cmd_stub, stop = stub_bus(cmd_type = commands.ImportCommand)
    try:
        bus.tell(commands.ImportCommand('StorePlate', 'ADMIN', 'A', '1', []))
        time.sleep(1)
        cmd_stub.assert_called_once_with(commands.ImportCommand('StorePlate', 'ADMIN', 'A', '1', []))
        #assert True
    finally:
        stop()