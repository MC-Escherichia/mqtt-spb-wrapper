#!/usr/bin/env python
"""
Test script to discover and test Liconic REST API inventory endpoints.

Run from uns-biobank/uns-biobank directory:
    python test_liconic_inventory.py

This will:
1. Check if the Liconic server is reachable
2. Try known endpoints
3. Explore potential inventory endpoints
4. Test the LiconicInventoryAdapter
"""

import requests
import sys
from loguru import logger
from icecream import ic

# Add parent path for imports
sys.path.insert(0, '.')

from unsbiobank.service_layer import config
from unsbiobank.adapters.inventory import LiconicInventoryAdapter


def test_liconic_connection():
    """Test basic connectivity to Liconic server."""
    print("\n" + "="*60)
    print("STEP 1: Testing Liconic Server Connectivity")
    print("="*60)
    
    conf = config.configfile["dev"]["liconicapi1"]
    hostname = conf["hostname"]
    port = conf["port"]
    base_url = f"http://{hostname}:{port}"
    
    print(f"Testing connection to: {base_url}")
    
    try:
        # Try the known working endpoint
        response = requests.get(f"{base_url}/Scheduler/webresources/scheduler/jobs", timeout=5)
        print(f"✓ Connection successful! Status: {response.status_code}")
        print(f"  Response preview: {response.text[:200]}...")
        return True, base_url
    except requests.exceptions.ConnectionError as e:
        print(f"✗ Connection FAILED: {e}")
        print("\n  Is the Liconic server running? Check hostname/port in config.")
        return False, base_url
    except requests.exceptions.Timeout:
        print(f"✗ Connection TIMEOUT after 5 seconds")
        return False, base_url


def explore_inventory_endpoints(base_url):
    """Try various potential inventory endpoints to discover the correct ones."""
    print("\n" + "="*60)
    print("STEP 2: Exploring Potential Inventory Endpoints")
    print("="*60)
    
    # List of potential inventory endpoints to try (based on REST API patterns)
    potential_endpoints = [
        # Common REST patterns for inventory
        "/Scheduler/webresources/xml/inventory",
        "/Scheduler/webresources/inventory",
        "/Scheduler/webresources/scheduler/inventory",
        "/Scheduler/webresources/scheduler/tubes",
        "/Scheduler/webresources/scheduler/plates",
        "/Scheduler/webresources/scheduler/vials",
        
        # From the REST Interface PDF you provided
        "/Scheduler/webresources/xml/tube",
        "/Scheduler/webresources/xml/plate",
        "/Scheduler/webresources/xml/rack",
        
        # Report endpoints (might have inventory)
        "/RegeneronReport/webresources/Report",
        "/Scheduler/webresources/Report",
        
        # WADL (Web Application Description Language) - lists all endpoints!
        "/Scheduler/webresources/application.wadl",
        "/Scheduler/application.wadl",
    ]
    
    working_endpoints = []
    
    for endpoint in potential_endpoints:
        url = f"{base_url}{endpoint}"
        try:
            response = requests.get(url, timeout=3)
            status = response.status_code
            
            if status == 200:
                print(f"✓ {status} {endpoint}")
                print(f"    Content-Type: {response.headers.get('Content-Type', 'unknown')}")
                print(f"    Preview: {response.text[:100]}...")
                working_endpoints.append((endpoint, response))
            elif status == 404:
                print(f"  {status} {endpoint} (not found)")
            else:
                print(f"? {status} {endpoint}")
                
        except Exception as e:
            print(f"✗ ERROR {endpoint}: {type(e).__name__}")
    
    return working_endpoints


def test_inventory_adapter():
    """Test the LiconicInventoryAdapter with sample data."""
    print("\n" + "="*60)
    print("STEP 3: Testing LiconicInventoryAdapter")
    print("="*60)
    
    adapter = LiconicInventoryAdapter()
    print(f"Adapter initialized with base_url: {adapter.base_url}")
    
    # Test with a sample barcode (replace with a real one if known)
    test_barcode = "MX1000"
    print(f"\nTesting get_vial_info('{test_barcode}')...")
    result = adapter.get_vial_info(test_barcode)
    print(f"Result: {result}")
    
    # Test empty plate lookup
    print(f"\nTesting get_empty_plate('0.5', 'Interface11')...")
    result = adapter.get_empty_plate("0.5", "Interface11")
    print(f"Result: {result}")
    
    return adapter


def main():
    print("\n" + "#"*60)
    print("# LICONIC INVENTORY ENDPOINT DISCOVERY & TEST")
    print("#"*60)
    
    # Step 1: Test connection
    connected, base_url = test_liconic_connection()
    
    if not connected:
        print("\n⚠️  Cannot proceed without connection to Liconic server.")
        print("Please ensure the Liconic server is running and accessible.")
        return
    
    # Step 2: Explore endpoints
    working_endpoints = explore_inventory_endpoints(base_url)
    
    # Step 3: Test the adapter (will likely fail until we find correct endpoints)
    try:
        test_inventory_adapter()
    except Exception as e:
        print(f"Adapter test failed: {e}")
    
    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    
    if working_endpoints:
        print("\nWorking endpoints found:")
        for endpoint, response in working_endpoints:
            print(f"  ✓ {endpoint}")
        print("\n⚠️  Check these endpoints to find inventory data!")
        print("   Look especially for WADL files which list all available endpoints.")
    else:
        print("\n⚠️  No inventory endpoints found.")
        print("   The inventory endpoints may need to be confirmed from documentation.")
    
    print("\n" + "-"*60)
    print("NEXT STEPS:")
    print("1. If WADL file was found, it lists ALL available endpoints")
    print("2. Check Liconic documentation for inventory query endpoints")
    print("3. Ask the Liconic team for the correct API paths")
    print("-"*60)


if __name__ == "__main__":
    main()
