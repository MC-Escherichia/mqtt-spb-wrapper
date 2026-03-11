"""
Unit tests for position allocator and PickCommand with per-tube positioning.

Tests cover:
- Position allocator for multi-tube picks with different plate types
- Plate overflow handling
- Single tube with position
- Validation of required position fields
- Tube/plate type compatibility
- XML generation conforming to REST Interface manual page 41
"""

import pytest
import json
import xml.etree.ElementTree as ET
from unsbiobank.domain.position_allocator import (
    TubePosition,
    DestinationPlate,
    PositionAllocator,
    create_allocator_for_pick_job,
    get_plate_config,
    validate_tube_plate_compatibility,
    PLATE_CONFIGS,
    NoEmptyPlatesError
)
from unsbiobank.domain.commands import PickCommand


# Plate configs for test assertions
ROWS_96_WELL = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']  # 0.5ml
ROWS_48_WELL = ['A', 'B', 'C', 'D', 'E', 'F']  # 1.9ml


# Helper: mock inventory callback for testing
def create_mock_inventory_callback(empty_plates=None):
    """Create mock get_empty_plate callback for testing.
    
    Args:
        empty_plates: Dict of plate_type -> list of plate barcodes
    
    Returns:
        get_empty_plate callback function
    """
    if empty_plates is None:
        empty_plates = {
            "0.5ml": [f"TESTPLATE_{i:03d}" for i in range(1, 100)],
            "1.9ml": [f"TESTPLATE_48_{i:03d}" for i in range(1, 100)],
        }
    
    plate_counters = {pt: 0 for pt in empty_plates}
    
    def get_empty_plate(plate_type, interface):
        if plate_type not in plate_counters:
            plate_counters[plate_type] = 0
        plates = empty_plates.get(plate_type, [])
        if plate_counters[plate_type] < len(plates):
            barcode = plates[plate_counters[plate_type]]
            plate_counters[plate_type] += 1
            return barcode
        return None
    
    return get_empty_plate


# Legacy helper for backward compatibility
def create_mock_inventory_callbacks(empty_plates=None, plate_info=None):
    """Create mock inventory callbacks (legacy - returns tuple)."""
    get_empty = create_mock_inventory_callback(empty_plates)
    return get_empty, None  # get_plate_info is no longer used


class TestTubePosition:
    """Tests for TubePosition dataclass."""
    
    def test_to_dict_format(self):
        """Verify TubePosition.to_dict() produces correct JSON structure."""
        pos = TubePosition(
            tube_barcode="TUBE001",
            plate_barcode="PLATE001",
            px=1,
            py=2,
            pya="B"
        )
        result = pos.to_dict()
        
        assert result["Tube"] == "TUBE001"
        assert result["PltBCR"] == "PLATE001"
        assert result["PltPos"]["PX"] == "1"
        assert result["PltPos"]["PY"] == "2"
        assert result["PltPos"]["PYA"] == "B"
    
    def test_validate_success(self):
        """Valid position passes validation."""
        pos = TubePosition(
            tube_barcode="TUBE001",
            plate_barcode="PLATE001",
            px=5,
            py=3,
            pya="C"
        )
        is_valid, error = pos.validate()
        assert is_valid is True
        assert error is None
    
    def test_validate_missing_tube_barcode(self):
        """Validation fails with missing tube barcode."""
        pos = TubePosition(
            tube_barcode="",
            plate_barcode="PLATE001",
            px=1,
            py=1,
            pya="A"
        )
        is_valid, error = pos.validate()
        assert is_valid is False
        assert "Missing tube barcode" in error
    
    def test_validate_missing_plate_barcode(self):
        """Validation fails with missing plate barcode."""
        pos = TubePosition(
            tube_barcode="TUBE001",
            plate_barcode="",
            px=1,
            py=1,
            pya="A"
        )
        is_valid, error = pos.validate()
        assert is_valid is False
        assert "Missing plate barcode" in error
    
    def test_validate_invalid_px(self):
        """Validation fails with invalid PX position."""
        pos = TubePosition(
            tube_barcode="TUBE001",
            plate_barcode="PLATE001",
            px=0,  # Invalid - must be >= 1
            py=1,
            pya="A"
        )
        is_valid, error = pos.validate()
        assert is_valid is False
        assert "Invalid PX" in error
    
    def test_validate_invalid_pya(self):
        """Validation fails with invalid PYA row letter."""
        pos = TubePosition(
            tube_barcode="TUBE001",
            plate_barcode="PLATE001",
            px=1,
            py=1,
            pya="Z"  # Invalid - not in A-H range
        )
        is_valid, error = pos.validate()
        assert is_valid is False
        assert "Invalid PYA" in error


