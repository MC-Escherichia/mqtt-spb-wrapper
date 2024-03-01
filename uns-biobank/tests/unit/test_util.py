import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import xmltodict

@pytest.mark.app
def test_util_to_from_xml(import_job_xml):
    json_string = '{"STXRequest": {"name": "Jason", "age": "26" , "hobbies": [ {"1": "coding","2": "running"} ] } } ' #simulates json coming thru request as a json wrapped string
    result = util.json_to_xml(json_string)
    #logger.info(result.get_xml_data())
    assert "<name>Jason</name><age>26</age><hobbies><1>coding</1><2>running</2></hobbies></STXRequest>" in str(result)
    
@pytest.mark.app
def test_util_to_from_xml():
    xml = (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><STXRequest><Command>'
               b'<ID>02282024_190203_Import_jason.cariaga</ID><Cmd>RetrievePlate</Cmd><User>j'
               b'ason.cariaga</User></Command><Answer><Status>OK</Status><ErrCode>0</ErrCode>'
               b'</Answer></STXRequest>')
    resultjson = util.xml_to_json(xml)
    ic(resultjson)
    assert json.loads(resultjson)["STXRequest"]["Command"]["Cmd"] == "RetrievePlate"