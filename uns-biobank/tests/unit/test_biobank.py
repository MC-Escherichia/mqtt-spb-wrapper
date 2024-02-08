import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET


@pytest.mark.integration
def test_util_to_xml(import_job_xml):
    json_string = '{"name": "Jason", "age": 26}'
    result = util.json_to_xml(json_string)
    #logger.info(result.get_xml_data())
    assert str(result) == "<json_data><name>Jason</name><age>26</age></json_data>"
    
    
@pytest.mark.integration 
def test_biobank_simple_import(fake_uow, import_job_json):
    uow = fake_uow
    cmd = commands.ImportCommand("Import", "ADMIN", "A", [udt.Plate('00900935', '', '0')])
    assert uow.biobank.importing(cmd)
    
    
    assert False
    
    
@pytest.mark.integration
def test_evt_to_xml(flask_client, import_job_json):
    _, bus, evt_stub, cmd_stub = flask_client(events.ImportRequest, commands.ImportCommand)
    bus.handle(events.ImportRequest('1', 'A', []))
    
    
    assert False