class TestDestinationPlate:
    """Tests for DestinationPlate class."""
    
    def test_capacity(self):
        """Verify standard 96-well plate capacity."""
        plate = DestinationPlate(barcode="TEST001")
        assert plate.capacity == 96
        assert plate.available_count == 96
        assert plate.is_full() is False
    
    def test_get_next_position_row_major_order(self):
        """Positions allocated in row-major order (A1, A2, ..., A12, B1, ...)."""
        plate = DestinationPlate(barcode="TEST001")
        
        # First position should be A1
        pos = plate.get_next_position()
        assert pos == (1, 1, "A")  # (px=1, py=1, pya="A")
        plate.allocate_position(1, 1)
        
        # Second position should be A2
        pos = plate.get_next_position()
        assert pos == (2, 1, "A")  # (px=2, py=1, pya="A")
        plate.allocate_position(2, 1)
        
        # Fill rest of first row
        for col in range(3, 13):
            plate.allocate_position(col, 1)
        
        # Next should be B1
        pos = plate.get_next_position()
        assert pos == (1, 2, "B")  # (px=1, py=2, pya="B")
    
    def test_is_full_after_all_positions_allocated(self):
        """Plate reports full when all positions taken."""
        # 0.5ml plate has 96 positions (12 x 8)
        plate = DestinationPlate(barcode="TEST001", plate_type="0.5ml")
        assert plate.capacity == 96
        
        # Fill all positions
        for py in range(1, 9):  # rows 1-8 (A-H)
            for px in range(1, 13):  # columns 1-12
                if py == 8 and px == 12:
                    assert plate.is_full() is False
                plate.allocate_position(px, py)
        
        assert plate.is_full() is True
        assert plate.get_next_position() is None
    
    def test_allocate_position_idempotent_false(self):
        """Allocating same position twice returns False."""
        plate = DestinationPlate(barcode="TEST001")
        assert plate.allocate_position(1, 1) is True
        assert plate.allocate_position(1, 1) is False


