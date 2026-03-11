import abc
from dataclasses import dataclass, asdict, field
from typing import List, Dict, Optional, Callable
import sys
from unsbiobank.domain.udt import Plate, Tube,  Parameter
from unsbiobank.domain import util
from unsbiobank.domain.position_allocator import (
    PositionAllocator, TubePosition, DestinationPlate,
    create_allocator_for_pick_job, validate_tube_plate_compatibility,
    get_plate_config, NoEmptyPlatesError
)
import datetime
from icecream import ic
import json
from loguru import logger

class Command(metaclass=abc.ABCMeta):
    pass

# writing events and commands having an event class (internal) and 
# an external event class which specifies the topic (would be a class property) to publish to

@dataclass
class ImportCommand(Command):
    cmdid: str
    userid: str #do we need a new ID primarily for this project?
    partition: str #so far we only know one partition per system
    transferstation: str
    plate: Plate #plates will also have tube data within each one..
    biobankid: str=None #use it to figure out which hostname to send to by using tube size of the plate
    parameters: List[str]=None #for additional functional params
    #barcode: str
    
    #puts together formatted xml file using the class fields
    def toxml(self): #convert tube positions to px pya among other things in xml file
        """
        Converts the command to an XML string for API communication.
        """
        if self.biobankid == 3:
            logger.error("Incorrect plate type size specified. This should not happen")
            #TODO for incorrect platetypes, we should make a custom error response from our side to UNS
            return
        
        json_data = {"STXRequest": {
                            "Command": {
                                "ID": self.cmdid,
                                "Cmd": "StorePlate",
                                "User": self.userid,
                                "Partition": self.partition,
                                "Transferstation": self.transferstation
                            }
                        }
                     }

        if self.parameters is not None:
            json_data['STXRequest']['Command']['Parameters'] = self.parameters

        #for multiple plates in a command!!
        #for plate in self.plates:
            #make tube position json before setting up new plate json
        tube_json = []
        # TbT (Tube Type): 0 = auto-detect/default tube type for the plate
        for tube in self.plate.tubes:
            ptb = {"TbBCR": tube.barcode, "TbT": "0", "TbUID": self.userid}  # TbUID holds userid for tracking tube ownership
            # Include optional molecule metadata if present
            if tube.molecule:     # TbM - Molecule (REGN...)
                ptb["TbM"] = tube.molecule
            tube.position["PTb"] = ptb
            # Add sample_name to INFO tag if present (PMN... format)
            # INFO and TbM are optional
            if tube.sample_name:
                tube.position["INFO"] = {"SmpBRC": tube.sample_name}
            tube_json.append(tube.position)
        #tube_json = [tube.position for tube in self.plate.tubes]
        
        # if '1.9' in self.plate.size:
        #     self.biobankid = 2
        # elif '.5' in self.plate.size:
        #     self.biobankid = 1
        # else: 
        #     self.biobankid = 3 
        #     return #if wrong ml type what to do to handle?
            
        json_data["STXRequest"]["Plates"] = {
                            "PltBCR": self.plate.barcode,   #TODO needs work as barcode solution still TBD either use this or PltUID
                            "PltTPos": tube_json,
                            "PltType": "1" if self.biobankid == 1 else "2"  # Use string format for simulator
                        }
        
        #picks out platetype from plates
        #throws error if plate is empty
        logger.info(json.dumps(json_data))
        return util.json_to_xml(json.dumps(json_data))

    #maps a plate's size to a specific type
    def tube_size_to_host(self, plate):
        ic(plate.size)
        #if plate size matches a type, reiterate which partition it will go to by the size. return self
        return self

@dataclass
class ExportCommand(Command):
    cmdid: str #uses timestamp to create unique iding of command sent
    userid: str
    transferstation: str
    #plates: List[Plate] #plates will also have tube data within each one..
    parameters: List[str]=None #assuming 
    barcode: str=None #barcode of plate being extracted
    biobankid: str=None
    
    def toxml(self): #convert tube positions to px pya among other things in xml file
        
        if self.biobankid == 3:
            logger.error("Incorrect plate type size specified. This should not happen")
            #TODO for incorrect platetypes, we should make a custom error response from our side to UNS
            return
        
        json_data = {"STXRequest": {
                            "Command": {
                                "ID": self.cmdid,
                                "Cmd": "RetrievePlate",
                                "User": self.userid,
                                "Transferstation": self.transferstation
                            }
                        }
                     }
        if self.parameters != None:
            json_data['STXRequest']['Command']['Parameters'] = self.parameters
        if self.barcode != None:
            json_data['STXRequest']['Plates'] = {"PltBCR": self.barcode}
        logger.info(json.dumps(json_data))
        return util.json_to_xml(json.dumps(json_data))
    

