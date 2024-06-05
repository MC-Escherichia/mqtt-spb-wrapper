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
        stored_evt = events.ImportRequest(transferstation='1', purpose='DEV-0.5mL Matrix',             \
            plates=[Plate(barcode='318221', tubes=[Tube(barcode='31822111',                            \
                position={'PX': '1', 'PY': '1', 'PYA': 'A', 'PTV': '1'}, size='1'),                    \
                    Tube(barcode='31822112', position={'PX': '1', 'PY': '2', 'PYA': 'A', 'PTV': '1'},  \
                        size='1')], size='Matrix 0.5ml')], parameters=None, barcode=None)
        ic(evt_stub.mock_calls)
        evt_stub.assert_called_with(stored_evt) 
        evt_stub.assert_called_once_with(stored_evt)
        
    finally:
        time.sleep(1.5)
        stop()

@pytest.mark.app
def test_mqtt_export(real_client, export_job_json):
    _, uow, evt_stub, _, stop = real_client(mqttsub = True, evt_type = events.ExportRequest)
    try:
        with open(export_job_json) as json_data:
            query = json.load(json_data)
            query["STXRequest"] = json.dumps(query["STXRequest"])
            ic(query)
            #query = json.dumps(query)
        #encountering issues where publish entry gets read TWICE here but sometimes doesnt
        uow.spblistener.publish_custom_cmd(query)
        time.sleep(3)
        stored_evt = events.ExportRequest(transferstation='1', parameters=[     \
            {'Parameter': 'Target Partition','Value': 'Storage11'}],            \
            barcode='00900938', pltuid = None, plttype = '0.5ml')
        ic(evt_stub.mock_calls)
        evt_stub.assert_called_with(stored_evt) 
        evt_stub.assert_called_once_with(stored_evt)
        
    finally:
        time.sleep(.7)
        stop()


@pytest.mark.app
def test_mqtt_pick(real_client, pick_job_json):
    _, uow, evt_stub, _, stop = real_client(mqttsub = True, evt_type = events.PickRequest)
    try:
        with open(pick_job_json) as json_data:
            query = json.load(json_data)
            query["STXRequest"] = json.dumps(query["STXRequest"])
            ic(query)
            #query = json.dumps(query)
        #encountering issues where publish entry gets read TWICE here but sometimes doesnt
        uow.spblistener.publish_custom_cmd(query)
        time.sleep(3)
        stored_evt = events.PickRequest(tubes=[{'Tube': '0090093911', \
            'PlateBCR': '00900939', 'PltTPos': {'PX': '1', 'PY': '1', 'PYA': 'A'}, \
                'PltType': 'FluidX 0.5ml'}], parameters=[{'Parameter': 'Target Partition', \
                    'Value': 'Storage11'}, {'Parameter': 'Source Partition', 'Value': \
                        'Interface11'}, {'Parameter': 'Consolidation'}], purpose=None, \
                            plttype='0.5ml')
        ic(evt_stub.mock_calls)
        evt_stub.assert_called_with(stored_evt) 
        evt_stub.assert_called_once_with(stored_evt)
        
    finally:
        time.sleep(1.5)
        stop()