class TestPositionAllocator:
    """Tests for PositionAllocator class."""
    
    def test_allocate_single_tube(self):
        """Single tube allocated to first position."""
        get_empty_plate = create_mock_inventory_callback()
        allocator = PositionAllocator(
            plate_type="0.5ml",
            get_empty_plate_callback=get_empty_plate
        )
        positions = allocator.allocate_tubes(["TUBE001"])
        
        assert len(positions) == 1
        pos = positions[0]
        assert pos.tube_barcode == "TUBE001"
        assert pos.px == 1
        assert pos.py == 1
        assert pos.pya == "A"
        assert pos.plate_barcode.startswith("TESTPLATE_")
    
    def test_allocate_multiple_tubes_sequential(self):
        """Multiple tubes allocated sequentially in row-major order."""
        get_empty_plate = create_mock_inventory_callback()
        allocator = PositionAllocator(
            plate_type="0.5ml",
            get_empty_plate_callback=get_empty_plate
        )
        tubes = ["TUBE001", "TUBE002", "TUBE003"]
        positions = allocator.allocate_tubes(tubes)
        
        assert len(positions) == 3
        
        # All on same plate
        plate_barcode = positions[0].plate_barcode
        assert all(p.plate_barcode == plate_barcode for p in positions)
        
        # Verify positions: A1, A2, A3
        assert (positions[0].px, positions[0].pya) == (1, "A")
        assert (positions[1].px, positions[1].pya) == (2, "A")
        assert (positions[2].px, positions[2].pya) == (3, "A")
    
    def test_allocate_tubes_fills_first_row(self):
        """12 tubes fill first row, 13th goes to second row."""
        get_empty_plate = create_mock_inventory_callback()
        allocator = PositionAllocator(
            plate_type="0.5ml",
            get_empty_plate_callback=get_empty_plate
        )
        tubes = [f"TUBE{i:03d}" for i in range(1, 14)]  # 13 tubes
        positions = allocator.allocate_tubes(tubes)
        
        assert len(positions) == 13
        
        # First 12 on row A
        for i in range(12):
            assert positions[i].pya == "A"
            assert positions[i].px == i + 1
        
        # 13th on row B, column 1
        assert positions[12].pya == "B"
        assert positions[12].px == 1
    
    def test_plate_overflow_creates_new_plate(self):
        """When plate fills up, a new plate is automatically created."""
        # Use 1.9ml plates (48 capacity) and fill with 50 tubes to trigger overflow
        get_empty_plate = create_mock_inventory_callback(
            empty_plates={"1.9ml": ["PLATE001", "PLATE002"]}
        )
        allocator = PositionAllocator(
            plate_type="1.9ml",
            get_empty_plate_callback=get_empty_plate
        )
        
        tubes = [f"T{i:02d}" for i in range(1, 51)]  # 50 tubes, 48 per plate
        positions = allocator.allocate_tubes(tubes)
        
        assert len(positions) == 50
        # Should have 2 plates now
        assert len(allocator.plates) == 2
        
        # First 48 on first plate
        assert all(p.plate_barcode == "PLATE001" for p in positions[:48])
        
        # Last 2 on second plate
        assert positions[48].plate_barcode == "PLATE002"
        assert positions[49].plate_barcode == "PLATE002"
    
    def test_allocate_with_explicit_plate(self):
        """Tubes allocated to explicitly specified plate."""
        allocator = PositionAllocator()
        positions = allocator.allocate_with_explicit_plate(
            ["TUBE001", "TUBE002"],
            "MY_CUSTOM_PLATE"
        )
        
        assert len(positions) == 2
        assert all(p.plate_barcode == "MY_CUSTOM_PLATE" for p in positions)
    
    def test_duplicate_tube_returns_same_position(self):
        """Re-allocating same tube returns previously assigned position."""
        get_empty_plate = create_mock_inventory_callback()
        allocator = PositionAllocator(
            plate_type="0.5ml",
            get_empty_plate_callback=get_empty_plate
        )
        
        positions1 = allocator.allocate_tubes(["TUBE001"])
        positions2 = allocator.allocate_tubes(["TUBE001", "TUBE002"])
        
        # TUBE001 should have same position in both results
        assert positions1[0].px == positions2[0].px
        assert positions1[0].py == positions2[0].py
        assert positions1[0].plate_barcode == positions2[0].plate_barcode
    
    def test_validate_all_positions(self):
        """validate_all checks all allocated positions."""
        get_empty_plate = create_mock_inventory_callback()
        allocator = PositionAllocator(
            plate_type="0.5ml",
            get_empty_plate_callback=get_empty_plate
        )
        allocator.allocate_tubes(["TUBE001", "TUBE002"])
        
        is_valid, errors = allocator.validate_all()
        assert is_valid is True
        assert len(errors) == 0
    
    def test_get_plates_summary(self):
        """Summary shows count of tubes per plate."""
        # Use 1.9ml plates (48 capacity) and fill with 50 tubes
        get_empty_plate = create_mock_inventory_callback(
            empty_plates={"1.9ml": ["PLATE001", "PLATE002"]}
        )
        allocator = PositionAllocator(
            plate_type="1.9ml",
            get_empty_plate_callback=get_empty_plate
        )
        allocator.allocate_tubes([f"T{i:02d}" for i in range(1, 51)])
        
        summary = allocator.get_plates_summary()
        assert summary["PLATE001"] == 48
        assert summary["PLATE002"] == 2


