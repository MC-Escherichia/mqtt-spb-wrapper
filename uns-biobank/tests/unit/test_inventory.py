import pytest
from unsbiobank.adapters import inventory
from icecream import ic
import json
from unittest.mock import MagicMock, patch


@pytest.fixture
def liconic_inventory_adapter():
    """
    Create a LiconicInventoryAdapter instance with test hostname/port.
    """
    return inventory.LiconicInventoryAdapter(liconic_hostname="TTLSWNPR149153", liconic_port=8080)


@pytest.mark.app
def test_get_vial_info_success(liconic_inventory_adapter, inventory_vial_response_json):
    """
    Test successful vial lookup returns correct tube position data.
    """
    with open(inventory_vial_response_json) as json_data:
        mock_response = json.load(json_data)
    
    # Mock the requests.get call
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        # Create a mock response object
        mock_http_response = MagicMock()
        mock_http_response.status_code = 200
        mock_http_response.json.return_value = mock_response
        mock_get.return_value = mock_http_response
        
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
        mock_http_response = MagicMock()
        mock_http_response.status_code = 404
        mock_get.return_value = mock_http_response
        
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
    Test successful empty plate lookup returns plate barcode.
    """
    with open(inventory_empty_plate_response_json) as json_data:
        mock_response = json.load(json_data)
    
    # Mock the requests.get call
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        # Create a mock response object
        mock_http_response = MagicMock()
        mock_http_response.status_code = 200
        mock_http_response.json.return_value = mock_response
        mock_get.return_value = mock_http_response
        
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
        mock_http_response = MagicMock()
        mock_http_response.status_code = 404
        mock_get.return_value = mock_http_response
        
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
    # Mock response for first tube (found)
    vial1_response = {
        "TubeBarcode": "MX1000",
        "PlateBarcode": "PLT001",
        "PX": 1,
        "PY": 1,
        "PYA": 0,
        "PTV": 50
    }
    
    # Mock response for second tube (found)
    vial2_response = {
        "TubeBarcode": "MX10001",
        "PlateBarcode": "PLT001",
        "PX": 1,
        "PY": 2,
        "PYA": 0,
        "PTV": 50
    }
    
    with patch('unsbiobank.adapters.inventory.requests.get') as mock_get:
        # Create mock responses that alternate for multiple calls
        mock_responses = []
        
        # Response for MX1000
        response1 = MagicMock()
        response1.status_code = 200
        response1.json.return_value = vial1_response
        mock_responses.append(response1)
        
        # Response for MX10001
        response2 = MagicMock()
        response2.status_code = 200
        response2.json.return_value = vial2_response
        mock_responses.append(response2)
        
        # Response for UNKNOWN (404)
        response3 = MagicMock()
        response3.status_code = 404
        mock_responses.append(response3)
        
        mock_get.side_effect = mock_responses
        
        # Call the method with list of barcodes
        result = liconic_inventory_adapter.get_vials_batch(["MX1000", "MX10001", "UNKNOWN_BARCODE"])
        
        # Assertions
        ic(result)
        assert len(result) == 2  # Only 2 tubes found
        assert result[0]["TubeBarcode"] == "MX1000"
        assert result[1]["TubeBarcode"] == "MX10001"
