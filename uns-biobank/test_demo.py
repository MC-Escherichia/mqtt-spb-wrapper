#!/usr/bin/env python3
"""
Demo script to show input JSON -> event parsing -> command generation flow
"""
import json
import sys
sys.path.insert(0, '/home/harry/code/uns-biobank/uns-biobank')

from unsbiobank.domain import events, commands, udt, util
from icecream import ic

print("="*80)
print("TEST 1: IMPORT REQUEST - JSON -> Event -> Command")
print("="*80)

# Read fixture
with open('/home/harry/code/uns-biobank/uns-biobank/tests/fixtures/import_json.json') as f:
    import_json = json.load(f)

print("\n📥 INPUT JSON:")
print(json.dumps(import_json, indent=2))

# Parse into event
evt = events.ImportRequest('', '', [])
evt.from_json(json.dumps(import_json))

print("\n📋 PARSED EVENT:")
print(f"  transferstation: {evt.transferstation}")
print(f"  purpose: {evt.purpose}")
print(f"  userid: {evt.userid}")
print(f"  plates count: {len(evt.plates)}")
print(f"  plate[0] barcode: {evt.plates[0].barcode}")
print(f"  plate[0] size: {evt.plates[0].size}")
print(f"  plate[0] tubes count: {len(evt.plates[0].tubes)}")
for i, tube in enumerate(evt.plates[0].tubes):
    print(f"    tube {i}: barcode={tube.barcode}, position={tube.position}")

# Convert to command
print("\n🔄 CONVERTING TO COMMAND:")
plate = evt.plates[0]
cmd = commands.ImportCommand(
    cmdid=f"{util.nearest_second()}_Import_{evt.userid}",
    userid=evt.userid,
    partition=evt.purpose_to_partition(plate),
    transferstation=evt.transferstation,
    plate=plate,
    biobankid=evt.platetype_to_cmd(plate)
)

print(f"  cmdid: {cmd.cmdid}")
print(f"  userid: {cmd.userid}")
print(f"  partition: {cmd.partition}")
print(f"  transferstation: {cmd.transferstation}")
print(f"  plate barcode: {cmd.plate.barcode}")
print(f"  biobankid: {cmd.biobankid}")

print("\n📤 COMMAND TO XML:")
xml_output = cmd.toxml()
print(xml_output[:500] + "...")

print("\n" + "="*80)
print("TEST 2: PICK REQUEST - JSON -> Event -> Command")
print("="*80)

with open('/home/harry/code/uns-biobank/uns-biobank/tests/fixtures/pick_json.json') as f:
    pick_json = json.load(f)

print("\n📥 INPUT JSON:")
print(json.dumps(pick_json, indent=2))

# Parse into event
evt2 = events.PickRequest()
evt2.from_json(json.dumps(pick_json))

print("\n📋 PARSED EVENT:")
print(f"  userid: {evt2.userid}")
print(f"  plttype: {evt2.plttype}")
print(f"  purpose: {evt2.purpose}")
print(f"  parameters: {evt2.parameters}")
print(f"  tubes count: {len(evt2.tubes) if evt2.tubes else 0}")
if evt2.tubes:
    for i, tube in enumerate(evt2.tubes[:2]):
        print(f"    tube {i}: {tube}")

# Convert to command
print("\n🔄 CONVERTING TO COMMAND:")
cmd2 = commands.PickCommand(
    userid=evt2.userid,
    cmdid=f"{util.nearest_second()}_Pick_{evt2.userid}",
    partition=evt2.purpose,  # Now using purpose as partition!
    parameters=evt2.parameters,
    tubes=evt2.tubes,
    biobankid=evt2.platetype_to_cmd() if hasattr(evt2, 'platetype_to_cmd') else 1
)

print(f"  cmdid: {cmd2.cmdid}")
print(f"  userid: {cmd2.userid}")
print(f"  partition: {cmd2.partition}")  # Should show "Storage11" or similar
print(f"  parameters: {cmd2.parameters}")
print(f"  tubes count: {len(cmd2.tubes) if cmd2.tubes else 0}")
print(f"  biobankid: {cmd2.biobankid}")

print("\n📤 COMMAND TO XML:")
xml_output2 = cmd2.toxml()
print(xml_output2[:500] + "...")

print("\n" + "="*80)
print("✅ All tests completed!")
print("="*80)