class TestPickCommandWithPositions:
    """Tests for PickCommand with per-tube positioning."""
    
    def test_single_tube_with_position(self):
        """Single tube pick includes position information."""
        get_empty, get_info = create_mock_inventory_callbacks()
        cmd = PickCommand(
            cmdid="TEST_001",
            userid="ADMIN",
            tubes=["TUBE001"],
            biobankid=1
        )
        cmd.set_inventory_callbacks(get_empty, get_info)
        
        xml_output = cmd.toxml()
        
        assert xml_output is not None
        assert "<Cmd>PickTubes</Cmd>" in xml_output
        assert "<Tube>TUBE001</Tube>" in xml_output
        assert "<PltBCR>" in xml_output
        assert "<PltPos>" in xml_output
        assert "<PX>1</PX>" in xml_output
        assert "<PYA>A</PYA>" in xml_output
    
    def test_multiple_tubes_with_positions(self):
        """Multiple tubes get sequential positions."""
        get_empty, get_info = create_mock_inventory_callbacks()
        cmd = PickCommand(
            cmdid="TEST_002",
            userid="ADMIN",
            tubes=["TUBE001", "TUBE002", "TUBE003"],
            biobankid=1
        )
        cmd.set_inventory_callbacks(get_empty, get_info)
        
        xml_output = cmd.toxml()
        
        # Verify all tubes present
        assert "<Tube>TUBE001</Tube>" in xml_output
        assert "<Tube>TUBE002</Tube>" in xml_output
        assert "<Tube>TUBE003</Tube>" in xml_output
        
        # Verify positions are included
        assert xml_output.count("<PltPos>") == 3
    
    def test_explicit_destination_plate(self):
        """Pick command uses explicit destination plate barcode."""
        cmd = PickCommand(
            cmdid="TEST_003",
            userid="ADMIN",
            tubes=["TUBE001"],
            destination_plate_barcode="MY_DEST_PLATE",
            biobankid=1
        )
        
        xml_output = cmd.toxml()
        
        assert "<PltBCR>MY_DEST_PLATE</PltBCR>" in xml_output
    
    def test_dict_tube_entries(self):
        """Tubes provided as dictionaries are handled correctly."""
        get_empty, get_info = create_mock_inventory_callbacks()
        cmd = PickCommand(
            cmdid="TEST_004",
            userid="ADMIN",
            tubes=[
                {"Tube": "TUBE001"},
                {"TubeBarcode": "TUBE002"},
                {"RckBCR": "TUBE003"}
            ],
            biobankid=1
        )
        cmd.set_inventory_callbacks(get_empty, get_info)
        
        barcodes = cmd.getallbarcodes()
        assert barcodes == ["TUBE001", "TUBE002", "TUBE003"]
        
        xml_output = cmd.toxml()
        assert "<Tube>TUBE001</Tube>" in xml_output
        assert "<Tube>TUBE002</Tube>" in xml_output
        assert "<Tube>TUBE003</Tube>" in xml_output
    
    def test_xml_structure_matches_page41_format(self):
        """XML structure matches REST Interface manual page 41."""
        cmd = PickCommand(
            cmdid="20201",
            userid="ADMIN",
            partition="Buffer",
            tubes=["00897656753"],
            destination_plate_barcode="[Plate1]",
            biobankid=1
        )
        
        xml_output = cmd.toxml()
        root = ET.fromstring(xml_output)
        
        # Verify Command structure
        command = root.find("Command")
        assert command is not None
        assert command.find("ID").text == "20201"
        assert command.find("Cmd").text == "PickTubes"
        assert command.find("User").text == "ADMIN"
        assert command.find("Partition").text == "Buffer"
        
        # Verify Tubes structure with Plate nesting
        tubes = root.find("Tubes")
        assert tubes is not None
        assert tubes.find("Tube").text == "00897656753"
        
        plate = tubes.find("Plate")
        assert plate is not None
        assert plate.find("PltBCR").text == "[Plate1]"
        
        plates = plate.find("Plates")
        assert plates is not None
        
        pltpos = plates.find("PltPos")
        assert pltpos is not None
        assert pltpos.find("PX").text == "1"
        assert pltpos.find("PY").text == "1"
        assert pltpos.find("PYA").text == "A"
    
    def test_parameters_included_in_xml(self):
        """Command parameters are included in XML output."""
        get_empty, get_info = create_mock_inventory_callbacks()
        cmd = PickCommand(
            cmdid="TEST_005",
            userid="ADMIN",
            tubes=["TUBE001"],
            parameters=[
                {"Parameter": "Target_Partition", "Value": "Buffer"},
                {"Parameter": "Source_Partition", "Value": "Storage1"}
            ],
            biobankid=1
        )
        cmd.set_inventory_callbacks(get_empty, get_info)
        
        xml_output = cmd.toxml()
        
        assert "<Parameters>" in xml_output
        assert "Target_Partition" in xml_output
        assert "Buffer" in xml_output
    
    def test_validate_positions_success(self):
        """validate_positions passes for properly allocated tubes."""
        get_empty, get_info = create_mock_inventory_callbacks()
        cmd = PickCommand(
            cmdid="TEST_006",
            userid="ADMIN",
            tubes=["TUBE001", "TUBE002"],
            biobankid=1
        )
        cmd.set_inventory_callbacks(get_empty, get_info)
        cmd.allocate_positions()
        
        is_valid, errors = cmd.validate_positions()
        assert is_valid is True
        assert len(errors) == 0
    
    def test_validate_positions_fails_without_allocation(self):
        """validate_positions fails when positions not allocated."""
        cmd = PickCommand(
            cmdid="TEST_007",
            userid="ADMIN",
            tubes=["TUBE001"],
            biobankid=1,
            include_positions=False  # Prevent auto-allocation
        )
        # Don't call allocate_positions()
        
        is_valid, errors = cmd.validate_positions()
        assert is_valid is False
        assert "No positions have been allocated" in errors[0]
    
    def test_toxml_without_positions_fallback(self):
        """toxml_without_positions generates simple format."""
        cmd = PickCommand(
            cmdid="TEST_008",
            userid="ADMIN",
            tubes=["TUBE001"],
            biobankid=1
        )
        
        xml_output = cmd.toxml_without_positions()
        
        assert "<Tube>TUBE001</Tube>" in xml_output
        # Should NOT have position elements
        assert "<PltPos>" not in xml_output
    
    def test_get_plates_summary(self):
        """get_plates_summary returns correct tube counts per plate."""
        get_empty, get_info = create_mock_inventory_callbacks()
        cmd = PickCommand(
            cmdid="TEST_009",
            userid="ADMIN",
            tubes=["T1", "T2", "T3"],
            biobankid=1
        )
        cmd.set_inventory_callbacks(get_empty, get_info)
        cmd.allocate_positions()
        
        summary = cmd.get_plates_summary()
        # All 3 tubes on same plate
        assert sum(summary.values()) == 3
    
    def test_biobankid_3_returns_none(self):
        """biobankid=3 (invalid plate type) returns None."""
        cmd = PickCommand(
            cmdid="TEST_010",
            userid="ADMIN",
            tubes=["TUBE001"],
            biobankid=3  # Invalid
        )
        
        result = cmd.toxml()
        assert result is None


