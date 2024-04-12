import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import xmltodict
from unittest.mock import call
import time


@pytest.mark.app
def test_cmd_to_xml(fake_uow):
    with fake_uow as uow:
        cmd = commands.ImportCommand('storeplate', 'ADMIN', 'A', '1', [])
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

