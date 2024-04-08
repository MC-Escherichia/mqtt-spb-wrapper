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


#need to call try, finally in order to stop thread 
#TODO: works as intended make other tests be defined based on stub bus instead of other versions
@pytest.mark.app
def test_evt_stub_bus(stub_bus):
    bus, evt_stub, _, stop = stub_bus(events.ImportRequest)
    try:
        #_, bus, evt_stub, cmd_stub = flask_client(events.ImportRequest, commands.ImportCommand)
        bus.tell(events.ImportRequest('1', 'A', []))
        time.sleep(1)
        evt_stub.assert_called_once_with(events.ImportRequest('1', 'A', []))
        #assert True
    finally:
        stop()


@pytest.mark.app
def test_evt_messagebus(fake_messagebus, fake_uow, import_job_json):
    #_, bus, evt_stub, cmd_stub = flask_client(events.ImportRequest, commands.ImportCommand)
    #with fake_uow as uow:
    #with fake_messagebus.ask('uow') as uow:
    fake_messagebus.tell(events.ImportRequest('1', 'A', []))
    ic("here")
    fake_messagebus.assert_called_once_with(events.ImportRequest('1', 'A', []))
# with bus.ask('uow') as uow:
    #     bus.tell(events.ImportRequest('1', 'A', []))
        # DONT USE YET assert uow.biobank.importing.assert_called_once_with(events.ImportRequest('1', 'A', []))
    assert True

@pytest.mark.app
def test_evt_uow(fake_messagebus, fake_uow, import_job_json):
    #_, bus, evt_stub, cmd_stub = flask_client(events.ImportRequest, commands.ImportCommand)
    with fake_uow as uow:
        ic(fake_messagebus.handle(events.ImportRequest('1', 'A', [])).get())
        ic("here")
        fake_messagebus.assert_called_once_with(events.ImportRequest('1', 'A', []))
    # with bus.ask('uow') as uow:
    #     bus.tell(events.ImportRequest('1', 'A', []))
        # DONT USE YET assert uow.biobank.importing.assert_called_once_with(events.ImportRequest('1', 'A', []))
    assert True



@pytest.mark.app
def test_evt_real_client(real_client):
    _, bus = real_client()
    with bus.ask('uow') as uow:
        ic(bus.ask(events.ImportRequest('1','B', [])))
        assert False #need better way to test if handler was called?
