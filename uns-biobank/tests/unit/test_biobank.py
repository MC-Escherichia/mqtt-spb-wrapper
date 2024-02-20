import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import xmltodict

@pytest.mark.integration
def test_util_to_xml(import_job_xml):
    json_string = {"STXRequest": {"name": "Jason", "age": "26" , "hobbies": [ {"1": "coding","2": "running"} ] } } #simulates json coming thru request as a json wrapped string
    result = util.json_to_xml(json.dumps(json_string))
    #logger.info(result.get_xml_data())
    assert "<name>Jason</name><age>26</age><hobbies><1>coding</1><2>running</2></hobbies></STXRequest>" in str(result)
    ic(result)
    resultjson = util.xml_to_json(str(result))
    ic(resultjson)
    assert json.loads(resultjson)["STXRequest"]["age"] == "26"
    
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