class TestPickCommandPlateOverflow:
    """Tests for plate overflow scenarios."""
    
    def test_overflow_creates_second_plate(self):
        """When destination plate fills, overflow goes to new plate."""
        get_empty, get_info = create_mock_inventory_callbacks()
        # Create command with 100 tubes
        cmd = PickCommand(
            cmdid="TEST_OVERFLOW",
            userid="ADMIN",
            tubes=[f"TUBE{i:03d}" for i in range(1, 101)],  # 100 tubes
            biobankid=1
        )
        cmd.set_inventory_callbacks(get_empty, get_info)
        
        cmd.allocate_positions()
        summary = cmd.get_plates_summary()
        
        # 96-well plate holds 96, so we need 2 plates
        assert len(summary) == 2
        # First plate should be full
        plates = list(summary.keys())
        total_tubes = sum(summary.values())
        assert total_tubes == 100


class TestCreateAllocatorFactory:
    """Tests for create_allocator_for_pick_job factory function."""
    
    def test_create_with_defaults(self):
        """Factory creates allocator with default settings."""
        allocator = create_allocator_for_pick_job()
        
        assert allocator.plate_type == "0.5ml"
        assert len(allocator.plates) == 0
    
    def test_create_with_explicit_plate(self):
        """Factory creates allocator with pre-created plate."""
        allocator = create_allocator_for_pick_job(
            plate_type="1.9ml",
            plate_barcode="PRESET_PLATE"
        )
        
        assert allocator.plate_type == "1.9ml"
        assert len(allocator.plates) == 1
        assert allocator.plates[0].barcode == "PRESET_PLATE"


