#!/usr/bin/env python3
"""
Demonstration: Pick Job with Per-Tube Positioning

This script demonstrates the enhanced PickCommand with automatic per-tube
position allocation per REST Interface manual page 41.

Usage:
    cd uns-biobank && python -m examples.pick_positions_demo
    
Or run directly:
    python tests/fixtures/pick_positions_demo.py
"""

import json
import xml.etree.ElementTree as ET
from xml.dom import minidom

# Add parent to path for imports
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from unsbiobank.domain.commands import PickCommand
from unsbiobank.domain.position_allocator import (
    PositionAllocator,
    TubePosition,
    DestinationPlate,
    create_allocator_for_pick_job
)


def pretty_xml(xml_string: str) -> str:
    """Format XML string for readable output."""
    try:
        parsed = minidom.parseString(xml_string)
        return parsed.toprettyxml(indent="  ")
    except Exception:
        return xml_string


def demo_single_tube_pick():
    """Demo: Single tube pick with position."""
    print("=" * 70)
    print("DEMO 1: Single Tube Pick with Position")
    print("=" * 70)
    
    cmd = PickCommand(
        cmdid="DEMO_SINGLE_001",
        userid="ADMIN",
        tubes=["FD07987733"],
        destination_plate_barcode="DEST_PLATE_001",
        biobankid=1
    )
    
    xml_output = cmd.toxml()
    print("\nGenerated XML:")
    print(pretty_xml(xml_output))
    
    print("\nPosition Summary:")
    for pos in cmd.tube_positions:
        print(f"  Tube {pos.tube_barcode} -> Plate {pos.plate_barcode} @ ({pos.px}, {pos.pya})")


def demo_multi_tube_pick():
    """Demo: Multiple tubes on a single plate."""
    print("\n" + "=" * 70)
    print("DEMO 2: Multi-Tube Pick (4 tubes, single plate)")
    print("=" * 70)
    
    tubes = ["FD07987733", "FD07997359", "FD07987743", "FS00000892"]
    
    cmd = PickCommand(
        cmdid="ORD_008748",
        userid="PMPDBiobank_user",
        partition="Storage1",
        tubes=tubes,
        destination_plate_barcode="FE00549262",
        plate_type="0.5ml",
        parameters=[
            {"Parameter": "Target_Partition", "Value": "Buffer"}
        ],
        biobankid=1
    )
    
    xml_output = cmd.toxml()
    print("\nGenerated XML:")
    print(pretty_xml(xml_output))
    
    print("\nPosition Allocation Summary:")
    summary = cmd.get_plates_summary()
    for plate, count in summary.items():
        print(f"  Plate {plate}: {count} tubes")
    
    print("\nDetailed Positions:")
    for pos in cmd.tube_positions:
        print(f"  {pos.tube_barcode} -> Plate {pos.plate_barcode} Position ({pos.px}, {pos.pya})")


def demo_plate_overflow():
    """Demo: Tubes overflow to multiple plates."""
    print("\n" + "=" * 70)
    print("DEMO 3: Plate Overflow (100 tubes across 2 plates)")
    print("=" * 70)
    
    # Generate 100 tube barcodes
    tubes = [f"TUBE{i:05d}" for i in range(1, 101)]
    
    cmd = PickCommand(
        cmdid="OVERFLOW_DEMO",
        userid="ADMIN",
        tubes=tubes,
        plate_type="0.5ml",
        biobankid=1
    )
    
    # Allocate positions
    cmd.allocate_positions()
    
    print(f"\nAllocated {len(cmd.tube_positions)} tubes")
    
    summary = cmd.get_plates_summary()
    print("\nPlate Allocation:")
    for plate, count in summary.items():
        print(f"  {plate}: {count} tubes")
    
    print("\nFirst plate positions (first 3 and last 3):")
    for pos in cmd.tube_positions[:3]:
        print(f"  {pos.tube_barcode} -> Position ({pos.px}, {pos.pya})")
    print("  ...")
    for pos in cmd.tube_positions[93:96]:
        print(f"  {pos.tube_barcode} -> Position ({pos.px}, {pos.pya})")
    
    print("\nSecond plate positions (overflow tubes):")
    for pos in cmd.tube_positions[96:]:
        print(f"  {pos.tube_barcode} -> Position ({pos.px}, {pos.pya})")


def demo_position_allocator_directly():
    """Demo: Using PositionAllocator directly."""
    print("\n" + "=" * 70)
    print("DEMO 4: Using PositionAllocator Directly")
    print("=" * 70)
    
    allocator = create_allocator_for_pick_job(
        plate_type="1.9ml",
        plate_barcode="CUSTOM_PLATE_001"
    )
    
    tubes = ["T001", "T002", "T003"]
    positions = allocator.allocate_tubes(tubes)
    
    print("\nAllocated positions:")
    for pos in positions:
        print(f"  {pos.tube_barcode}: Plate={pos.plate_barcode}, PX={pos.px}, PY={pos.py}, PYA={pos.pya}")
    
    # Validate all positions
    is_valid, errors = allocator.validate_all()
    print(f"\nValidation: {'PASSED' if is_valid else 'FAILED'}")
    if errors:
        for error in errors:
            print(f"  Error: {error}")


def demo_validation_failure():
    """Demo: Validation catches missing positions."""
    print("\n" + "=" * 70)
    print("DEMO 5: Validation Error Detection")
    print("=" * 70)
    
    # Create a position with missing plate barcode
    bad_position = TubePosition(
        tube_barcode="TUBE_NO_PLATE",
        plate_barcode="",  # Missing!
        px=1,
        py=1,
        pya="A"
    )
    
    is_valid, error = bad_position.validate()
    print(f"\nPosition with missing plate barcode:")
    print(f"  Valid: {is_valid}")
    print(f"  Error: {error}")
    
    # Create a position with invalid row
    bad_position2 = TubePosition(
        tube_barcode="TUBE_BAD_ROW",
        plate_barcode="PLATE001",
        px=1,
        py=10,  # Valid number
        pya="Z"  # Invalid letter!
    )
    
    is_valid, error = bad_position2.validate()
    print(f"\nPosition with invalid row letter (Z):")
    print(f"  Valid: {is_valid}")
    print(f"  Error: {error}")


def demo_json_structure():
    """Demo: JSON structure for per-tube positioning."""
    print("\n" + "=" * 70)
    print("DEMO 6: JSON Structure per Tube")
    print("=" * 70)
    
    pos = TubePosition(
        tube_barcode="00897656753",
        plate_barcode="[Plate1]",
        px=1,
        py=2,
        pya="B"
    )
    
    json_dict = pos.to_dict()
    print("\nJSON structure for tube with position:")
    print(json.dumps(json_dict, indent=2))


def main():
    """Run all demos."""
    print("\n" + "#" * 70)
    print("# Pick Job Per-Tube Positioning Demonstration")
    print("# Per REST Interface Manual Page 41")
    print("#" * 70)
    
    demo_single_tube_pick()
    demo_multi_tube_pick()
    demo_plate_overflow()
    demo_position_allocator_directly()
    demo_validation_failure()
    demo_json_structure()
    
    print("\n" + "=" * 70)
    print("All demos completed successfully!")
    print("=" * 70)


if __name__ == "__main__":
    main()
