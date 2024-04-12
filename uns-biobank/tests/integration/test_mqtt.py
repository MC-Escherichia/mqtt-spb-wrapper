import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import time

def test_mqtt_uow(real_client):
    _, bus, stop = real_client(mqttsub = True)
    with bus.ask("uow") as uow:
        uow.mqttpub.publish_entry("testmqtt", "hellotest")
        time.sleep(5)
        uow.mqttpub.clear_entry("testmqtt")
        ic("hre")
    stop()
    assert False
