# pylint: disable=redefined-outer-name
import shutil
import time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any
from loguru import logger
import pytest
from unsbiobank.service_layer import handlers, unit_of_work, messagebus
from unittest.mock import MagicMock
from unsbiobank.domain import events, commands
from icecream import ic
import time
import os
import traceback
import pytest
from unittest.mock import MagicMock
from unsbiobank.bootstrap import bootstrap #import bootstrap
from unsbiobank.entrypoints.flask_app import create_app
from unsbiobank.adapters import biobankapi
from unsbiobank.domain import commands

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
        if cmd.partition == 'A':
            return True
        return False
    
    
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
def fake_messagebus(consumer_mock, evt_handlers, cmd_handlers):
    proxy = messagebus.MessageBus(fake_uow, evt_handlers, cmd_handlers).start(consumer_mock).proxy()
    yield proxy
    proxy.stop()
    
    
@pytest.fixture
def flask_client(bootstrap_test, mocker):
    event_stub = mocker.stub(name="Event Handler")
    cmd_stub = mocker.stub(name="Command Handler")

    def event_handler(event, uow):
        logger.debug(event)
        return event_stub(event)

    def cmd_handler(cmd, uow):
        logger.debug(cmd)
        return cmd_stub(cmd)

    def create_client(evt_type=None, cmd_type=None):
        evt_handlers = {**handlers.EVENT_HANDLERS, **{evt_type: [event_handler]}}
        cmd_handlers = {**handlers.COMMAND_HANDLERS, **{cmd_type: cmd_handler}}
        app = create_app(bootstrap_test(evt_handlers, cmd_handlers))
        ic(app.test_client())
        with app.test_client() as client:
            #app.bus does not seem to pass attribute ask, will try to directly call messagebus here
            return client, app.bus(), event_stub, cmd_stub

    return create_client


@pytest.fixture(scope="function")
def real_client():
    def create_client(import_lims=None):
        def pseudo_bootstrap(*args, **kwargs):
            return bootstrap(*args, **{**kwargs, **{"start_orm": False, "import_lims": import_lims}})
        app = create_app(pseudo_bootstrap)
        with app.test_client() as client:
            with app.bus.uow as uow:
                ic(uow)
            return client, app.bus

    yield create_client





# @pytest.fixture
# def mqtt_client(mocker):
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