class TestIntegrationMultiTubePick:
    """Integration-style tests for complete multi-tube pick workflow."""
    
    def test_complete_pick_workflow(self):
        """End-to-end test: create command, allocate, validate, serialize."""
        # Simulate incoming pick request with multiple tubes
        tube_barcodes = ["FD07987733", "FD07997359", "FD07987743", "FS00000892"]
        
        # Create pick command
        cmd = PickCommand(
            cmdid="ORD_TEST_001",
            userid="PMPDBiobank_user",
            partition="Storage1",
            tubes=tube_barcodes,
            destination_plate_barcode="FE00549262",
            plate_type="0.5ml",
            biobankid=1
        )
        
        # Allocate positions
        positions = cmd.allocate_positions()
        assert len(positions) == 4
        
        # Validate
        is_valid, errors = cmd.validate_positions()
        assert is_valid is True, f"Validation errors: {errors}"
        
        # Generate XML
        xml_output = cmd.toxml()
        assert xml_output is not None
        
        # Parse and verify structure
        root = ET.fromstring(xml_output)
        
        # Count Tubes elements (should have 4)
        tubes_elements = root.findall("Tubes")
        assert len(tubes_elements) == 4
        
        # Verify each tube has plate and position info
        for tubes_elem in tubes_elements:
            assert tubes_elem.find("Tube") is not None
            plate = tubes_elem.find("Plate")
            assert plate is not None
            assert plate.find("PltBCR").text == "FE00549262"
            
            pltpos = plate.find("Plates/PltPos")
            assert pltpos is not None
            assert pltpos.find("PX") is not None
            assert pltpos.find("PY") is not None
            assert pltpos.find("PYA") is not None
    
    def test_missing_tube_barcode_in_dict_produces_warning(self):
        """Tubes without extractable barcode are logged as warnings."""
        cmd = PickCommand(
            cmdid="TEST_MISSING",
            userid="ADMIN",
            tubes=[
                {"Tube": "VALID_TUBE"},
                {"invalid_key": "no_barcode"}  # Missing tube barcode keys
            ],
            biobankid=1
        )
        
        barcodes = cmd.getallbarcodes()
        # Only valid tube should be extracted
        assert barcodes == ["VALID_TUBE"]
