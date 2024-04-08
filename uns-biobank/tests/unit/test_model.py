import pytest
from unsbiobank.domain import model,events, commands
from unsbiobank.service_layer import unit_of_work
from datetime import datetime
from unittest.mock import call
import pandas as pd
import re
import itertools as it
from icecream import ic
import pytest

@pytest.mark.app
def test_model_queue(flask_client, request_list):
    models = [request_list(n) for n in range(3,10,3)]
    assert len(models) == 3
    assoc_calls = [call(type(models[0]).make_request(i)) for i in range(1,10)]
    _, bus, evt_stub, _ = flask_client(events.ImportRequest)
    [bus.handle(model) for model in models]
    evt_stub.assert_has_calls(assoc_calls)