"""
Position Allocator for Pick Jobs

Allocates tube positions on destination plates for pick operations.
Follows Liconic REST API conventions per REST_Interface_Description manual page 41.

Plate dimensions by type:
- 0.5ml plates: 96 tubes (12 columns × 8 rows, A-H)
- 1.9ml plates: 48 tubes (8 columns × 6 rows, A-F)

Position allocation uses row-major order:
- 0.5ml: A1→A12, B1→B12, ..., H1→H12
- 1.9ml: A1→A8, B1→B8, ..., F1→F8

Note: Allocator tracks positions only for the current job. Each pick job creates
a fresh allocator that starts from position A1 on a new empty plate.

TODO: Support continuing from a partially-filled target plate (track occupied positions)
TODO: Support querying plate contents from inventory to skip occupied positions
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple, Callable
from loguru import logger


# Plate configuration by type
# Format: { plate_type: (columns, rows, row_letters) }
PLATE_CONFIGS = {
    "0.5ml": {
        "columns": 12,
        "rows": 8,
        "row_letters": ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'],
        "capacity": 96
    },
    "0.5": {  # Alias
        "columns": 12,
        "rows": 8,
        "row_letters": ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'],
        "capacity": 96
    },
    "1.9ml": {
        "columns": 8,
        "rows": 6,
        "row_letters": ['A', 'B', 'C', 'D', 'E', 'F'],
        "capacity": 48
    },
    "1.9": {  # Alias
        "columns": 8,
        "rows": 6,
        "row_letters": ['A', 'B', 'C', 'D', 'E', 'F'],
        "capacity": 48
    },
}

# Default 96-well config (fallback)
DEFAULT_PLATE_CONFIG = PLATE_CONFIGS["0.5ml"]


def get_plate_config(plate_type: str) -> dict:
    """
    Get plate configuration for a given plate type.
    
    Args:
        plate_type: Plate type string (e.g., "0.5ml", "1.9ml", "0.5", "1.9")
        
    Returns:
        Dict with columns, rows, row_letters, capacity
    """
    # Normalize plate type
    normalized = plate_type.lower().strip()
    
    # Try exact match first
    if normalized in PLATE_CONFIGS:
        return PLATE_CONFIGS[normalized]
    
    # Try partial match (e.g., "FluidX 0.5ml" -> "0.5ml")
    for key in PLATE_CONFIGS:
        if key in normalized:
            return PLATE_CONFIGS[key]
    
    logger.warning(f"Unknown plate type '{plate_type}', using default 96-well config")
    return DEFAULT_PLATE_CONFIG


def validate_tube_plate_compatibility(tube_type: str, plate_type: str) -> Tuple[bool, Optional[str]]:
    """
    Validate that a tube type is compatible with a plate type.
    
    Tubes and plates must match in size - 1.9ml tubes only go in 1.9ml plates,
    0.5ml tubes only go in 0.5ml plates.
    
    Args:
        tube_type: Tube type/size string
        plate_type: Plate type/size string
        
    Returns:
        Tuple of (is_compatible, error_message)
    """
    # Normalize to base size
    tube_size = "1.9" if "1.9" in tube_type else "0.5" if "0.5" in tube_type or ".5" in tube_type else None
    plate_size = "1.9" if "1.9" in plate_type else "0.5" if "0.5" in plate_type or ".5" in plate_type else None
    
    if tube_size is None:
        return False, f"Unknown tube type: {tube_type}"
    if plate_size is None:
        return False, f"Unknown plate type: {plate_type}"
    
    if tube_size != plate_size:
        return False, f"Tube type {tube_type} ({tube_size}ml) cannot go in plate type {plate_type} ({plate_size}ml)"
    
    return True, None


@dataclass
class TubePosition:
    """
    Represents a tube's target position on a destination plate.
    
    Attributes:
        tube_barcode: The tube's barcode identifier
        plate_barcode: Destination plate barcode (PltBCR)
        plate_type: Plate type (e.g., "0.5ml", "1.9ml") for validation
        px: Column position (1-12 for 0.5ml, 1-8 for 1.9ml)
        py: Row position as number (1-8 for 0.5ml, 1-6 for 1.9ml)
        pya: Row position as letter (A-H for 0.5ml, A-F for 1.9ml)
    """
    tube_barcode: str
    plate_barcode: str
    px: int
    py: int
    pya: str
    plate_type: str = "0.5ml"
    
    def to_dict(self) -> dict:
        """Convert to dictionary format for JSON serialization."""
        return {
            "Tube": self.tube_barcode,
            "PltBCR": self.plate_barcode,
            "PltPos": {
                "PX": str(self.px),
                "PY": str(self.py),
                "PYA": self.pya
            }
        }
    
    def validate(self) -> Tuple[bool, Optional[str]]:
        """
        Validate that all required position fields are present and valid for plate type.
        
        Returns:
            Tuple of (is_valid, error_message).
        """
        if not self.tube_barcode:
            return False, "Missing tube barcode"
        if not self.plate_barcode:
            return False, f"Missing plate barcode for tube {self.tube_barcode}"
        
        # Get plate config for validation
        config = get_plate_config(self.plate_type)
        max_columns = config["columns"]
        max_rows = config["rows"]
        valid_rows = config["row_letters"]
        
        if not self.px or self.px < 1 or self.px > max_columns:
            return False, f"Invalid PX position for tube {self.tube_barcode}: {self.px} (must be 1-{max_columns} for {self.plate_type})"
        if not self.py or self.py < 1 or self.py > max_rows:
            return False, f"Invalid PY position for tube {self.tube_barcode}: {self.py} (must be 1-{max_rows} for {self.plate_type})"
        if not self.pya or self.pya not in valid_rows:
            return False, f"Invalid PYA position for tube {self.tube_barcode}: {self.pya} (must be {valid_rows[0]}-{valid_rows[-1]} for {self.plate_type})"
        
        return True, None


@dataclass
class DestinationPlate:
    """
    Represents a destination plate with allocated positions for a single pick job.
    
    Plate dimensions are determined by plate_type:
    - 0.5ml: 12 columns x 8 rows (96 positions, A-H)
    - 1.9ml: 8 columns x 6 rows (48 positions, A-F)
    
    Note: This only tracks positions allocated during the current job.
    Each job starts fresh with a new empty plate from inventory.
    
    Attributes:
        barcode: Plate barcode identifier (from inventory system)
        plate_type: Plate type designation (e.g., "0.5ml", "1.9ml")
        allocated_positions: Set of (px, py) tuples allocated during this job
    
    TODO: Add occupied_positions tracking to continue from partially-filled plates
    """
    barcode: str
    plate_type: str = "0.5ml"
    allocated_positions: set = field(default_factory=set)  # Positions allocated in this job

    def __post_init__(self):
        """Initialize plate dimensions from plate type."""
        config = get_plate_config(self.plate_type)
        self._columns = config["columns"]
        self._rows = config["rows"]
        self._row_letters = config["row_letters"]
        self._capacity = config["capacity"]
    
    @property
    def columns(self) -> int:
        return self._columns
    
    @property
    def rows(self) -> int:
        return self._rows
    
    @property
    def row_letters(self) -> List[str]:
        return self._row_letters
    
    @property
    def capacity(self) -> int:
        """Total positions available on plate."""
        return self._capacity
    
    @property
    def used_positions(self) -> set:
        """All positions allocated during this job."""
        # TODO: Include occupied_positions when tracking pre-existing tubes
        return self.allocated_positions
    
    @property
    def available_count(self) -> int:
        """Number of unallocated positions."""
        return self.capacity - len(self.used_positions)
    
    def is_full(self) -> bool:
        """Check if plate has no more available positions."""
        return len(self.used_positions) >= self.capacity
    
    def get_next_position(self) -> Optional[Tuple[int, int, str]]:
        """
        Get next available position in row-major order.
        
        Returns:
            Tuple of (px, py, pya) or None if plate is full.
        
        TODO: Skip pre-occupied positions when tracking is implemented
        """
        used = self.used_positions
        # Iterate in row-major order (A1, A2, ..., An, B1, ...)
        for row_idx in range(self._rows):
            for col in range(1, self._columns + 1):
                py = row_idx + 1
                if (col, py) not in used:
                    pya = self._row_letters[row_idx]
                    return (col, py, pya)
        return None
    
    def allocate_position(self, px: int, py: int) -> bool:
        """
        Mark a position as allocated.
        
        Returns:
            True if position was successfully allocated, False if already taken.
        """
        pos = (px, py)
        if pos in self.used_positions:
            return False
        self.allocated_positions.add(pos)
        return True
    
    def clear(self):
        """Clear all allocated positions (called after job completes)."""
        self.allocated_positions.clear()


@dataclass
class PositionAllocator:
    """
    Allocates tube positions across destination plates for a single pick job.
    
    Uses inventory adapter callback to find empty plates from the biobank system.
    Each pick job should create a fresh allocator instance.
    
    Attributes:
        plate_type: Plate type for this allocation (e.g., "0.5ml", "1.9ml")
        target_interface: Target interface for finding empty plates
        plates: List of destination plates being managed (for current job only)
        tube_positions: Mapping of tube barcode -> TubePosition (for current job only)
        get_empty_plate_callback: Function to get empty plate from inventory
    
    TODO: Add get_plate_info_callback to query occupied positions on existing plates
    """
    plate_type: str = "0.5ml"
    target_interface: str = "Interface11"
    plates: List[DestinationPlate] = field(default_factory=list)
    tube_positions: Dict[str, TubePosition] = field(default_factory=dict)
    # Callback for inventory integration (optional - for explicit plate barcodes)
    get_empty_plate_callback: Optional[Callable[[str, str], Optional[str]]] = None
    # Counter for generating plate separators
    _plate_separator_counter: int = field(default=0, init=False, repr=False)
    
    def _request_empty_plate_from_inventory(self) -> Optional[str]:
        """
        Request an empty plate for picking.
        
        Uses Liconic's plate separator syntax [Plate1], [Plate2], etc.
        The Liconic system will automatically select the next available 
        empty plate when it processes the pick command.
        
        From Liconic REST API documentation:
        "The system will take the next available empty plate and start 
        picking the tubes from their source plates into this selected 
        target plate."
        
        Returns:
            Plate separator string like "[Plate1]", "[Plate2]", etc.
        """
        # If explicit callback is provided and returns a barcode, use that
        if self.get_empty_plate_callback is not None:
            plate_barcode = self.get_empty_plate_callback(self.plate_type, self.target_interface)
            if plate_barcode:
                logger.info(f"Using explicit plate barcode from inventory: {plate_barcode}")
                return plate_barcode
        
        # Use Liconic plate separator - server auto-selects empty plate
        self._plate_separator_counter += 1
        plate_separator = f"[Plate{self._plate_separator_counter}]"
        logger.info(f"Using plate separator {plate_separator} - Liconic will auto-select empty {self.plate_type} plate")
        return plate_separator
    
    def _get_or_request_plate(self) -> Optional[DestinationPlate]:
        """
        Get existing plate with space, or request a new one from inventory.
        
        Returns:
            DestinationPlate with available positions, or None if no plates available.
        """
        # Try to find existing plate with available space
        for plate in self.plates:
            if not plate.is_full():
                return plate
        
        # Request new empty plate from inventory
        plate_barcode = self._request_empty_plate_from_inventory()
        if plate_barcode is None:
            return None
        
        # Create plate object (empty plates start with no allocated positions)
        new_plate = DestinationPlate(
            barcode=plate_barcode,
            plate_type=self.plate_type
        )
        self.plates.append(new_plate)
        logger.info(f"Added destination plate from inventory: {plate_barcode} ({new_plate.available_count} positions available)")
        return new_plate

    def add_plate(self, plate_barcode: str) -> DestinationPlate:
        """
        Add a plate directly (for testing or pre-configured plates).
        
        Args:
            plate_barcode: Plate barcode
            
        Returns:
            The created DestinationPlate
        
        TODO: Add occupied_positions parameter to support partially-filled plates
        """
        plate = DestinationPlate(
            barcode=plate_barcode,
            plate_type=self.plate_type
        )
        self.plates.append(plate)
        return plate
    
    def allocate_tubes(self, tube_barcodes: List[str], tube_type: str = None) -> List[TubePosition]:
        """
        Allocate positions for a list of tubes.
        
        Args:
            tube_barcodes: List of tube barcode strings to allocate.
            tube_type: Optional tube type for validation (defaults to plate_type)
            
        Returns:
            List of TubePosition objects with assigned positions.
            
        Raises:
            ValueError: If allocation fails (no plates available, type mismatch, etc.)
        """
        # Validate tube type compatibility
        actual_tube_type = tube_type or self.plate_type
        is_compatible, error = validate_tube_plate_compatibility(actual_tube_type, self.plate_type)
        if not is_compatible:
            raise ValueError(error)
        
        positions = []
        
        for tube_barcode in tube_barcodes:
            # Skip if already allocated
            if tube_barcode in self.tube_positions:
                positions.append(self.tube_positions[tube_barcode])
                continue
            
            # Get plate with available space
            plate = self._get_or_request_plate()
            if plate is None:
                raise ValueError(
                    f"No empty {self.plate_type} plates available at {self.target_interface}. "
                    f"Cannot allocate tube {tube_barcode}. "
                    f"Already allocated: {len(positions)} tubes."
                )
            
            # Get next available position
            next_pos = plate.get_next_position()
            if next_pos is None:
                # Plate unexpectedly full - try next plate
                logger.warning(f"Plate {plate.barcode} unexpectedly full, requesting another")
                plate = self._get_or_request_plate()
                if plate is None:
                    raise ValueError(f"No more plates available for tube {tube_barcode}")
                next_pos = plate.get_next_position()
                if next_pos is None:
                    raise ValueError(f"Failed to allocate position for tube {tube_barcode}")
            
            px, py, pya = next_pos
            plate.allocate_position(px, py)
            
            # Create and store position
            tube_pos = TubePosition(
                tube_barcode=tube_barcode,
                plate_barcode=plate.barcode,
                px=px,
                py=py,
                pya=pya,
                plate_type=self.plate_type
            )
            self.tube_positions[tube_barcode] = tube_pos
            positions.append(tube_pos)
            
            logger.debug(f"Allocated tube {tube_barcode} -> plate {plate.barcode} @ ({px}, {pya})")
        
        return positions
    
    def allocate_with_explicit_plate(
        self,
        tube_barcodes: List[str],
        plate_barcode: str,
        tube_type: str = None
    ) -> List[TubePosition]:
        """
        Allocate tubes to a specific plate by barcode.
        
        Note: Assumes the plate is empty. Starts allocation from position A1.
        
        Args:
            tube_barcodes: List of tube barcodes to allocate.
            plate_barcode: Target plate barcode.
            tube_type: Optional tube type for validation
            
        Returns:
            List of TubePosition objects.
            
        Raises:
            ValueError: If plate is full or type mismatch.
        
        TODO: Query inventory for occupied positions to continue from partially-filled plate
        """
        # Validate tube type compatibility
        actual_tube_type = tube_type or self.plate_type
        is_compatible, error = validate_tube_plate_compatibility(actual_tube_type, self.plate_type)
        if not is_compatible:
            raise ValueError(error)
        
        # Find or create the specific plate
        plate = None
        for p in self.plates:
            if p.barcode == plate_barcode:
                plate = p
                break
        
        if plate is None:
            # Create plate (assumes empty - starts from A1)
            plate = DestinationPlate(
                barcode=plate_barcode,
                plate_type=self.plate_type
            )
            self.plates.append(plate)
            logger.info(f"Added target plate: {plate_barcode} ({plate.available_count} positions available)")
        
        positions = []
        for tube_barcode in tube_barcodes:
            if tube_barcode in self.tube_positions:
                positions.append(self.tube_positions[tube_barcode])
                continue
            
            next_pos = plate.get_next_position()
            if next_pos is None:
                # Plate is full, need overflow plate
                logger.warning(f"Plate {plate_barcode} is full, requesting overflow plate")
                plate = self._get_or_request_plate()
                if plate is None:
                    raise ValueError(
                        f"Plate {plate_barcode} is full and no overflow plates available. "
                        f"Cannot allocate tube {tube_barcode}."
                    )
                next_pos = plate.get_next_position()
                if next_pos is None:
                    raise ValueError(f"Failed to allocate position for tube {tube_barcode}")
            
            px, py, pya = next_pos
            plate.allocate_position(px, py)
            
            tube_pos = TubePosition(
                tube_barcode=tube_barcode,
                plate_barcode=plate.barcode,
                px=px,
                py=py,
                pya=pya,
                plate_type=self.plate_type
            )
            self.tube_positions[tube_barcode] = tube_pos
            positions.append(tube_pos)
        
        return positions
    
    def get_positions(self) -> List[TubePosition]:
        """Get all allocated tube positions."""
        return list(self.tube_positions.values())
    
    def get_plates_summary(self) -> Dict[str, int]:
        """Get summary of tubes allocated per plate."""
        summary = {}
        for pos in self.tube_positions.values():
            if pos.plate_barcode not in summary:
                summary[pos.plate_barcode] = 0
            summary[pos.plate_barcode] += 1
        return summary
    
    def validate_all(self) -> Tuple[bool, List[str]]:
        """
        Validate all allocated positions.
        
        Returns:
            Tuple of (all_valid, list_of_error_messages).
        """
        errors = []
        for tube_barcode, pos in self.tube_positions.items():
            is_valid, error = pos.validate()
            if not is_valid:
                errors.append(error)
        return len(errors) == 0, errors
    
    def clear(self):
        """
        Clear all allocated positions and plates.
        
        Call this after a job completes to reset the allocator state.
        """
        for plate in self.plates:
            plate.clear()
        self.plates.clear()
        self.tube_positions.clear()
        logger.debug("Allocator cleared - ready for next job")


class NoEmptyPlatesError(Exception):
    """Raised when no empty plates are available for allocation."""
    def __init__(self, plate_type: str, target_interface: str, tubes_pending: int = 0):
        self.plate_type = plate_type
        self.target_interface = target_interface
        self.tubes_pending = tubes_pending
        super().__init__(
            f"No empty {plate_type} plates available at {target_interface}. "
            f"{tubes_pending} tubes could not be allocated."
        )


def create_allocator_for_pick_job(
    plate_type: str = "0.5ml",
    target_interface: str = "Interface11",
    plate_barcode: Optional[str] = None,
    get_empty_plate_callback: Optional[Callable[[str, str], Optional[str]]] = None
) -> PositionAllocator:
    """
    Factory function to create a position allocator for a pick job.
    
    Creates a fresh allocator instance. Each pick job should use its own
    allocator - positions are not carried over between jobs.
    
    Args:
        plate_type: Type of plates to use (e.g., "0.5ml", "1.9ml")
        target_interface: Target interface for finding empty plates
        plate_barcode: Optional specific plate barcode to use
        get_empty_plate_callback: Optional callback to get empty plate from inventory
        
    Returns:
        Configured PositionAllocator instance.
    
    TODO: Add get_plate_info_callback to support continuing from partially-filled plates
    """
    allocator = PositionAllocator(
        plate_type=plate_type,
        target_interface=target_interface,
        get_empty_plate_callback=get_empty_plate_callback
    )
    
    if plate_barcode:
        # Add the specified plate
        allocator.add_plate(plate_barcode)
    
    return allocator
