# pylint: disable=redefined-outer-name
import sys
from pathlib import Path
import time
from dataclasses import dataclass, field
from typing import Any
from loguru import logger
import pytest
from unsbiobank.service_layer import handlers, unit_of_work, messagebus
from unittest.mock import MagicMock, patch
from unsbiobank.domain import events, commands
from icecream import ic
import time
import traceback
import pytest
from unittest.mock import MagicMock
from unsbiobank.bootstrap import bootstrap, inject_dependencies #import bootstrap
from unsbiobank.entrypoints.flask_app import create_app
from unsbiobank.entrypoints.mqtt_eventconsumer import HiveMQSubscribe
from unsbiobank.adapters import biobankapi, mqtt_eventpublisher
from unsbiobank.domain import commands
import xml.etree.ElementTree as ET
import threading

def thread_kill():
    all_child_threads = [thread for thread in threading.enumerate() if thread != threading.main_thread()]
    for thread in all_child_threads:
        thread.daemon = True


@pytest.fixture()
def consumer_mock(mocker):
    return mocker.Mock()

@pytest.fixture
def import_job_xml():
    return "tests/fixtures/Import.xml"

@pytest.fixture
def import_job_json():
    return "tests/fixtures/import_json.json"

@pytest.fixture
def export_job_json():
    return "tests/fixtures/export_json.json"

@pytest.fixture
def pick_job_json():
    return "tests/fixtures/pick_json.json"

@pytest.fixture
def inventory_vial_response_json():
    return "tests/fixtures/inventory_vial_response.json"

@pytest.fixture
def inventory_empty_plate_response_json():
    return "tests/fixtures/inventory_empty_plate_response.json"

@pytest.fixture
def multi_pick_json():
    return "tests/fixtures/multi_pick_json.json"

class FakeBiobank(biobankapi.LiconicBioBankAPI, MagicMock):
    
    def __init__(self):
        pass
        #super().__init__()
        # mocked_methods = {f"{method}.return_value": [] for method in biobankapi.LiconicBioBankAPI.__abstractmethods__}
        # self.configure_mock(**mocked_methods)
        
    def importing(self, cmd: commands.ImportCommand): #simulate POST to liconic api
        ic(cmd)
        xmlcommand = ic(cmd.toxml())
        
        root = ET.fromstring(xmlcommand)
        answer = ET.SubElement(root, 'Answer')
        status = ET.SubElement(answer, 'Status')
        status.text = "OK"
        ic(ET.tostring(root))
        return ET.tostring(root)
        # if cmd.partition == 'A':
        #     return True
        # return False
    
    def exporting(self, cmd: commands.ExportCommand): #simulate POST to liconic api
        if cmd.partition == 'A':
            return True
        
    def picking(self, cmd: commands.PickCommand): #simulate POST to liconic api
        if cmd.partition == 'A':
            return True
        
class MqttPub(mqtt_eventpublisher.HiveMQPublish):
    def __init__(self, broker_address='', port=''):
        self.topic = "biobank/dev/"
        self.client = "client connected"
        logger.info("mock mqtt publisher connected:")
        
    def publish_entry(self, topic, msg):
        newtopic = self.topic + topic
        logger.info(f"mock publishing to topic {newtopic}: {msg}")
        
        return (newtopic, msg)

@pytest.fixture
def fake_mqtt_pub(mocker):
    return MqttPub(None, None)
    
    
@pytest.fixture
def fake_biobank(mocker):
    return FakeBiobank()

class FakeUnitOfWork(unit_of_work.MQTTUnitOfWork):
    def __init__(self):
        super().__init__()
        self.biobank = FakeBiobank()
        self.committed = False

    def _commit(self):
        self.committed = True

    def rollback(self):
        self.committed = False

    def _expunge(self):
        pass
    
    def __enter__(self) -> unit_of_work.MQTTUnitOfWork:
        self.mqttpub = MqttPub()
        return self

@pytest.fixture
def fake_uow(mocker):
    f = FakeUnitOfWork()
    return f

