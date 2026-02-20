# Multipick Queue Issue - Analysis and Fix

## 🔴 Problem Identified

The multipick implementation was **NOT** creating individual PickCommand XML commands for each tube, as required by the simulator.

## The Issue Explained

### Current (Wrong) Behavior

**Input:** Multipick request with 5 tubes
```json
{
  "0.5": ["TUBE_001", "TUBE_002", "TUBE_003", "TUBE_004", "TUBE_005"]
}
```

**What was happening:**
- ❌ 1 single PickCommand created with all 5 tubes
- ❌ 1 XML command generated with 5 tubes listed inside
- ❌ Added to queue as 1 job

```xml
<STXRequest>
  <Command>
    <ID>..._Pick_user_batch1</ID>
    <Cmd>PickTubes</Cmd>
  </Command>
  <Tubes>
    <Tube>TUBE_001</Tube>
    <Plate>...</Plate>
    <Tube>TUBE_002</Tube>
    <Plate>...</Plate>
    <Tube>TUBE_003</Tube>
    <Plate>...</Plate>
    <Tube>TUBE_004</Tube>
    <Plate>...</Plate>
    <Tube>TUBE_005</Tube>
    <Plate>...</Plate>
  </Tubes>
</STXRequest>
```

### What Should Happen (Correct)

**Input:** Multipick request with 5 tubes
```json
{
  "0.5": ["TUBE_001", "TUBE_002", "TUBE_003", "TUBE_004", "TUBE_005"]
}
```

**What SHOULD happen:**
- ✅ 5 separate PickCommand objects created
- ✅ 5 separate XML commands generated (each with 1 tube)
- ✅ All 5 added to queue individually

Queue contains 5 jobs:
```
Job 1: PickCommand with ["TUBE_001"]
Job 2: PickCommand with ["TUBE_002"]
Job 3: PickCommand with ["TUBE_003"]
Job 4: PickCommand with ["TUBE_004"]
Job 5: PickCommand with ["TUBE_005"]
```

Each produces its own XML:
```xml
<!-- XML 1 -->
<STXRequest>
  <Command>
    <ID>..._Pick_user_tube1</ID>
    <Cmd>PickTubes</Cmd>
  </Command>
  <Tubes>
    <Tube>TUBE_001</Tube>
    <Plate>...</Plate>
  </Tubes>
</STXRequest>

<!-- XML 2 -->
<STXRequest>
  <Command>
    <ID>..._Pick_user_tube2</ID>
    <Cmd>PickTubes</Cmd>
  </Command>
  <Tubes>
    <Tube>TUBE_002</Tube>
    <Plate>...</Plate>
  </Tubes>
</STXRequest>

<!-- And so on for tubes 3, 4, 5 -->
```

## Root Cause

**Location:** `/home/harry/code/uns-biobank/uns-biobank/unsbiobank/service_layer/handlers.py`

### In `handle_multi_pick_request` (was lines 207-280)

```python
# OLD CODE (WRONG)
for chunk_index, tube_chunk in enumerate(tube_chunks):
    create_and_queue_pick_command(
        userid=evt.userid,
        tubes=tube_chunk,  # ❌ ALL tubes in chunk!
        ...
    )
```

This grouped tubes by plate capacity and created ONE command per plate.

### Also in `handle_pick_request` (was lines 115-135)

```python
# OLD CODE (WRONG)
create_and_queue_pick_command(
    userid=evt.userid,
    tubes=evt.tubes,  # ❌ ALL tubes passed!
    ...
)
```

This created ONE command with ALL tubes.

## ✅ Fix Applied

### Changed `handle_pick_request`

```python
# NEW CODE (CORRECT)
for tube in evt.tubes:
    create_and_queue_pick_command(
        userid=evt.userid,
        tubes=[tube],  # ✅ ONE tube per command
        parameters=evt.parameters,
        plate_type=evt.plttype,
        partition=evt.purpose,
        uow=uow,
        source_partition=source_partition
    )
```

### Changed `handle_multi_pick_request`

```python
# NEW CODE (CORRECT)
for tube_index, tube in enumerate(tubes, 1):
    parameters = [
        {"Parameter": "Target", "Value": evt.target},
    ]
    
    create_and_queue_pick_command(
        userid=evt.userid,
        tubes=[tube],  # ✅ ONE tube per command
        parameters=parameters,
        plate_type=plate_type,
        uow=uow,
        correlation_id=f"{correlation_id}_tube{tube_index}",
        source_partition=getattr(evt, 'source_partition', None)
    )
```

## Key Changes

### What Changed

| Aspect | Before | After |
|--------|--------|-------|
| Commands per tube | 1 massive command with N tubes | N individual commands (one per tube) |
| XML output count | 1 giant XML | N separate XMLs |
| Queue entries | 1 job with N tubes | N jobs (one per tube) |
| Correlation ID | `...batch{chunk}` | `...tube{index}` |
| Logging | "Queued plate X with Y tubes" | "Queued tube X/Y" |

### What DIDN'T Change

- ✅ How tubes are parsed from JSON
- ✅ How plate types are identified
- ✅ Position allocation logic (still in PickCommand.allocate_positions)
- ✅ XML format (each individual command still produces valid XML)
- ✅ Inventory callback usage
- ✅ Parameter handling

## Impact

### Simulator Compatibility

✅ Now each PickCommand generates ONE XML command  
✅ Each XML has ONE tube (matching original pick function)  
✅ Simulator receives individual commands to process one at a time  
✅ Queue management processes commands sequentially  

### Example Output

**Before:** Multipick with 3 tubes → Queue has 1 item (3 tubes in 1 command)  
**After:** Multipick with 3 tubes → Queue has 3 items (1 tube per command)

### Performance Note

Creating more queue entries (one per tube instead of one per plate) means:
- Slightly more memory for the queue (but negligible)
- More granular queue processing (actually better for monitoring)
- Each command smaller and faster to serialize

## Testing

To verify the fix works:

```bash
# Run the test
python test_multipick_demo.py

# Should show individual commands created
# Example output:
# "Queued tube 1/5 for 0.5ml: TUBE_001"
# "Queued tube 2/5 for 0.5ml: TUBE_002"
# "Queued tube 3/5 for 0.5ml: TUBE_003"
# "Queued tube 4/5 for 0.5ml: TUBE_004"
# "Queued tube 5/5 for 0.5ml: TUBE_005"
```

## Verification Checklist

- [x] `handle_pick_request` creates one command per tube
- [x] `handle_multi_pick_request` creates one command per tube
- [x] Each command uses `tubes=[tube]` (list with one element)
- [x] Correlation IDs track individual tubes
- [x] Logging shows tube-by-tube queuing
- [x] XML format maintained (one command per tube)
- [x] Queue entries created individually

## Files Modified

```
/home/harry/code/uns-biobank/uns-biobank/unsbiobank/service_layer/handlers.py
  - handle_pick_request() - lines 115-137
  - handle_multi_pick_request() - lines 207-253
```

## Summary

✅ **Issue:** Multipick was creating grouped commands, not individual commands per tube  
✅ **Fix:** Modified handlers to create one PickCommand per tube  
✅ **Result:** Each tube gets its own XML command, matching original pick function  
✅ **Compatibility:** Simulator now receives individual commands as expected  

The code now correctly implements: "multipick should make however many of the same pick command xml commands equal to the number of tubes in the multipick."
