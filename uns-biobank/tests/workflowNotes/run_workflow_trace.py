#!/usr/bin/env python
"""
Standalone script to run the workflow trace tests without pytest.
This bypasses poetry issues and provides comprehensive output tracing.
"""

import sys
import os

# Add the current directory to the path
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

# Import from the test file directly
import importlib.util
spec = importlib.util.spec_from_file_location("test_workflow_trace", 
                                               os.path.join(current_dir, "tests/integration/test_workflow_trace.py"))
test_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(test_module)

TestWorkflowTrace = test_module.TestWorkflowTrace

if __name__ == "__main__":
    print("=" * 80)
    print("WORKFLOW TRACE TEST RUNNER")
    print("=" * 80)
    print()
    
    test_instance = TestWorkflowTrace()
    
    tests = [
        ("Single Tube Pick", test_instance.test_workflow_single_tube_trace),
        ("Multiple Tubes (Fill Row)", test_instance.test_workflow_multiple_tubes_trace),
        ("Plate Overflow", test_instance.test_workflow_plate_overflow_trace),
        ("Data Structure Transformation", test_instance.test_data_structure_trace),
    ]
    
    results = []
    
    for test_name, test_func in tests:
        try:
            print(f"\n{'='*80}")
            print(f"Running: {test_name}")
            print(f"{'='*80}")
            test_func()
            results.append((test_name, "PASSED", None))
            print(f"\n✓ {test_name} - PASSED")
        except Exception as e:
            results.append((test_name, "FAILED", str(e)))
            print(f"\n✗ {test_name} - FAILED")
            print(f"Error: {e}")
            import traceback
            traceback.print_exc()
    
    # Summary
    print("\n" + "=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    for test_name, status, error in results:
        status_symbol = "✓" if status == "PASSED" else "✗"
        print(f"{status_symbol} {test_name}: {status}")
        if error:
            print(f"  Error: {error}")
    
    passed = sum(1 for _, status, _ in results if status == "PASSED")
    total = len(results)
    print(f"\nTotal: {passed}/{total} tests passed")
    
    sys.exit(0 if passed == total else 1)
