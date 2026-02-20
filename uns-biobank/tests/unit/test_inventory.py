import pytest
from unsbiobank.adapters import inventory
from icecream import ic
import json
from unittest.mock import MagicMock, patch


def create_mock_json_response(data: dict, status_code: int = 200) -> MagicMock:
    """Helper to create a mock response with JSON content-type."""
    mock_response = MagicMock()
    mock_response.status_code = status_code
    mock_response.headers = {"Content-Type": "application/json"}
    mock_response.json.return_value = data
    mock_response.text = json.dumps(data)
    return mock_response


def create_mock_xml_response(xml_text: str, status_code: int = 200) -> MagicMock:
    """Helper to create a mock response with XML content-type."""
    mock_response = MagicMock()
    mock_response.status_code = status_code
    mock_response.headers = {"Content-Type": "application/xml"}
    mock_response.text = xml_text
    return mock_response


@pytest.fixture
def liconic_inventory_adapter():
    """
    Create a LiconicInventoryAdapter instance with test hostname/port.
    """
    return inventory.LiconicInventoryAdapter(liconic_hostname="TTLSWNPR149153", liconic_port=8080)


# -------------------------------------------------------------------------
# JSON Response Tests
# -------------------------------------------------------------------------

@pytest.mark.app
def test_get_vial_info_success(liconic_inventory_adapter, inventory_vial_response_json):
    """
    Test successful vial lookup returns correct tube position data (JSON response).
    """
    with open(inventory_vial_response_json) as json_data:
        mock_data = json.load(json_data)
    
    # Mock the requests.get call
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        mock_get.return_value = create_mock_json_response(mock_data)
        
        # Call the method
        result = liconic_inventory_adapter.get_vial_info("MX1000")
        
        # Assertions
        ic(result)
        assert result is not None
        assert result["TubeBarcode"] == "MX1000"
        assert result["PlateBarcode"] == "PLT001"
        assert result["PX"] == 1
        assert result["PY"] == 1
        assert result["PYA"] == 0
        assert result["PTV"] == 50


@pytest.mark.app
def test_get_vial_info_not_found(liconic_inventory_adapter):
    """
    Test vial lookup returns None when tube not found (HTTP 404).
    """
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        # Mock a 404 response
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.headers = {}
        mock_get.return_value = mock_response
        
        # Call the method
        result = liconic_inventory_adapter.get_vial_info("UNKNOWN_BARCODE")
        
        # Assertions
        ic(result)
        assert result is None


@pytest.mark.app
def test_get_vial_info_timeout(liconic_inventory_adapter):
    """
    Test vial lookup returns None on timeout.
    """
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        # Mock a timeout exception
        import requests
        mock_get.side_effect = requests.exceptions.Timeout()
        
        # Call the method
        result = liconic_inventory_adapter.get_vial_info("MX1000")
        
        # Assertions
        ic(result)
        assert result is None


@pytest.mark.app
def test_get_empty_plate_success(liconic_inventory_adapter, inventory_empty_plate_response_json):
    """
    Test successful empty plate lookup returns plate barcode (JSON response).
    """
    with open(inventory_empty_plate_response_json) as json_data:
        mock_data = json.load(json_data)
    
    # Mock the requests.get call
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        mock_get.return_value = create_mock_json_response(mock_data)
        
        # Call the method
        result = liconic_inventory_adapter.get_empty_plate("0.5", "Interface1")
        
        # Assertions
        ic(result)
        assert result is not None
        assert result == "PLT999"


@pytest.mark.app
def test_get_empty_plate_not_found(liconic_inventory_adapter):
    """
    Test empty plate lookup returns None when no plate available (HTTP 404).
    """
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        # Mock a 404 response
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.headers = {}
        mock_get.return_value = mock_response
        
        # Call the method
        result = liconic_inventory_adapter.get_empty_plate("0.5", "Interface1")
        
        # Assertions
        ic(result)
        assert result is None


