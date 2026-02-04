import pytest
from unsbiobank.domain import util, commands, udt, events
from icecream import ic
import json
import xml.etree.ElementTree as ET
import xmltodict
from unittest.mock import call
import time

@pytest.mark.app
def test_event_from_json(fake_uow, import_job_json):
    with fake_uow as uow:
        with open(import_job_json) as json_data:
            evt = events.ImportRequest('', '', [])
            result = ic(json.load(json_data))
            evt.from_json(json.dumps(result)) #insert json string here for loading into evt
        ic(evt)
        assert evt.transferstation == '1'
        assert evt.purpose == 'DEV-0.5mL Matrix'
        assert len(evt.plates) == 1
        assert len(evt.plates[0].tubes) == 2 #number of tubes in firstly listed plate


@pytest.mark.app
@pytest.mark.skip
def test_purp_to_partition(fake_uow):
    with fake_uow as uow:
        evt = events.ImportRequest('1', '2ml', [])
        evt.purpose_to_partition() #insert json string here for loading into evt
        ic(evt)
        assert evt.purpose == 'B' #need to find out how final purpose output will be..


# ============================================================================
# MultiPickRequest Tests
# ============================================================================

@pytest.mark.app
def test_multi_pick_request_from_json(fake_uow, multi_pick_json):
    """Test MultiPickRequest parses JSON string correctly."""
    with fake_uow as uow:
        with open(multi_pick_json) as json_data:
            evt = events.MultiPickRequest()
            result = ic(json.load(json_data))
            evt.from_json(json.dumps(result))
        ic(evt)
        assert evt.target == 'Interface1'
        assert evt.userid == 'testuser'
        assert '1.9' in evt.tube_groups
        assert '0.5' in evt.tube_groups
        assert evt.tube_groups['1.9'] == ['MX1000', 'MX10001']
        assert evt.tube_groups['0.5'] == ['MX2000', 'MX20001']


@pytest.mark.app
def test_multi_pick_request_from_dict(fake_uow):
    """Test MultiPickRequest parses dict input correctly."""
    with fake_uow as uow:
        request_dict = {
            "1.9": ["MX1000"],
            "0.5": ["MX2000"],
            "target": "Storage11",
            "User": "admin"
        }
        evt = events.MultiPickRequest()
        evt.from_json(request_dict)  # Pass dict directly
        ic(evt)
        assert evt.target == 'Storage11'
        assert evt.userid == 'admin'
        assert evt.tube_groups['1.9'] == ['MX1000']
        assert evt.tube_groups['0.5'] == ['MX2000']


@pytest.mark.app
def test_multi_pick_request_missing_target(fake_uow):
    """Test MultiPickRequest raises ValueError when target is missing."""
    with fake_uow as uow:
        request_dict = {
            "1.9": ["MX1000"],
            "User": "admin"
            # Missing 'target'
        }
        evt = events.MultiPickRequest()
        with pytest.raises(ValueError) as excinfo:
            evt.from_json(request_dict)
        assert "Missing required field: target" in str(excinfo.value)


@pytest.mark.app
def test_multi_pick_request_no_tubes(fake_uow):
    """Test MultiPickRequest raises ValueError when no valid tube groups."""
    with fake_uow as uow:
        request_dict = {
            "target": "Interface1",
            "User": "admin"
            # No tube groups
        }
        evt = events.MultiPickRequest()
        with pytest.raises(ValueError) as excinfo:
            evt.from_json(request_dict)
        assert "No valid tube groups provided" in str(excinfo.value)


@pytest.mark.app
def test_multi_pick_request_optional_user(fake_uow):
    """Test MultiPickRequest works without User field (optional)."""
    with fake_uow as uow:
        request_dict = {
            "1.9": ["MX1000"],
            "target": "Interface1"
            # No User field
        }
        evt = events.MultiPickRequest()
        evt.from_json(request_dict)
        ic(evt)
        assert evt.target == 'Interface1'
        assert evt.userid is "PMPDBiobank_user"
        assert evt.tube_groups['1.9'] == ['MX1000']


@pytest.mark.app
def test_multi_pick_request_platetype_to_cmd(fake_uow):
    """Test platetype_to_cmd maps plate types to correct command IDs."""
    with fake_uow as uow:
        evt = events.MultiPickRequest()
        assert evt.platetype_to_cmd("1.9") == 2
        assert evt.platetype_to_cmd("0.5") == 1
        assert evt.platetype_to_cmd("unknown") == 3
