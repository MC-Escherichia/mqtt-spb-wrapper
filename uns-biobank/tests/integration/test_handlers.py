import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import xmltodict
from unittest.mock import call
import time

@pytest.mark.app
def test_evt_flask_client(flask_client,import_job_json):
    _, bus, evt_stub, cmd_stub = flask_client(events.ImportRequest)
    #with fake_uow as uow:
    with bus.ask('uow') as uow:
        try:
            bus.ask(events.ImportRequest('1', 'A', []))
            #evt_stub.assert_has_calls([call(events.ImportRequest('1','A', []))])
            time.sleep(1)
        except Exception as e:
            ic(e)
            assert False
