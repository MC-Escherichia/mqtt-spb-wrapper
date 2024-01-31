import pytest
from unsbiobank.adapters import biobankapi
from icecream import ic  
import json
import xml.etree.ElementTree as ET

@pytest.mark.integration
def test_biobank_to_xml(import_job_localfile):
    json_string = '{"name": "Jason", "age": 26}'
    result = biobankapi.ToBioBankAPI(json_string)
    #logger.info(result.get_xml_data())
    assert str(result.get_xml_data()) == "<json_data><name>Jason</name><age>26</age></json_data>"