"""
Adapter for querying tube and plate inventory data from Liconic REST API.

Queries the Liconic biobank server to retrieve:
- Tube location data (plate barcode, position X/Y/A, volume)
- Empty plate availability at target interfaces

Pattern follows existing biobankapi.py REST call pattern (get_jobstatuses).

Endpoints are configurable via config or constructor. Default placeholders
should be validated against actual Liconic REST_Interface documentation.
"""

import requests
import xml.etree.ElementTree as ET
from loguru import logger
from icecream import ic
from unsbiobank.service_layer import config


# Default endpoint paths (configurable via inventory_endpoints in config)
DEFAULT_ENDPOINTS = {
    "tube_lookup": "/xml/inventory/tube/{barcode}",      # Placeholder - confirm with Liconic docs
    "empty_plate": "/xml/inventory/empty_plate",          # Placeholder - confirm with Liconic docs
    "plate_lookup": "/xml/inventory/plate/{barcode}",     # Placeholder - confirm with Liconic docs
}


class LiconicInventoryAdapter:
    """
    Queries tube and plate inventory data from Liconic REST API.
    
    Supports both XML and JSON responses (auto-detected from Content-Type).
    Uses the same Liconic hostname/port as existing biobankapi.py WebSocket connection.
    
    Endpoints can be configured via:
    1. Constructor parameters (endpoint_paths dict)
    2. Config file (inventory_endpoints section)
    3. Default placeholders in DEFAULT_ENDPOINTS
    """
    
    def __init__(
        self, 
        liconic_hostname: str = None, 
        liconic_port: int = None,
        endpoint_paths: dict = None,
        env: str = "dev"
    ):
        """
        Initialize Liconic inventory adapter.
        
        Args:
            liconic_hostname: Liconic server hostname 
            liconic_port: Liconic server port
                         If None, uses config from liconicapi1 settings
            endpoint_paths: Dict of endpoint path templates to override defaults.
                           Keys: tube_lookup, empty_plate, plate_lookup
            env: Environment key for config lookup ("dev", "test", "prod")
        """
        # Load config for hostname/port
        if liconic_hostname is None or liconic_port is None:
            self.conf = config.configfile.get(env, {}).get("liconicapi1", {})
            self.hostname = self.conf.get("hostname", "localhost")
            self.port = self.conf.get("port", 8080)
        else:
            self.hostname = liconic_hostname
            self.port = liconic_port
            self.conf = {}
        
        self.base_url = f"http://{self.hostname}:{self.port}/Scheduler/webresources"
        
        # Load endpoint paths with fallback chain: constructor -> config -> defaults
        config_endpoints = self.conf.get("inventory_endpoints", {})
        self.endpoints = {**DEFAULT_ENDPOINTS, **config_endpoints, **(endpoint_paths or {})}
        
        logger.info(f"LiconicInventoryAdapter initialized with base_url: {self.base_url}")
        logger.debug(f"Inventory endpoints: {self.endpoints}")

    # -------------------------------------------------------------------------
    # Response Parsing Helpers (support both XML and JSON)
    # -------------------------------------------------------------------------
    
    def _parse_response(self, response: requests.Response, expected_type: str = "auto") -> dict:
        """
        Parse HTTP response, auto-detecting XML or JSON based on Content-Type.
        
        Args:
            response: requests.Response object
            expected_type: "xml", "json", or "auto" (default)
            
        Returns:
            Parsed dict, or None if parsing fails
        """
        content_type = response.headers.get("Content-Type", "").lower()
        
        # Auto-detect format
        if expected_type == "auto":
            if "xml" in content_type or response.text.strip().startswith("<?xml") or response.text.strip().startswith("<"):
                expected_type = "xml"
            else:
                expected_type = "json"
        
        try:
            if expected_type == "xml":
                return self._parse_xml_response(response.text)
            else:
                return response.json()
        except Exception as e:
            logger.warning(f"Failed to parse response as {expected_type}: {e}")
            return None
    
    def _parse_xml_response(self, xml_text: str) -> dict:
        """
        Parse XML response into a dict matching the expected vial/plate format.
        
        Handles common Liconic XML structures like:
        <Tube><TubeBarcode>X</TubeBarcode><PX>1</PX>...</Tube>
        <Plate><PlateBarcode>Y</PlateBarcode>...</Plate>
        
        Returns:
            dict with extracted fields, or raises exception on parse failure
        """
        root = ET.fromstring(xml_text)
        
        # Handle namespaces (Liconic uses http://regeneron.liconic.com)
        ns = {}
        if root.tag.startswith("{"):
            ns_uri = root.tag.split("}")[0][1:]
            ns = {"ns": ns_uri}
            # Helper to find with or without namespace
            def find(elem, tag):
                result = elem.find(f"ns:{tag}", ns) if ns else None
                return result if result is not None else elem.find(tag)
        else:
            def find(elem, tag):
                return elem.find(tag)
        
        result = {}
        
        # Extract tube-related fields
        for tag in ["TubeBarcode", "Barcode", "TbBCR"]:
            elem = find(root, tag)
            if elem is not None and elem.text:
                result["TubeBarcode"] = elem.text
                break
        
        for tag in ["PlateBarcode", "RckBCR"]:
            elem = find(root, tag)
            if elem is not None and elem.text:
                result["PlateBarcode"] = elem.text
                break
        
        # Position and volume fields
        for field in ["PX", "PY", "PYA", "PTV", "PlateType"]:
            elem = find(root, field)
            if elem is not None and elem.text:
                # Try to convert numeric values
                try:
                    result[field] = int(elem.text)
                except ValueError:
                    result[field] = elem.text
        
        return result


    # -------------------------------------------------------------------------
    # Public API Methods
    # -------------------------------------------------------------------------
    
    def get_vial_info(self, tube_barcode: str) -> dict:
        """
        Get tube's current plate location and position from Liconic.
        
        Makes REST request to Liconic to query tube inventory by barcode.
        Supports both XML and JSON responses (auto-detected).
        
        Args:
            tube_barcode: The tube's barcode (e.g., "MX1000")
            
        Returns:
            dict with keys: TubeBarcode, PlateBarcode, PX, PY, PYA, PTV
            None if tube not found or error occurs
        """
        ic(f"Looking up vial: {tube_barcode}")
        
        try:
            # Build endpoint URL from configurable path template
            endpoint_path = self.endpoints["tube_lookup"].format(barcode=tube_barcode)
            endpoint = f"{self.base_url}{endpoint_path}"
            
            # Log the actual URL being called
            logger.info(f"GET {endpoint}")
            
            response = requests.get(endpoint, timeout=5)
            logger.info(f"Response status: {response.status_code}, body: {response.text[:200] if response.text else 'empty'}")
            
            if response.status_code != 200:
                logger.warning(f"Tube {tube_barcode} not found (HTTP {response.status_code})")
                return None
            
            # Parse response (auto-detect XML or JSON)
            vial_data = self._parse_response(response)
            if vial_data is None:
                logger.warning(f"Could not parse Liconic response for tube {tube_barcode}")
                return None
            
            # Normalize result with defaults
            vial_info = {
                "TubeBarcode": vial_data.get("TubeBarcode", tube_barcode),
                "PlateBarcode": vial_data.get("PlateBarcode"),
                "PX": vial_data.get("PX", 0),
                "PY": vial_data.get("PY", 0),
                "PYA": vial_data.get("PYA", 0),
                "PTV": vial_data.get("PTV", 50)
            }
            ic(vial_info)
            return vial_info
            
        except requests.exceptions.Timeout:
            logger.error(f"Timeout querying Liconic for tube {tube_barcode}")
            return None
        except Exception as e:
            logger.error(f"Error looking up vial {tube_barcode}: {e}")
            return None
    
    def get_empty_plate(self, plate_type: str, target: str) -> str:
        """
        Find an available empty plate at target interface.
        
        Makes REST request to Liconic to query empty plate availability.
        Supports both XML and JSON responses (auto-detected).
        
        Args:
            plate_type: Plate type (e.g., "1.9", "0.5")
            target: Target interface (e.g., "Interface1", "Storage11")
            
        Returns:
            Plate barcode string, or None if no empty plate available
        """
        ic(f"Looking for empty {plate_type} plate at {target}")
        
        try:
            # Build endpoint URL from configurable path
            endpoint_path = self.endpoints["empty_plate"]
            endpoint = f"{self.base_url}{endpoint_path}"
            params = {
                "plate_type": plate_type,
                "target": target
            }
            
            response = requests.get(endpoint, params=params, timeout=5)
            
            if response.status_code != 200:
                logger.warning(f"No empty {plate_type} plate found at {target} (HTTP {response.status_code})")
                return None
            
            # Parse response (auto-detect XML or JSON)
            plate_data = self._parse_response(response)
            if plate_data is None:
                logger.warning(f"Could not parse Liconic response for empty plate")
                return None
            
            empty_plate = plate_data.get("PlateBarcode")
            
            if empty_plate:
                ic(f"Found empty plate: {empty_plate}")
                return empty_plate
            else:
                logger.warning(f"Empty plate response missing PlateBarcode: {plate_data}")
                return None
            
        except requests.exceptions.Timeout:
            logger.error(f"Timeout querying Liconic for empty plate at {target}")
            return None
        except Exception as e:
            logger.error(f"Error finding empty plate: {e}")
            return None
    
    def get_vials_batch(self, tube_barcodes: list) -> list:
        """
        Look up multiple tubes at once.
        
        Args:
            tube_barcodes: List of tube barcodes
            
        Returns:
            List of vial info dicts (excludes tubes not found)
        """
        vials = []
        not_found = []
        
        for barcode in tube_barcodes:
            vial_info = self.get_vial_info(barcode)
            if vial_info:
                vials.append(vial_info)
            else:
                not_found.append(barcode)
        
        if not_found:
            logger.warning(f"Vials not found: {not_found}")
        
        return vials
    
    def get_plate_info(self, plate_barcode: str) -> dict:
        """
        Get plate contents and occupied positions from Liconic.
        
        Queries the plate layout to determine which positions have tubes.
        
        NOTE: Currently unused - position allocator starts from A1 on empty plates.
        TODO: Implement when continuing from partially-filled plates is needed if we continue with that.
        
        Args:
            plate_barcode: The plate's barcode
            
        Returns:
            dict with keys:
                PlateBarcode: str
                PlateType: str (e.g., "0.5ml", "1.9ml")
                Tubes: list of dicts with PX, PY, PYA, TubeBarcode
            None if plate not found or error occurs
        """
        # TODO: Implement when continuing from partially-filled plates is needed
        logger.debug(f"get_plate_info called for {plate_barcode} - not implemented")
        return None