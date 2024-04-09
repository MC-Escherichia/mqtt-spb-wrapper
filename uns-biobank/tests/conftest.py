# pylint: disable=redefined-outer-name
import time
from pathlib import Path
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

class FakeBiobank(biobankapi.LiconicBioBankAPI, MagicMock):
    
    def __init__(self):
        super().__init__()
        # mocked_methods = {f"{method}.return_value": [] for method in biobankapi.LiconicBioBankAPI.__abstractmethods__}
        # self.configure_mock(**mocked_methods)
        
    def importing(self, cmd: commands.ImportCommand): #simulate POST to liconic api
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

@pytest.fixture
def fake_messagebus(consumer_mock, mocker): #
    event_stub = mocker.stub(name="Event Handler")
    cmd_stub = mocker.stub(name="Command Handler")

    dependencies = {"uow": fake_uow}
    injected_event_handlers = {
        event_type: [
            inject_dependencies(handler, dependencies) for handler in handlers]
        for event_type, handlers in handlers.EVENT_HANDLERS.items()
    }
    injected_command_handlers = {
        command_type: inject_dependencies(handler, dependencies)
        for command_type, handler in handlers.COMMAND_HANDLERS.items()
    }
    def stop():
            bus.stop()
    bus = messagebus.MessageBus.start(fake_uow, event_handlers=handlers.EVENT_HANDLERS, command_handlers=handlers.COMMAND_HANDLERS)
    yield bus, stop
      
    # proxy = messagebus.MessageBus.start(fake_uow, event_handlers=handlers.EVENT_HANDLERS, command_handlers=handlers.COMMAND_HANDLERS, ispytest = True).proxy()
    # yield proxy, fake_uow
    # proxy.stop()
    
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
        with app.test_client() as client:
            #app.bus does not seem to get bootstrap started, will directly call messagebus here
            return client, app.bus(), event_stub, cmd_stub

    return create_client


@pytest.fixture(scope="function")
def real_client(): #issue, runs with mqtt consumer and liconic publisher (dont need this), doesnt stop running either
    def create_client(import_lims=None):
        def pseudo_bootstrap(*args, **kwargs):
            return bootstrap(*args, **{**kwargs, **{"start_orm": False, "import_lims": import_lims}})
        app = create_app(pseudo_bootstrap)
        with app.test_client() as client:
            # with app.bus().ask('uow') as uow:
            #     ic(uow)
            return client, app.bus()

    yield create_client




# @pytest.fixture
# def fake_mqtt_consumer(mocker):
#     # Create mock MQTT client
#     client = MagicMock()

#     # Define on_connect callback function
#     def on_connect(client, userdata, flags, rc):
#         pass

#     # Define on_message callback function
#     def on_message(client, userdata, message):
#         pass
    
#     def handle_message(self, msg):
#         logger.info(f"Handling message: {msg}")
#         if 'import' in msg.lower() or 'storeplate' in msg.lower():
#             ic("here")
#             self.bus.handle(commands.ImportCommand(msg))
#         elif 'export' in msg:
#             self.bus.handle(commands.ExportCommand(msg))
#         elif 'pick' in msg:
#             self.bus.handle(commands.PickCommand(msg))
#         else:
#             logger.info("no command found, skipping handling msg - ")

#     # Set on_connect and on_message callback functions
#     client.on_connect = mocker.Mock(side_effect=on_connect)
#     client.on_message = mocker.Mock(side_effect=on_message)

#     # Return mock MQTT client
#     return client