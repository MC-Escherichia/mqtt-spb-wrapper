#!/usr/bin/env python3
"""
Comprehensive Multi-Pick Request Test
Shows input JSON -> event parsing -> command generation for each tube group
"""
import json
import sys
sys.path.insert(0, '/home/harry/code/uns-biobank/uns-biobank')

from unsbiobank.domain import events, commands, util
from unsbiobank.service_layer import handlers
from icecream import ic

print("="*100)
print("MULTI-PICK REQUEST TEST: Groups tubes by plate type and creates separate commands")
print("="*100)

# Test 1: Basic multi-pick with two plate types
print("\n" + "="*100)
print("TEST 1: Multi-Pick with 1.9ml and 0.5ml tubes")
print("="*100)

multi_pick_1 = {
    "1.9": ["MX1000", "MX1001", "MX1002"],
    "0.5": ["MX2000", "MX2001"],
    "target": "Interface1",
    "User": "testuser"
}

print("\n📥 INPUT JSON:")
print(json.dumps(multi_pick_1, indent=2))

# Parse into event
evt1 = events.MultiPickRequest()
evt1.from_json(json.dumps(multi_pick_1))

print("\n📋 PARSED EVENT:")
print(f"  userid: {evt1.userid}")
print(f"  target: {evt1.target}")
print(f"  tube_groups:")
for plate_type, tubes in evt1.tube_groups.items():
    print(f"    {plate_type}ml: {len(tubes)} tubes -> {tubes}")

print("\n🔄 CONVERTING TO COMMANDS (one per plate type):")
commands_list = []
for idx, (plate_type, tubes) in enumerate(evt1.tube_groups.items(), 1):
    cmd = commands.PickCommand(
        userid=evt1.userid,
        cmdid=f"{util.nearest_second()}_Pick_{evt1.userid}_batch{idx}",
        partition=None,
        parameters=[{"Parameter": "Target", "Value": evt1.target}],
        tubes=[{"Tube": t, "RckBCR": t, "PltType": plate_type} for t in tubes],
        biobankid=evt1.platetype_to_cmd(plate_type)
    )
    commands_list.append(cmd)
    print(f"\n  Command {idx} ({plate_type}ml):")
    print(f"    cmdid: {cmd.cmdid}")
    print(f"    biobankid: {cmd.biobankid}")
    print(f"    tubes: {len(cmd.tubes)} -> {[t.get('Tube') if isinstance(t, dict) else t for t in cmd.tubes]}")
    print(f"    parameters: {cmd.parameters}")

print("\n📤 XML OUTPUT FOR EACH COMMAND:")
for idx, cmd in enumerate(commands_list, 1):
    xml = cmd.toxml()
    # Show first 400 chars
    print(f"\n  Command {idx} XML (truncated):")
    print(f"  {xml[:400]}...")

# Test 2: Large multi-pick that exceeds plate capacity
print("\n\n" + "="*100)
print("TEST 2: Multi-Pick with tubes EXCEEDING plate capacity (50 tubes of 0.5ml, capacity=96)")
print("="*100)

# 96 0.5ml tubes (exceeds single plate) + 60 1.9ml tubes (need 2 plates)
multi_pick_2 = {
    "0.5": [f"SMALL_{i:04d}" for i in range(110)],  # 110 tubes - will need 2 plates
    "1.9": [f"LARGE_{i:04d}" for i in range(60)],    # 60 tubes - will need 2 plates
    "target": "Storage11",
    "User": "jason.cariaga"
}

print("\n📥 INPUT JSON:")
print(f"  0.5ml tubes: {len(multi_pick_2['0.5'])} tubes")
print(f"  1.9ml tubes: {len(multi_pick_2['1.9'])} tubes")
print(f"  target: {multi_pick_2['target']}")
print(f"  user: {multi_pick_2['User']}")

# Parse into event
evt2 = events.MultiPickRequest()
evt2.from_json(json.dumps(multi_pick_2))

print("\n📋 PARSED EVENT:")
print(f"  userid: {evt2.userid}")
print(f"  target: {evt2.target}")
print(f"  tube_groups:")
for plate_type, tubes in evt2.tube_groups.items():
    print(f"    {plate_type}ml: {len(tubes)} tubes")

