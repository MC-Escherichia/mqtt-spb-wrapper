import pytest
from unsbiobank.domain import util
from icecream import ic  
import json
import xml.etree.ElementTree as ET

@pytest.mark.integration
def test_biobank_to_xml(import_job_localfile):
    json_string = '{"name": "Jason", "age": 26}'
    result = util.json_to_xml(json_string)
    #logger.info(result.get_xml_data())
    assert str(result) == "<json_data><name>Jason</name><age>26</age></json_data>"