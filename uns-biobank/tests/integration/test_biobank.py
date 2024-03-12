import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import xmltodict
    
@pytest.mark.integration 
def test_biobank_simple_import(fake_uow, import_job_json):
    uow = fake_uow
    cmd = commands.ImportCommand("Import", "ADMIN", "A", "1", [udt.Plate('00900935', '', '0')])
    assert uow.biobank.importing(cmd)
    
@pytest.mark.integration
def test_evt_to_xml(flask_client, import_job_json):
    _, bus, evt_stub, cmd_stub = flask_client(events.ImportRequest, commands.ImportCommand)
    ic(evt_stub)
    ic(bus)
    #bus = fake_messagebus()
    with bus.ask('uow') as uow:
        bus.tell(events.ImportRequest('1', 'A', []))
    
    assert False