import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import time
from unsbiobank.domain.udt import Plate

@pytest.mark.integration 
def test_mqtt_uow(real_client):
    _, bus, evt_stub, _, stop = real_client(mqttsub = True)
    with bus.ask("uow") as uow:
        uow.mqttpub.publish_entry("testmqtt", "hellotest")
        time.sleep(3)
        uow.mqttpub.clear_entry("testmqtt")
        assert evt_stub.mock_calls == [] #no event handlers should be called
    stop()


@pytest.mark.app
def test_mqtt_import(real_client, import_job_json):
    _, bus, evt_stub, _, stop = real_client(mqttsub = True, evt_type = events.ImportRequest)
    try:
        with bus.ask("uow") as uow:
            with open(import_job_json) as json_data:
                query = json.load(json_data)
                query = json.dumps(query)
            uow.mqttpub.publish_entry("testmqtt", query)
            time.sleep(2.5)
            uow.mqttpub.clear_entry("testmqtt")  
            evt_stub.assert_called_once_with(events.ImportRequest(transferstation='1', purpose='DEV-0.5mL Matrix', plates=[Plate(barcode='318221', tubes=[], size='Matrix 0.5ml')], parameters=None, barcode='318221'))
    finally:
        time.sleep(1.5)
        stop()
