"""
Adapter for querying tube and plate inventory data from Liconic REST API.

Queries the Liconic biobank server to retrieve:
- Tube location data (plate barcode, position X/Y/A, volume)
- Empty plate availability at target interfaces

Pattern follows existing biobankapi.py REST call pattern (get_jobstatuses).

#TODO: Confirm exact REST endpoints with Liconic.
"""

import requests
from loguru import logger
from icecream import ic
from unsbiobank.service_layer import config


class LiconicInventoryAdapter:
    """
    Queries tube and plate inventory data from Liconic REST API.
    
    Uses the same Liconic hostname/port as existing biobankapi.py WebSocket connection.
    """
    
    def __init__(self, liconic_hostname: str = None, liconic_port: int = None):
        """
        Initialize Liconic inventory adapter.
        
        Args:
            liconic_hostname: Liconic server hostname 
            liconic_port: Liconic server port
                         If None, uses config from biobankapi1 settings
        """
        if liconic_hostname is None or liconic_port is None:
            # Use config pattern from biobankapi.py
            self.conf = config.configfile["dev"]["liconicapi1"]
            self.hostname = self.conf["hostname"]
            self.port = self.conf["port"]
        else:
            self.hostname = liconic_hostname
            self.port = liconic_port
        
        self.base_url = f"http://{self.hostname}:{self.port}/Scheduler/webresources"
        logger.info(f"LiconicInventoryAdapter initialized with base_url: {self.base_url}")
    
    def get_vial_info(self, tube_barcode: str) -> dict:
        """
        Get tube's current plate location and position from Liconic.
        
        Makes REST request to Liconic to query tube inventory by barcode.
        
        Args:
            tube_barcode: The tube's barcode (e.g., "MX1000")
            
        Returns:
            dict with keys: TubeBarcode, PlateBarcode, PX, PY, PYA, PTV
            None if tube not found or error occurs
        """
        ic(f"Looking up vial: {tube_barcode}")
        
        try:
            # TODO: Confirm exact REST endpoint from Liconic API for tube lookup
            # Placeholder endpoint - needs validation with actual Liconic API
            endpoint = f"{self.base_url}/xml/inventory/tube/{tube_barcode}"
            
            response = requests.get(endpoint, timeout=5)
            
            if response.status_code != 200:
                logger.warning(f"Tube {tube_barcode} not found (HTTP {response.status_code})")
                return None
            
            # TODO: Parse response XML/JSON and extract tube location data
            # Current placeholder - assumes JSON response format:
            # {"TubeBarcode": "...", "PlateBarcode": "...", "PX": 1, "PY": 1, "PYA": 0, "PTV": 50}
            
            try:
                vial_data = response.json()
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
            except ValueError:
                logger.warning(f"Could not parse Liconic response for tube {tube_barcode}")
                return None
            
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
        
        Args:
            plate_type: Plate type (e.g., "1.9", "0.5")
            target: Target interface (e.g., "Interface1", "Storage11")
            
        Returns:
            Plate barcode string, or None if no empty plate available
        """
        ic(f"Looking for empty {plate_type} plate at {target}")
        
        try:
            # TODO: Confirm exact REST endpoint from Liconic API for empty plate lookup
            # Placeholder endpoint - needs validation with actual Liconic API
            endpoint = f"{self.base_url}/xml/inventory/empty_plate"
            params = {
                "plate_type": plate_type,
                "target": target
            }
            
            response = requests.get(endpoint, params=params, timeout=5)
            
            if response.status_code != 200:
                logger.warning(f"No empty {plate_type} plate found at {target} (HTTP {response.status_code})")
                return None
            
            # TODO: Parse response and extract empty plate barcode
            # Current placeholder - assumes JSON response format:
            # {"PlateBarcode": "PLT999", "PlateType": "0.5"}
            
            try:
                plate_data = response.json()
                empty_plate = plate_data.get("PlateBarcode")
                
                if empty_plate:
                    ic(f"Found empty plate: {empty_plate}")
                    return empty_plate
                else:
                    logger.warning(f"Empty plate response missing PlateBarcode: {plate_data}")
                    return None
            except ValueError:
                logger.warning(f"Could not parse Liconic response for empty plate")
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