# Define plate capacities
PLATE_CAPACITY = {
    "0.5": 96,
    "1.9": 48
}

print("\n🔄 CHUNKING TUBES BY PLATE CAPACITY:")
chunk_counter = 1
all_chunks = []

for plate_type, tubes in evt2.tube_groups.items():
    capacity = PLATE_CAPACITY.get(plate_type, 48)
    num_chunks = (len(tubes) + capacity - 1) // capacity  # Ceiling division
    
    print(f"\n  {plate_type}ml: {len(tubes)} tubes ÷ {capacity} capacity = {num_chunks} plate(s) needed")
    
    # Chunk the tubes
    for chunk_idx in range(num_chunks):
        start = chunk_idx * capacity
        end = min(start + capacity, len(tubes))
        chunk = tubes[start:end]
        all_chunks.append((plate_type, chunk_idx + 1, chunk))
        print(f"    Plate {chunk_idx + 1}: tubes {start+1}-{end} ({len(chunk)} tubes) -> {chunk[:2]}...")

print(f"\n📊 SUMMARY: {len(all_chunks)} total plates needed")

print("\n📤 CREATING COMMANDS FOR EACH PLATE:")
commands_list2 = []
for plate_type, plate_num, tubes in all_chunks:
    cmd = commands.PickCommand(
        userid=evt2.userid,
        cmdid=f"{util.nearest_second()}_Pick_{evt2.userid}_plate{plate_num}",
        partition=None,
        parameters=[{"Parameter": "Target", "Value": evt2.target}],
        tubes=[{"Tube": t, "RckBCR": t, "PltType": plate_type} for t in tubes],
        biobankid=evt2.platetype_to_cmd(plate_type)
    )
    commands_list2.append(cmd)
    print(f"\n  Command for {plate_type}ml Plate {plate_num}:")
    print(f"    cmdid: {cmd.cmdid}")
    print(f"    biobankid: {cmd.biobankid}")
    print(f"    tubes: {len(cmd.tubes)}")
    print(f"    destination (via parameters): {evt2.target}")

# Test 3: Single plate type
print("\n\n" + "="*100)
print("TEST 3: Single Plate Type (1.9ml only)")
print("="*100)

multi_pick_3 = {
    "1.9": ["SAMPLE_001", "SAMPLE_002", "SAMPLE_003"],
    "target": "TubePicker1",
    "User": "lisa.wang"
}

print("\n📥 INPUT JSON:")
print(json.dumps(multi_pick_3, indent=2))

evt3 = events.MultiPickRequest()
evt3.from_json(json.dumps(multi_pick_3))

print("\n📋 PARSED EVENT:")
print(f"  userid: {evt3.userid}")
print(f"  target: {evt3.target}")
print(f"  tube_groups: {evt3.tube_groups}")

print("\n🔄 COMMAND GENERATION:")
cmd3 = commands.PickCommand(
    userid=evt3.userid,
    cmdid=f"{util.nearest_second()}_Pick_{evt3.userid}",
    partition=None,
    parameters=[{"Parameter": "Target", "Value": evt3.target}],
    tubes=[{"Tube": t, "RckBCR": t, "PltType": "1.9"} for t in evt3.tube_groups["1.9"]],
    biobankid=evt3.platetype_to_cmd("1.9")
)

print(f"  cmdid: {cmd3.cmdid}")
print(f"  userid: {cmd3.userid}")
print(f"  biobankid: {cmd3.biobankid}")
print(f"  tubes: {len(cmd3.tubes)}")
print(f"  destination: {evt3.target}")

print("\n📤 XML OUTPUT:")
xml3 = cmd3.toxml()
print(f"{xml3[:600]}...")

print("\n" + "="*100)
print("✅ All multi-pick tests completed!")
print("="*100)
print("""
SUMMARY:
- Multi-pick requests group tubes by plate type (1.9ml, 0.5ml, etc.)
- Each plate type gets one command (or more if tubes exceed capacity)
- Capacity limits: 0.5ml = 96 tubes/plate, 1.9ml = 48 tubes/plate
- All tubes in a group share the same target destination (via parameters)
- Each command has a unique cmdid for tracking
""")