@pytest.mark.app
def test_get_vials_batch_success(liconic_inventory_adapter):
    """
    Test batch lookup of multiple tubes, some found and some not found.
    """
    # Mock response data for tubes
    vial1_data = {
        "TubeBarcode": "MX1000",
        "PlateBarcode": "PLT001",
        "PX": 1,
        "PY": 1,
        "PYA": 0,
        "PTV": 50
    }
    
    vial2_data = {
        "TubeBarcode": "MX10001",
        "PlateBarcode": "PLT001",
        "PX": 1,
        "PY": 2,
        "PYA": 0,
        "PTV": 50
    }
    
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        # Create mock responses that alternate for multiple calls
        mock_responses = [
            create_mock_json_response(vial1_data),   # MX1000 - found
            create_mock_json_response(vial2_data),   # MX10001 - found
            MagicMock(status_code=404, headers={}),  # UNKNOWN - not found
        ]
        
        mock_get.side_effect = mock_responses
        
        # Call the method with list of barcodes
        result = liconic_inventory_adapter.get_vials_batch(["MX1000", "MX10001", "UNKNOWN_BARCODE"])
        
        # Assertions
        ic(result)
        assert len(result) == 2  # Only 2 tubes found
        assert result[0]["TubeBarcode"] == "MX1000"
        assert result[1]["TubeBarcode"] == "MX10001"


# -------------------------------------------------------------------------
# XML Response Tests
# -------------------------------------------------------------------------

@pytest.mark.app
def test_get_vial_info_xml_response(liconic_inventory_adapter):
    """
    Test vial lookup with XML response (Liconic native format).
    """
    xml_response = """<?xml version="1.0" encoding="UTF-8"?>
    <Tube>
        <TubeBarcode>FB04600237</TubeBarcode>
        <PlateBarcode>PLT002</PlateBarcode>
        <PX>3</PX>
        <PY>B</PY>
        <PYA>0</PYA>
        <PTV>100</PTV>
    </Tube>
    """
    
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        mock_get.return_value = create_mock_xml_response(xml_response)
        
        result = liconic_inventory_adapter.get_vial_info("FB04600237")
        
        ic(result)
        assert result is not None
        assert result["TubeBarcode"] == "FB04600237"
        assert result["PlateBarcode"] == "PLT002"
        assert result["PX"] == 3
        assert result["PY"] == "B"  # Letter positions stay as strings
        assert result["PTV"] == 100


@pytest.mark.app
def test_get_empty_plate_xml_response(liconic_inventory_adapter):
    """
    Test empty plate lookup with XML response.
    """
    xml_response = """<?xml version="1.0" encoding="UTF-8"?>
    <Plate>
        <PlateBarcode>PLT888</PlateBarcode>
        <PlateType>0.5</PlateType>
    </Plate>
    """
    
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        mock_get.return_value = create_mock_xml_response(xml_response)
        
        result = liconic_inventory_adapter.get_empty_plate("0.5", "Interface1")
        
        ic(result)
        assert result == "PLT888"


@pytest.mark.app
def test_parse_xml_with_namespace(liconic_inventory_adapter):
    """
    Test XML parsing handles Liconic namespace (http://regeneron.liconic.com).
    """
    xml_response = """<?xml version="1.0" encoding="UTF-8"?>
    <Tube xmlns="http://regeneron.liconic.com">
        <TubeBarcode>NS1234</TubeBarcode>
        <PlateBarcode>PLT_NS</PlateBarcode>
        <PX>5</PX>
        <PY>D</PY>
    </Tube>
    """
    
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        mock_get.return_value = create_mock_xml_response(xml_response)
        
        result = liconic_inventory_adapter.get_vial_info("NS1234")
        
        ic(result)
        assert result is not None
        assert result["TubeBarcode"] == "NS1234"
        assert result["PlateBarcode"] == "PLT_NS"


@pytest.mark.app
def test_configurable_endpoints():
    """
    Test that endpoint paths can be overridden via constructor.
    """
    custom_endpoints = {
        "tube_lookup": "/custom/tubes/{barcode}",
        "empty_plate": "/custom/plates/empty"
    }
    
    adapter = inventory.LiconicInventoryAdapter(
        liconic_hostname="test-host",
        liconic_port=9999,
        endpoint_paths=custom_endpoints
    )
    
    assert adapter.endpoints["tube_lookup"] == "/custom/tubes/{barcode}"
    assert adapter.endpoints["empty_plate"] == "/custom/plates/empty"
    # Default should still be present for non-overridden endpoints
    assert "plate_lookup" in adapter.endpoints
