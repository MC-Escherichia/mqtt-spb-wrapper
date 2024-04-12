import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic  
import json
import xml.etree.ElementTree as ET
import xmltodict
from unittest.mock import call
import time


# @pytest.mark.app
# def test_evt_real_client(real_client):
#     _, bus = real_client()
#     with bus.ask('uow') as uow:
#         ic(bus.ask(events.ImportRequest('1','B', [])))
#         assert False #need better way to test if handler was called?