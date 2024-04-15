import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import xmltodict
from unittest.mock import call
import time

@pytest.mark.app
def test_event_from_json(fake_uow, import_job_json):
    with fake_uow as uow:
        with open(import_job_json) as json_data:
            evt = events.ImportRequest('', '', [])
            result = ic(json.load(json_data))
            evt.from_json(json.dumps(result)) #insert json string here for loading into evt
        ic(evt)
        assert evt.barcode == '318221'



@pytest.mark.app
@pytest.mark.skip
def test_purp_to_partition(fake_uow):
    with fake_uow as uow:
        evt = events.ImportRequest('1', '2ml', [])
        evt.purpose_to_partition() #insert json string here for loading into evt
        ic(evt)
        assert evt.purpose == 'B' #need to find out how final purpose output will be..



