import pytest
from unsbiobank.adapters import biobankapi
from icecream import ic  
import json
import xml.etree.ElementTree as ET

@pytest.mark.integration
def test_biobank_to_xml(import_job_localfile):
    json_string = '{"name": "Jason", "age": 26}'
    result = biobankapi.BioBankAPI(json_string)
    #logger.info(my_class.get_xml_data())
    assert str(result) == "<json_data><name>Jason</name><age>26</age></json_data>"