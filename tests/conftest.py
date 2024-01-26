# pylint: disable=redefined-outer-name
import shutil
import time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any
from loguru import logger
import pytest
# from biobank.adapters import biobankapi
# from biobank.entrypoints import mqtt_eventconsumer
# from biobank.adapters import mqtt_eventpublisher
from unittest.mock import MagicMock
from icecream import ic
import time
import os
import traceback


@pytest.fixture
def import_job_localfile():
    return "tests/fixtures/Import.xml"

# class FakeAPIWrapper( biobankapi.BioBankAPI, MagicMock):
#     def __init__(self, *args: Any, **kw: Any) -> None:
#         super().__init__(*args, **kw)
#         mocked_methods = {f"{method}.return_value": [] for method in biobankapi.BioBankAPI.__abstractmethods__}
#         self.configure_mock(**mocked_methods)
        
# @pytest.fixture
# def liconic_api_wrapper(mocker):
#     return FakeAPIWrapper

@pytest.fixture
def mock_mqtt_subscriber():
    return 

@pytest.fixture
def mqtt_publisher():
    return
        
