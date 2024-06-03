import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import time
from unsbiobank.domain.udt import Plate, Tube
from unittest.mock import call

@pytest.mark.integration 
def test_mqtt_uow(real_client):
    # _, bus, evt_stub, _, stop = real_client(mqttsub = True)
    # with bus.ask("uow") as uow:
    #     uow.mqttpub.publish_entry("testmqtt", "hellotest")
    #     time.sleep(3)
    #     uow.mqttpub.clear_entry("testmqtt")
    #     assert evt_stub.mock_calls == [] #no event handlers should be called
    # stop()
    try:
        _, uow, evt_stub, _, stop = real_client(mqttsub = True)
        uow.mqttpub.publish_entry("testmqtt", "hellotest")
        time.sleep(2)
        uow.mqttpub.clear_entry("testmqtt")
        assert evt_stub.mock_calls == [] #no event handlers should be called
    finally:
        time.sleep(.5)
        stop()


@pytest.mark.app
def test_mqtt_import(real_client, import_job_json):
    # _, bus, evt_stub, _, stop = real_client(mqttsub = True, evt_type = events.ImportRequest)
    # try:
    #     with bus.ask("uow") as uow:
    #         with open(import_job_json) as json_data:
    #             query = json.load(json_data)
    #             query = json.dumps(query)
    #         #encountering issues where publish entry gets read TWICE here but sometimes doesnt
    #         uow.mqttpub.publish_entry("testmqtt", query)
    #         time.sleep(2.2)
    #         uow.mqttpub.clear_entry("testmqtt")  
    #         time.sleep(.8)
    #         stored_evt = events.ImportRequest(transferstation='1', purpose='DEV-0.5mL Matrix', plates=[Plate(barcode='318221', tubes=[Tube(barcode='31822111', position={'PX': '1', 'PY': '1', 'PYA': 'A', 'PTV': '1'}, size='1'), Tube(barcode='31822112', position={'PX': '1', 'PY': '2', 'PYA': 'A', 'PTV': '1'}, size='1')], size='Matrix 0.5ml')], parameters=None, barcode=None)
    #         evt_stub.assert_called_once_with(stored_evt)
    #         evt_stub.assert_called_with(stored_evt) 
    # finally:
    #     time.sleep(1.5)
    #     stop()
    _, uow, evt_stub, _, stop = real_client(mqttsub = True, evt_type = events.ImportRequest)
    try:
        with open(import_job_json) as json_data:
            query = json.load(json_data)
            query["STXRequest"] = json.dumps(query["STXRequest"])
            ic(query)
            #query = json.dumps(query)
        #encountering issues where publish entry gets read TWICE here but sometimes doesnt
        uow.spblistener.publish_custom_cmd(query)
        time.sleep(3)
        stored_evt = events.ImportRequest(transferstation='1', purpose='DEV-0.5mL Matrix', plates=[Plate(barcode='318221', tubes=[Tube(barcode='31822111', position={'PX': '1', 'PY': '1', 'PYA': 'A', 'PTV': '1'}, size='1'), Tube(barcode='31822112', position={'PX': '1', 'PY': '2', 'PYA': 'A', 'PTV': '1'}, size='1')], size='Matrix 0.5ml')], parameters=None, barcode=None)
        ic(evt_stub.mock_calls)
        evt_stub.assert_called_with(stored_evt) 
        evt_stub.assert_called_once_with(stored_evt)
        
    finally:
        time.sleep(1.5)
        stop()