@dataclass
class PickCommand(Command):
    """
    Command for picking tubes with explicit per-tube positioning.
    
    Supports two plate types with different dimensions:
    - 0.5ml plates: 96 positions (12 columns × 8 rows, A-H)
    - 1.9ml plates: 48 positions (8 columns × 6 rows, A-F)
    
    Tubes must match plate type - 1.9ml tubes go only in 1.9ml plates.
    
    Generates XML conforming to Liconic REST API PickTubes format (page 41):
    <STXRequest>
        <Command>
            <ID>...</ID>
            <Cmd>PickTubes</Cmd>
            <User>...</User>
            <Partition>...</Partition>
            <Parameters>...</Parameters>
        </Command>
        <Tubes>
            <Tube>barcode1</Tube>
            <Plate>
                <PltBCR>[Plate1]</PltBCR>
                <Plates>
                    <PltPos>
                        <PX>1</PX>
                        <PY>2</PY>
                        <PYA>A</PYA>
                    </PltPos>
                </Plates>
            </Plate>
        </Tubes>
        <!-- Repeat Tubes element for each tube -->
    </STXRequest>
    """
    cmdid: str  # Uses timestamp to create unique ID of command sent
    userid: str
    partition: str = None  # Optional - source partition
    parameters: List[str] = None
    tubes: List = None  # List of tube barcodes (strings) or tube dicts with position info
    biobankid: str = None
    # Fields for per-tube positioning
    destination_plate_barcode: str = None  # Explicit destination plate barcode
    plate_type: str = "0.5ml"  # Plate type (0.5ml [default] or 1.9ml)
    tube_type: str = "0.5ml"  # Tube type for validation (defaults to plate_type if None)
    target_interface: str = "Interface11"  # Target interface for empty plate lookup
    tube_positions: List[TubePosition] = field(default_factory=list)  # Allocated positions
    include_positions: bool = True  # Feature flag: include positions by default
    # Inventory callback (injected from service layer)
    _get_empty_plate_callback: Callable = field(default=None, repr=False)
    # Position allocator (created on demand)
    _allocator: PositionAllocator = field(default=None, repr=False)
    
    def __post_init__(self):
        """Initialize tube type if not provided."""
        if self.tube_type is None:
            self.tube_type = self.plate_type
    
    def _get_allocator(self) -> PositionAllocator:
        """Get or create the position allocator."""
        if self._allocator is None:
            self._allocator = create_allocator_for_pick_job(
                plate_type=self.plate_type,
                target_interface=self.target_interface,
                plate_barcode=self.destination_plate_barcode,
                get_empty_plate_callback=self._get_empty_plate_callback
            )
        return self._allocator
    
    def set_inventory_callbacks(
        self,
        get_empty_plate: Callable[[str, str], Optional[str]],
        get_plate_info: Callable[[str], Optional[dict]] = None
    ):
        """
        Set inventory callback for plate lookup.
        
        Args:
            get_empty_plate: Function(plate_type, target_interface) -> plate_barcode or None
            get_plate_info: Unused, kept for API compatibility
        
        TODO: Use get_plate_info when continuing from partially-filled plates is implemented
        """
        self._get_empty_plate_callback = get_empty_plate
        # Reset allocator so it picks up new callbacks
        self._allocator = None
    
    def getallbarcodes(self) -> List[str]:
        """Extract all tube barcodes from tubes list (handles strings and dicts)."""
        barcodes = []
        if not self.tubes:
            return barcodes
        for tube in self.tubes:
            if isinstance(tube, str):
                barcodes.append(tube)
            elif isinstance(tube, dict):
                barcode = tube.get("Tube") or tube.get("TubeBarcode") or tube.get("RckBCR")
                if barcode:
                    barcodes.append(barcode)
        return barcodes
    
    def allocate_positions(self) -> List[TubePosition]:
        """
        Allocate positions for all tubes in the command.
        
        Assigns sequential positions on destination plate(s) in row-major order.
        Requests new plates from inventory when current plate fills up.
        
        Validates tube type matches plate type before allocation.
        
        Returns:
            List of TubePosition objects with assigned positions.
            
        Raises:
            ValueError: If tubes cannot be allocated (no plates, type mismatch, etc.)
            NoEmptyPlatesError: If no empty plates are available in inventory
        """
        barcodes = self.getallbarcodes()
        if not barcodes:
            logger.warning("No tubes to allocate positions for")
            return []
        
        allocator = self._get_allocator()
        
        if self.destination_plate_barcode:
            self.tube_positions = allocator.allocate_with_explicit_plate(
                barcodes, self.destination_plate_barcode, tube_type=self.tube_type
            )
        else:
            self.tube_positions = allocator.allocate_tubes(barcodes, tube_type=self.tube_type)
        
        logger.info(f"Allocated positions for {len(self.tube_positions)} tubes across "
                   f"{len(allocator.plates)} plate(s)")
        return self.tube_positions
    
    def get_position_for_tube(self, tube_barcode: str) -> Optional[TubePosition]:
        """Get the allocated position for a specific tube."""
        return self._get_allocator().tube_positions.get(tube_barcode)
    
    def get_plates_summary(self) -> Dict[str, int]:
        """Get summary of tubes allocated per plate."""
        return self._get_allocator().get_plates_summary()
    
    def validate_positions(self) -> tuple:
        """
        Validate that all tubes have assigned positions.
        
        Returns:
            Tuple of (is_valid, list_of_error_messages).
        """
        errors = []
        barcodes = self.getallbarcodes()
        
        if not barcodes:
            return True, []
        
        # Check if positions have been allocated
        if not self.tube_positions:
            errors.append("No positions have been allocated. Call allocate_positions() first.")
            return False, errors
        
        # Validate each tube has a position
        for barcode in barcodes:
            pos = self.get_position_for_tube(barcode)
            if pos is None:
                errors.append(f"Tube {barcode} does not have an assigned position")
            else:
                is_valid, error = pos.validate()
                if not is_valid:
                    errors.append(error)
        
        return len(errors) == 0, errors
    
    def toxml(self) -> str:
        """
        Convert PickCommand to XML for Liconic API.
        
        Generates XML format matching Liconic PickTubes API (page 41):
        - Includes per-tube positioning with PltBCR and PltPos elements
        - Supports multiple tubes with automatic position allocation
        
        Returns:
            XML string ready for API submission.
            
        Raises:
            ValueError: If positions cannot be validated.
        """
        if self.biobankid == 3:
            logger.error("Incorrect plate type size specified. This should not happen")
            return None
        
        # Allocate positions if not already done
        if self.include_positions and not self.tube_positions:
            self.allocate_positions()
        
        # Validate positions before building XML
        if self.include_positions and self.tube_positions:
            is_valid, errors = self.validate_positions()
            if not is_valid:
                error_msg = "; ".join(errors)
                logger.error(f"Position validation failed: {error_msg}")
                raise ValueError(f"Pick command validation failed: {error_msg}")
        
        # Build command section
        json_data = {
            "STXRequest": {
                "Command": {
                    "ID": self.cmdid,
                    "Cmd": "PickTubes",
                    "User": self.userid,
                }
            }
        }
        
        # Add partition if specified
        if self.partition:
            json_data['STXRequest']['Command']['Partition'] = self.partition
        
        # Add parameters if specified
        if self.parameters is not None:
            json_data['STXRequest']['Command']['Parameters'] = self.parameters
        
        # Build Tubes list with per-tube positioning (page 41 format)
        tubes_list = []
        
        if self.include_positions and self.tube_positions:
            # Build XML with explicit positions per REST Interface manual page 41
            for pos in self.tube_positions:
                tube_entry = {
                    "Tube": pos.tube_barcode,
                    "Plate": {
                        "PltBCR": pos.plate_barcode,
                        "Plates": {
                            "PltPos": {
                                "PX": str(pos.px),
                                "PY": str(pos.py),
                                "PYA": pos.pya
                            }
                        }
                    }
                }
                tubes_list.append(tube_entry)
        else:
            # Fallback: simple tube list without positions
            for tube in self.tubes:
                if isinstance(tube, str):
                    tubes_list.append({"Tube": tube})
                elif isinstance(tube, dict):
                    barcode = tube.get("Tube") or tube.get("TubeBarcode") or tube.get("RckBCR")
                    if barcode:
                        tubes_list.append({"Tube": barcode})
                    else:
                        logger.warning(f"Could not extract barcode from tube dict: {tube}")
                else:
                    logger.warning(f"Unknown tube format: {tube}")
        
        # xmltodict will create multiple <Tubes> elements from a list
        json_data['STXRequest']["Tubes"] = tubes_list
        
        logger.info(json.dumps(json_data, indent=2))
        return util.json_to_xml(json.dumps(json_data))
    
    def toxml_without_positions(self) -> str:
        """
        Generate XML without position information (legacy format).
        
        Useful for single-tube picks where positions may be optional.
        
        Returns:
            XML string in simple format.
        """
        original_flag = self.include_positions
        self.include_positions = False
        try:
            return self.toxml()
        finally:
            self.include_positions = original_flag
