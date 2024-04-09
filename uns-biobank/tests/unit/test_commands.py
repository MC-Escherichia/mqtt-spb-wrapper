import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import xmltodict
from unittest.mock import call
import time


#need to call try, finally in order to stop thread 
@pytest.mark.app
def test_cmd_stub_bus(stub_bus):
    bus, _, cmd_stub, stop = stub_bus(cmd_type = commands.ImportCommand)
    try:
        #_, bus, evt_stub, cmd_stub = flask_client(events.ImportRequest, commands.ImportCommand)
        bus.tell(commands.ImportCommand('StorePlate', 'ADMIN', 'A', '1', []))
        time.sleep(1)
        cmd_stub.assert_called_once_with(commands.ImportCommand('StorePlate', 'ADMIN', 'A', '1', []))
        #assert True
    finally:
        stop()