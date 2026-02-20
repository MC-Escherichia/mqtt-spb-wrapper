#!/usr/bin/env python
"""
Test script for multi-pick functionality with MQTT/Sparkplug integration.

Workflow:
1. Imports 3 tubes in a 0.5ml plate (via publish_spb_import)
2. Picks those 3 tubes and moves them to Interface11 (via publish_spb_multi_pick)
3. Allows you to verify the pick operation in the simulator/biobank

Run this script after the flask app is running:
    python test_multipick_workflow.py

Then check:
- Simulator logs to see pick command received
- MQTT broker for command messages
- Biobank interface for tube movement status
"""

import sys
import time
import requests
from loguru import logger

# Configure logging
logger.remove()
logger.add(sys.stderr, level="INFO")

def test_multi_pick_workflow():
    """Test the multi-pick workflow with import → pick sequence."""
    
    base_url = "http://localhost:5000"
    
    logger.info("=" * 60)
    logger.info("MULTI-PICK WORKFLOW TEST")
    logger.info("=" * 60)
    
    # Step 1: Import plates with tubes
    logger.info("\n[STEP 1] Importing 3 tubes in plate 009021test...")
    logger.info("  - Plate barcode: 009021test")
    logger.info("  - Plate type: 0.5ml (96-well)")
    logger.info("  - Tubes: A1:009021test1, A1:009021test2, A1:009021test3")
    logger.info("  - Destination: Storage 1")
    
    try:
        response = requests.post(f"{base_url}/import", timeout=5)
        logger.info(f"  ✓ Import command sent (status: {response.status_code})")
    except Exception as e:
        logger.error(f"  ✗ Failed to send import command: {e}")
        return False
    
    # Wait for simulator to process import
    logger.info("\n  Waiting 3 seconds for simulator to process import...")
    time.sleep(3)
    
    # Step 2: Pick the imported tubes
    logger.info("\n[STEP 2] Picking 3 tubes from plate 009021test...")
    logger.info("  - Source partition: Storage 1 (where tubes were imported)")
    logger.info("  - Target partition: Interface11 (0.5ml interface)")
    logger.info("  - Tubes to pick: 009021test1, 009021test2, 009021test3")
    
    try:
        response = requests.post(f"{base_url}/pick/multi", timeout=5)
        logger.info(f"  ✓ Multi-pick command sent (status: {response.status_code})")
    except Exception as e:
        logger.error(f"  ✗ Failed to send multi-pick command: {e}")
        return False
    
    # Step 3: Check results
    logger.info("\n[STEP 3] Checking queue status...")
    time.sleep(2)
    
    try:
        response = requests.get(f"{base_url}/status", timeout=5)
        if response.status_code == 200:
            status = response.json()
            logger.info(f"  Current queue: {status.get('queue_status', 'unknown')}")
        else:
            logger.info(f"  Status endpoint returned: {response.status_code}")
    except Exception as e:
        logger.warning(f"  Could not fetch status: {e}")
    
    # Final instructions
    logger.info("\n" + "=" * 60)
    logger.info("VERIFICATION STEPS")
    logger.info("=" * 60)
    logger.info("✓ Check the simulator logs for the PickTubes command")
    logger.info("✓ Verify plate 009021test was picked from Storage 1")
    logger.info("✓ Confirm tubes 009021test1, 009021test2, 009021test3 moved to Interface11")
    logger.info("✓ Check MQTT topic: domain/TTLSWNPR149153/+/+/+ for command messages")
    logger.info("\nExpected tube positions after pick:")
    logger.info("  - 009021test1: Interface11[1,A]")
    logger.info("  - 009021test2: Interface11[1,B]")
    logger.info("  - 009021test3: Interface11[1,C]")
    logger.info("=" * 60)
    
    return True


if __name__ == "__main__":
    success = test_multi_pick_workflow()
    sys.exit(0 if success else 1)