@pytest.fixture
def bootstrap_test():
    def function(evt_handlers, cmd_handlers):
        def inner(*args, **kwargs):
            logger.info("reached")
            logger.warning("Bootstrap test if overriding all args and kwargs")
            return  bootstrap(
                False, FakeUnitOfWork(), False, evt_handlers, cmd_handlers, True
            )
        return inner
    return function

#uses mocker for getting handlers and calling messagebus's threading actor in bootstrap
@pytest.fixture
def stub_bus(bootstrap_test, mocker, fake_uow): #appears to run without errors but cant access calls for handlers; cant stop thread
    event_stub = mocker.stub(name="Event Handler")
    cmd_stub = mocker.stub(name="Command Handler")

    def event_handler(event, uow):
        logger.debug(event)
        return event_stub(event)

    def cmd_handler(cmd, uow):
        logger.debug(cmd)
        return cmd_stub(cmd)


    def create_bus(evt_type=None, cmd_type=None):
        evt_handlers = ic({**handlers.EVENT_HANDLERS, **{evt_type: [event_handler]}})
        cmd_handlers = {**handlers.COMMAND_HANDLERS, **{cmd_type: cmd_handler}}
        bus = bootstrap(uow = fake_uow, event_handlers=evt_handlers, command_handlers=cmd_handlers, ispytest = True)
        #bus = messagebus.MessageBus.start(fake_uow, event_handlers=evt_handlers, command_handlers=cmd_handlers)
        def stop():
            bus.stop()
        return bus, event_stub, cmd_stub, stop

    return create_bus
    

#dont really need as messagebus already works in stubbus
@pytest.fixture
def flask_client(bootstrap_test, mocker): #appears to run without errors but cant access calls for handlers; cant stop thread
    event_stub = mocker.stub(name="Event Handler")
    cmd_stub = mocker.stub(name="Command Handler")

    def event_handler(event):
        logger.debug(event)
        return event_stub(event)

    def cmd_handler(cmd):
        logger.debug(cmd)
        return cmd_stub(cmd)

    def create_client(evt_type=None, cmd_type=None):
        evt_handlers = {**handlers.EVENT_HANDLERS, **{evt_type: [event_handler]}}
        cmd_handlers = {**handlers.COMMAND_HANDLERS, **{cmd_type: cmd_handler}}
        app = create_app(bootstrap_test(evt_handlers, cmd_handlers))
        ic(app.test_client())
        # def stop():
        #     app.bus.stop()
        with app.test_client() as client:
            #app.bus does not seem to get bootstrap started, will directly call messagebus here
            return client, app.bus(), event_stub, cmd_stub#, stop

    return create_client


@pytest.fixture(scope="function")
def real_client(mocker): #issue, runs with mqtt consumer and liconic publisher (dont need this), doesnt stop running either
    event_stub = mocker.stub(name="Event Handler")
    cmd_stub = mocker.stub(name="Command Handler")
    
    def event_handler(event):
        logger.debug(event)
        return event_stub(event)

    def cmd_handler(cmd):
        logger.debug(cmd)
        return cmd_stub(cmd)
    
    def create_client(mqttsub = False, evt_type=None, cmd_type=None):
        def pseudo_bootstrap(*args, **kwargs):
            evt_handlers = {**handlers.EVENT_HANDLERS, **{evt_type: [event_handler]}} if evt_type is not None else handlers.EVENT_HANDLERS
            cmd_handlers = {**handlers.COMMAND_HANDLERS, **{cmd_type: cmd_handler}} if cmd_type is not None else handlers.COMMAND_HANDLERS
            return bootstrap(*args, **{**kwargs, **{"ispytest": True, "event_handlers": evt_handlers, "command_handlers": cmd_handlers}})
        def stop():
            bus.stop()
            # if mqttsub:
            #     clientsub.stop()
        app = create_app(pseudo_bootstrap())
        with app.test_client() as client:
            bus = app.bus
            if mqttsub:
                clientsub = HiveMQSubscribe("tarpmpduns04d", 1883, development=True, bus=bus)
            with bus.ask("uow") as uow:
                uow.spblistener = clientsub
                return client, uow, event_stub, cmd_stub, stop

    return create_client

