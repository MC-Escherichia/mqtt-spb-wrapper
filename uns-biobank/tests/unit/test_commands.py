import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import xmltodict
from unittest.mock import call
import time


@pytest.mark.app
def test_cmd_to_xml(fake_uow, import_job_json):
    with fake_uow as uow:
        with open(import_job_json) as json_data:
            query = json.load(json_data)
            #tubepos = query['STXRequest']['Plates']['Tubes'][]
        cmd = commands.ImportCommand('storeplate', 'ADMIN', 'A', '1', 
                                     udt.Plate('platebarcode1',[udt.Tube(
                                    'testbarcode11',{
                                    "PX": "1",
                                    "PY": "1",
                                    "PYA": "A",
                                    "PTV": "1",
                                    "TbBCR": "testbarcode11"
            },'')],'.5ml'))
        result = ic(cmd.toxml()) #translating python dataclass to xml
        ic(cmd)
        assert cmd.transferstation == '1'
        assert '<ID>storeplate</ID>' in result

#TODO: tests how plate size will alter the dataclass for its command
@pytest.mark.app
@pytest.mark.skip
def test_cmd_sizetotype(fake_uow):
    with fake_uow as uow:
        cmd = commands.ImportCommand('storeplate', 'ADMIN', 'A', '1', [])
        result = ic(cmd.size_to_type()) #translating python dataclass to xml
        ic(cmd)
        #need to get proper data to work with size mapping
        assert False

