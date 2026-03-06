# Simulator Issues Log — Development History

> **Purpose:** Document all simulator-related issues encountered during UNS Biobank development so they can be anticipated when transitioning to real hardware.
>
> **Generated:** 2026-02-25 | **Updated:** 2026-03-05 |

---

## Issues Data Table

| # | Category | Date(s) | Error / Symptom | Root Cause | Fix / Resolution | Commit(s) | Status |
|---|----------|---------|----------------|------------|-----------------|-----------|--------|
| 1 | SPB Wrapper | 2024-08-30 | Continuous rebirth loops — edge node kept issuing rebirths after every command, never stabilizing | Shared global sequence numbers in `sparkplug_b.py` caused the SCADA (Ignition) to detect out-of-order messages and send rebirth commands repeatedly | Refined edits to the SPB wrapper, but issue persisted at this stage; eventually addressed by enabling edge node rebirth cmd handling (see #12) | `c8313b3` | Resolved (Oct 2025) |
| 2 | Code Management | 2024-09-04 | Changes not syncing between commits — inconsistent codebase state | Some files were not included in previous commits, leaving the codebase in a broken intermediate state | Synced all uncommitted changes in a follow-up commit | `0d4eb92` / `5e72f26` | Resolved |
| 3 | Application Code | 2024-09-09 | Occasional `NoneType` errors when calling on jobs | Job objects or queue entries were sometimes `None` when accessed, likely due to timing issues with the FIFO queue | Added null checks before accessing job attributes | `f494c9c` | Resolved |
| 4 | MQTT Library | 2024-09-20 | paho-mqtt version incompatibility — old paho-mqtt API breaking MQTT connections | The mqtt-spb-wrapper was using paho-mqtt < 2.0 API; upgrading exposed breaking changes in callback signatures and connection handling | Successfully updated paho-mqtt to 2.1.0; had to revert `mqtt_spb_wrapper` changes first, then reintegrate | `ad01c95` / `5e4931d` | Resolved |
| 5 | SPB Wrapper | 2024-09-20 – 2024-10-28 | `mqtt_spb_wrapper` integration failures — had to revert changes multiple times | Wrapper integration was fragile; changes to accommodate the new paho-mqtt broke other parts of the wrapper | Reverted changes, then re-integrated carefully with the wrapper. Took ~5 weeks of iterative fixes | `49c374e` / `ec256e5` / `4343dfc` | Resolved |
| 6 | Application Code | 2024-10-09 | Responses not being sent — commands succeeded at simulator but response never published to UNS | `userid` field was not mapping correctly between incoming SPB commands and outgoing responses | Fixed userid mapping logic in response handlers | `729bc58` | Resolved |
| 7 | SPB Wrapper | 2024-10-17 | Could not receive Sparkplug B messages from Ignition; JSON objects could not be set as metric values | Ignition sends SPB payloads with JSON objects as string values; the wrapper's `sparkplug_b.py` could not handle JSON object types as metric values | Fixed SPB message parsing in `mqtt_eventconsumer.py` to handle Ignition's format; fixed `sparkplug_b.py` to allow JSON objects as values | `c281c4c` | Resolved |
| 8 | SPB Wrapper | 2024-10-28 | `int` arrays caused exceptions in mqtt-spb-wrapper | Integer array metric types were not handled properly in the protobuf serialization layer | Fixed array handling in mqtt-spb-wrapper's serialization code | `c109372` / `af06cd2` / `a9c4fe0` | Resolved |
| 9 | SPB Wrapper | 2024-10-28 | `death/birth` sequence used `int64` instead of `int32` — SPB spec violation | `bdSeq` (birth/death sequence) was being published as `int64` datatype; Sparkplug B spec requires `int32` for some fields | Changed `bdSeq` from `int64` to `int32` in the edge node and device classes | `d5d27e6` / `de3ac42` / `0f4f6d5` | Resolved |
| 10 | SPB Wrapper | 2024-10-26 | DEATH messages not sent on graceful disconnect | Paho-mqtt doesn't send LWT (Last Will Testament) on graceful disconnect; only on unexpected disconnect | Added explicit DEATH message publishing in the wrapper before graceful disconnect, rather than relying solely on LWT | `8043576` | Resolved |
| 11 | SPB Wrapper | 2024-10-26 | `MetricValue` callback caused infinite loopback on rebirth | When a rebirth message was processed, `MetricValue` callbacks would fire, which could trigger another rebirth, creating an infinite loop | Modified `MetricValue` callback to skip execution during BIRTH messages | `c30976d` | Resolved |
| 12 | SPB Wrapper | 2024-11-07 | App could not receive Ignition SPB JSON values; rebirth issues in wrapper | Ignition publishes metric values as string-encoded JSON; the app tried to parse them as raw objects. Additionally, rebirth handling had bugs in the wrapper | Decided on receiving string casts and converting to JSON for parsing. Fixed rebirth handling bugs in mqtt-spb-wrapper | `8ef177c` | Resolved |
| 13 | SPB Wrapper | 2025-06-20 | SCADA send command broken; metric timestamps parsed as string; `getValueDataType()` not implemented | Multiple issues in wrapper v2.0.3: SCADA command sending failed, timestamps defaulted to string instead of integer, and `getValueDataType()` was a stub | Release 2.0.4 — Fixed SCADA send command, implemented `getValueDataType()`, fixed timestamp to use integer type, added DEATH on graceful disconnect | `9059ac0` | Resolved |
| 14 | Configuration | 2025-08-29 | Running app locally created errors | Local environment configuration did not match dev environment; missing config paths or variables for local runs | Allowed local environment to also run on dev configs; added `local` environment type | `55db092` | Resolved |
| 15 | Configuration | 2025-09-29 | Prod and dev connected to same group node and edge node — causing conflicts | Both production and development deployments used the same `biobank1` group and `unsbiobank` edge node on the MQTT broker, causing message collisions | Created separate group node for prod connection; kept dev in same `biobank1` group | `99ba696` | Resolved |
| 16 | Liconic Software | 2025-09-29 | `PltBCR` field not recognized — plate barcodes not matching | STXRequest XML used `PltBCR` for plate barcodes, but the Liconic API expected `RckBCR`. This field name requirement applies to real hardware as well | Changed barcode field from `PltBCR` to `RckBCR` throughout STXRequest generation. Also added FQDNs for MQTT server and Liconic sims in config. **Note:** current code still shows `PltBCR` in several paths — see #45 | `d28443e` | Resolved |
| 17 | Application Code | 2025-10-08 | `xml.toprettyxml()` logger issues; `json of stxrequest` logger issues; excessive recurring log noise | Logging `toprettyxml()` output and JSON representations of STXRequests caused formatting issues and log clutter | Fixed logger formatting for XML and JSON; removed recurrent loggers for cleaner search; added `local` environment to config.py for local testing via `biobanktest` group | `8aeb53d` | Resolved |
| 18 | SCADA/Ignition | 2025-10-28 | Rebirths still occurring after sending commands (DDATA publishes) | Publishing DDATA messages (e.g., job status updates) caused Ignition to request rebirths, likely due to sequence number issues or missing birth certificates for new devices | Formally enabled edge node rebirth CMD handling — when Ignition requests rebirth, the app now processes it and re-publishes births | `cf67d6f` | Resolved |
| 19 | Liconic Software | 2025-10-30 | Biobank status change from `init` did not exist in websocket messages; rebirth triggered on job status publish | The Liconic WebSocket protocol doesn't always include `init → error` transitions in status messages; publishing job status created new metrics that Ignition didn't recognize, triggering rebirths. This WS behavior will be the same on real hardware | Added check for rebirth state before publishing job status; added `if` conditions for biobank status change handling when `error` status comes from `init` state (not present in WS messages) | `80566de` | Resolved |
| 20 | Application Code | 2025-11-20 | Flask app would not start | Missing comma in Python dictionary/list in Flask app configuration | Added the missing comma | `6ae10b2` | Resolved |
| 21 | Liconic Software | 2025-12-22 | `'Level'` message missing an item check — crash on string field | The `Level` field in Liconic WebSocket messages is a plain string, but the code tried to iterate or index into it as if it were a list/dict. This is the Liconic WS message format (same on real hardware) | Added item check for `Level` field; treat it as a string rather than a container | `b8eed77` | Resolved |
| 22 | Application Code | 2026-01-07 | Accidentally creating SPB devices named `Last_Failed_Job` and `Event Listener` — causes rebirth | When publishing tags like `Last_Failed_Job` or `Event Listener`, the code inadvertently registered them as new SPB devices. Ignition detected unknown devices and requested rebirths | Fixed device creation logic to not create SPB devices from tag names; ensured only actual hardware devices are registered | `c08ee7e` | Resolved |
| 23 | Application Code | 2026-01-15 | Device WebSocket job status queries interfering with refactored GET API | The old pattern of querying job status via device WebSocket connections conflicted with the new GET API-based approach for job metadata | Commented out device WebSocket functionality for job status; let the refactored GET API handle job metadata | `bcdc5c4` | Resolved |
| 24 | Liconic Software | 2026-01-22 | Exporting plate on second biobank (sim 2 / 071) gave Liconic errors | Vial size was not being specified when sending export commands to the second biobank (TTLSWNPR149071); the Liconic API requires explicit vial size for certain operations. Expect the same requirement on real hardware | Corrected the export command to include vial size specification for the second biobank | `6c1fcf1` | Reverted then re-fixed |
| 25 | Code Management | 2026-01-27 | Revert of issue #24's fix | The fix for the second biobank export also included other changes that caused side effects | Reverted commit `6c1fcf1` entirely; the underlying issue was addressed by later work | `e740d6d` | Resolved |
| 26 | Application Code | 2026-02-10 | Could not import plates with no tubes (empty plate import failed) | Import handler required tubes to be present in the import request; empty plate imports were not handled | Fixed import handler to allow plates with no tubes; modified event listener logic for import completion detection | `e7afb9c` | Resolved |
| 27 | Liconic Software | 2026-02-10 | Event listener logic did not match actual `POST_msg` DDATA format | The event listener was parsing messages in a different format than what the Liconic software actually sends via DDATA callbacks. The POST_msg format is a Liconic protocol detail that applies to real hardware | Fixed event listener parsing logic to match actual POST_msg DDATA structure; added allowed parameters for import jobs | `8d20b77` | Resolved |
| 28 | Application Code | 2026-02-18 | Second simulator (071) event listener endpoint missing | Only the first simulator (149153) had an event listener endpoint; the second biobank (149071) had no way to receive POST messages | Added new event listener endpoint for sim 2 (071); needed additional fix for `on_message` to determine which hostname sent the event | `563d6d0` | Resolved |
| 29 | Liconic Simulator | 2026-02-20 | Multipick from two simulators in same call not working | When a multipick request needed tubes from both simulators, the implementation only sent commands to one | The issue was caused by jobs getting stuck in the simulator. The job requires both simulators to be functional | `e6eab27` | Resolved |
| 30 | Application Code | 2026-02-11 (test date) | Multipick created 1 grouped command instead of N individual commands | handle_multi_pick_request bundled all tubes into one PickCommand XML, but the Liconic API expects one PickCommand per plate | Changed handlers to create one PickCommand per tube size and max tube capacity and  with tubes=[tube] instead of passing all tubes in a single command | `e6eab27` | Resolved |
| 31 | Liconic Simulator | 2026-02-23 19:50 UTC | `ConnectionResetError(104, 'Connection reset by peer')` and `RemoteDisconnected('Remote end closed connection without response')` — repeated rapidly on hostname 2 | Simulator 2 (TTLSWNPR149071) closed the connection; the app kept retrying HTTP requests immediately, getting reset errors in a tight loop. May also occur on real hardware under network instability | Handler logs warning: "Connection was reset by the peer on hostname 2. Will not send any new data until reconnection is made." — app halts data to that host until reconnection | Observed in `log.txt` | _Runtime issue — handled by reconnection logic_ |
| 32 | SCADA/Ignition | 2026-02-23 21:44 UTC | `Could not send publish_birth(), not connected to MQTT server` followed by continuous rebirth loop (every ~6 seconds) | MQTT connection not yet established when `publish_birth()` was called; once connected, Ignition kept requesting rebirths in a loop | Birth publish delayed until connection is confirmed; rebirth loop is a known interaction with Ignition's rebirth interval | Observed in `flask.log` | _Recurring — known behavior_ |
| 33 | Test Data | 2026-02-23 21:46–21:47 UTC | `Request validation error` / `Tube X has not been found` on pick commands | Pick commands sent tube barcodes (e.g., `MPTEST19A`, `MPTEST05A`, `009010test1`) that the simulator didn't have in its inventory | Test tubes need to be imported/registered before pick commands can succeed. This is expected Liconic behavior for unregistered tubes | Observed in `flask.log` | _Expected — test data issue_ |
| 34 | Test Data | 2026-02-23 21:47 UTC | `Plate is unknown` on export command | Attempted to export a plate barcode that doesn't exist in the simulator's storage | Plate must be imported first before it can be exported. Expected Liconic behavior | Observed in `flask.log` | _Expected — test data issue_ |
| 35 | Liconic Software | 2026-02-23 21:59 UTC | `Job Id already exists` on import command | Import command reused a job ID that was already registered in the Liconic software from a previous run. The Liconic API enforces unique job IDs — this applies to real hardware as well | Job IDs must be unique per session; timestamps resolve most cases but rapid successive calls can collide | Observed in `flask.log` | _Intermittent — timing-dependent_ |
| 36 | Test Data | 2026-02-23 22:02 UTC | `Samples not found` on multipick from simulator 2 (hostname 2) | Multipick requested tubes from sim 2 that hadn't been imported into that specific simulator | Tubes must exist in the target inventory; cross-machine inventory isn't shared | Observed in `flask.log` | _Expected — test data issue_ |
| 37 | Test Data | 2026-02-23 22:20 UTC | `Rack with barcode: "MPTEST19_0219" already exists` on import | Attempted to import a rack/plate barcode that was already in the simulator's database from a prior import | Either export/delete the existing rack first, or use unique barcodes per test run | Observed in `flask.log` | _Expected — test data issue_ |
| 38 | Liconic Simulator | 2026-02-20 | `Device: Interface11, is not initialized` on import to sim 2 (hostname 2) | Import command sent to sim 2 via `biobankid=2` but the Liconic response indicated Interface11 was not initialized — the wrong interface (sim 1's) was being referenced. This may be a simulator initialization state issue rather than a code bug | Verify that sim 2 import commands reference Interface21, not Interface11. Cause is unknown, resolved by restarting and reinitializing both simulators | Observed in `log.txt` | Incomplete |
| 39 | SCADA/Ignition | 2026-02-20 | Rebirth triggered immediately after every NCMD `StorePlate` command | Publishing a new job caused Ignition to send `Node Control/Rebirth` within 1 second of the NCMD. App processes the rebirth but it adds a ~1s delay to every command cycle | Related to #18. After `publish_all_births()` completes, Ignition may still detect a brief metric gap. Maybe suppress back-to-back rebirths within a debounce window | Observed in `log.txt` | Incomplete |
| 40 | Application Code | 2026-03-03 (code review) | `LiconicBioBankAPI` and `LiconicBiobankAPI_2` hard-code `configfile["dev"]` — wrong config in prod/local | Both API classes reference `config.configfile["dev"]` directly instead of using `config.create_config()`, so prod/local environments always hit the dev Liconic hostnames | Change `config.configfile["dev"]["liconicapi1"]` to use `config.create_config()["liconicapi1"]` (and likewise for api2) in `biobankapi.py` | `biobankapi.py` L80, L155, L220, L353 | Incomplete |
| 41 | Application Code | 2026-03-03 (code review) | `BiobankWebSocket_1` and `BiobankWebSocket_2` also hard-code `configfile["dev"]` | Same root cause as #40 — WebSocket classes for both biobanks read from `configfile["dev"]` not the active config profile | Apply same fix: replace `config.configfile["dev"]` with `config.create_config()` in WebSocket constructors | `biobankapi.py` L220, L353 | Incomplete |
| 44 | Application Code | 2026-03-03 (code review) | `position_allocator.py` has unimplemented continuation from partially-filled plates | Two TODOs at top of module: no support for continuing picks to a plate that already has tubes, and no inventory query for occupied positions | Implement `occupied_positions` tracking and an inventory query to resume from a partial plate (needed for production multi-step picks) | `position_allocator.py` L17-L19, L226 | Incomplete |
| 45 | Liconic Software | 2026-03-03 (code review) | `PltBCR` used in all command XML output (Import, Export, Pick); Liconic API may expect `RckBCR` | All three command types (`ImportCommand`, `ExportCommand`, `PickCommand`) generate XML with `PltBCR` for the plate barcode element. The Liconic API documentation references `RckBCR`. Real hardware will use the same API | Audit all XML generation paths and confirm consistent field names against Liconic REST API docs. See also #16 | `commands.py` L75, L121, L359 | Incomplete |
| 46 | Application Code | 2026-03-03 (code review) | No custom error response for invalid plate types — silent early return | `ImportCommand.toxml()` and `ExportCommand.toxml()` log an error for `biobankid == 3` (unknown type) but return `None`, which will crash `xml.dom.minidom.parseString()` downstream | Add a custom error response event or raise a descriptive exception so the caller knows the command was rejected | `commands.py` L42-L43, L105 | Incomplete |
| 47 | Application Code | 2026-03-03 (code review) | WebSocket `start_ws()` recursive retry — potential stack overflow on sustained failures | Both `BiobankWebSocket_1.start_ws()` and `BiobankWebSocket_2.start_ws()` call themselves recursively after a non-`ConnectionError` exception. Persistent errors accumulate stack frames | Replace recursive `self.start_ws()` with a `while True` loop around the outer try/except in `biobankapi.py` | `biobankapi.py` L342-L344, L461-L463 | Incomplete |
| 48 | Application Code | 2026-03-03 (code review) | Queue overflow guard only logs — does not actually throttle | `handle_ready` checks `get_queue_len() > 5` but still calls `send_job()` on the next line. The warning has no effect | Either skip `send_job()` when queue length exceeds the threshold, or add a `time.sleep()` / backoff before sending | `handlers.py` L388-L390 | Incomplete |
| 49 | SCADA/Ignition | 2026-02-23 22:42–22:44+ UTC | Sustained rebirth loop — ~6 s interval, 30+ consecutive rebirths observed at end of `flask.log` | After MQTT reconnection, Ignition never stopped requesting rebirths; the app dutifully republished births each time. No circuit-breaker or debounce in `on_message` | Add a rebirth debounce: ignore `Node Control/Rebirth` if one was processed within the last N seconds (e.g., 10 s). Log when suppressed | Observed in `flask.log` L7531-L7780 | Incomplete |

---

## Recurring / Known Issues

These are known design-level concerns in the `mqtt-spb-wrapper` and the application layer that have caused multiple of the above issues:

| Category | Issue | Related Issues | Impact on Simulator Work |
|----------|-------|---------------|------------------------|
| Sequence Numbers | All devices share a single global `seqNum` in `sparkplug_b.py` | #1, #18, #32 | Causes SCADA (Ignition) to detect "lost" messages and continuously request rebirths |
| Death Messages | Only edge node has LWT; devices lack proper death coverage (should be added in log refactor) | #10, #13 | Devices appear "stuck online" after connection loss; SCADA cannot detect device failures |
| Rebirth Loops | No debounce/circuit-breaker on `Node Control/Rebirth` handling | #1, #11, #18, #19, #22, #32, #39, #49 | App can enter indefinite rebirth cycles (~6 s interval), blocking all other processing while republishing births |
| Config Hard-coding | `biobankapi.py` classes hard-code `configfile["dev"]` instead of using `create_config()` | #40, #41 | Prod/local environments silently use dev hostnames; will cause connection failures on real hardware |
| Birth Timing | Fixed 0.5s delay between births; no confirmation of broker processing | #32, #39 | May cause birth ordering violations; network latency not accounted for |
| Connection State | Devices share MQTT client but lack proper state tracking | #31, #38 | Devices may attempt operations while not properly connected |
| Error Recovery | Limited retry logic; minimal exception handling during connection sharing; recursive `start_ws()` | #31, #47 | Failures cascade; recursive retries risk stack overflow |

**Future suggestions:**

1. **Config hard-coding:** Replace all `config.configfile["dev"]` calls with `config.create_config()` in `biobankapi.py`.
2. **DEATH on disconnect:** Publish explicit device DEATH messages for each device before graceful shutdown.


---

## Timeline Summary

```
2024-08-30  ─── First rebirth loop observed
2024-09-04  ─── Commit sync issues
2024-09-09  ─── NoneType errors on job calls
2024-09-20  ─── paho-mqtt upgraded to 2.1.0
2024-09-20  ─── ← 5 weeks of wrapper integration struggles →
2024-10-09  ─── userid mapping fix
2024-10-17  ─── Ignition SPB message parsing fixed
2024-10-26  ─── Death message, callback loop, unit test fixes (wrapper)
2024-10-28  ─── int array exceptions, int64→int32 bdSeq, wrapper re-integration
2024-11-07  ─── Ignition JSON value parsing + rebirth bugs fixed
2024-12-20  ─── Job completion/progress status tracking added
2025-06-20  ─── Wrapper v2.0.4 release (multiple fixes)
2025-08-29  ─── Local environment config errors fixed
2025-09-29  ─── Prod/dev group node collision fixed; PltBCR→RckBCR
2025-10-08  ─── Logger formatting fixes
2025-10-28  ─── Rebirth cmd formally enabled
2025-10-30  ─── Rebirth-on-publish and init→error status fixes
2025-11-20  ─── Missing comma in Flask app
2025-12-22  ─── 'Level' string type check bug fix
2026-01-07  ─── Accidental device creation (Last_Failed_Job) fixed
2026-01-15  ─── Device WS job status replaced with GET API
2026-01-22  ─── Second biobank export vial size issue
2026-01-27  ─── Reverted above fix due to side effects
2026-02-10  ─── Empty plate import + event listener format fixes
2026-02-11  ─── Multipick grouped→individual command fix
2026-02-18  ─── Second simulator event listener added
2026-02-20  ─── Cross-simulator multipick (in progress); Interface init error on sim 2
2026-02-23  ─── Connection reset loops, rebirth loops, test data errors (logs)
2026-02-23  ─── Sustained 30+ rebirth loop observed in flask.log (22:42 – 22:44+)
2026-03-03  ─── Code review: issues catalogued (#38–#49)
2026-03-05  ─── Category refinement: Liconic Software vs Simulator vs Application Code distinction
```

---


## TODO: Before Hardware

1. **Config hard-coding (#40, #41)** — `LiconicBioBankAPI`, `LiconicBiobankAPI_2`, and both WebSocket classes hard-code `configfile["dev"]`. On real hardware with a prod deployment, **all HTTP and WebSocket connections will still go to the dev simulator hostnames**. This must be fixed.
   - **Action:** Replace every `config.configfile["dev"]` in `biobankapi.py` with `config.create_config()`.

2. **Rebirth loops (#1, #11, #12, #18, #19, #22, #32, #39, #49)** — Expect Ignition to request rebirths aggressively when sequence numbers or device registrations don't match expectations. The 30+ consecutive rebirth loop at end of `flask.log` shows this is not yet fully resolved.
   - **Action:** Implement a rebirth debounce timer (suppress rebirths within 10 s of the last one). Investigate per-device sequence numbers.

3. **PltBCR vs RckBCR inconsistency (#16, #45)** — All command types (Import, Export, Pick) currently emit `PltBCR` in XML output. The Liconic API documentation uses `RckBCR`. Real hardware may reject commands with the wrong field name.
   - **Action:** Audit all XML generation paths (`ImportCommand.toxml()`, `ExportCommand.toxml()`, `PickCommand.toxml()`) and confirm field names against Liconic REST API docs.

4. **Connection handling (#4, #5, #10, #31, #47)** — Real hardware may have different network characteristics (latency, disconnects). The `ConnectionResetError` pattern seen with sim 2 will likely recur. Recursive `start_ws()` risks stack overflow.
   - **Action:** Refactor WebSocket reconnection to iterative with exponential backoff.

5. **Vial size specification (#24)** — Different biobank hardware units may require explicit vial size parameters that the first unit doesn't.

6. **Job ID uniqueness (#35)** — The Liconic software enforces unique job IDs per session. The current `_enforce_max_jobid_length` with MD5 hashing helps but should be verified under high throughput.

7. **Multi-machine coordination (#28, #29)** — Routing commands to the correct physical machine and receiving responses from the right event listener. Cross-simulator multipick (#29) remains untested.

8. **Queue overflow (#48)** — The queue-length > 5 guard logs but does not throttle. Real hardware with slower operations may fill the queue.

9. **Invalid plate type handling (#46)** — `toxml()` returns `None` for unknown plate types, which will crash XML parsing. Add proper error handling.

10. **Partially-filled plate continuation (#44)** — Production multi-step picks will need to resume placing tubes on an already partially-filled plate.

---

## Appendix

Source evidence for issues (#38–#49):

### #38 — Device: Interface11, is not initialized
```
File: log.txt, line 71
"errormsg': 'Device: Interface11, is not initialized', …, hostname=2"
```

### #39 — Rebirth triggered after every StorePlate
```
File: log.txt, lines 38–42
Rebirth NCMD received ~1 s after StorePlate command was dispatched
```

### #40 — Hard-coded configfile["dev"] in LiconicBioBankAPI
```python
# biobankapi.py, line 80
self.conf = config.configfile["dev"]["liconicapi1"] #TODO: change depending on where application is placed
```

### #41 — Hard-coded configfile["dev"] in WebSocket classes
```python
# biobankapi.py, line 220
conf = config.configfile["dev"]["liconicapi1"]
# biobankapi.py, line 353
conf = config.configfile["dev"]["liconicapi2"]
```

### #44 — Position allocator TODOs
```python
# position_allocator.py, lines 17-19
# TODO: Support continuing from a partially-filled target plate (track occupied positions)
# TODO: Support querying plate contents from inventory to skip occupied positions
```

### #45 — PltBCR still in pick commands
```python
# commands.py, line 75
"PltBCR": self.plate.barcode,   #TODO needs work as barcode solution still TBD either use this or PltUID
```

### #46 — Silent None return on invalid plate type
```python
# commands.py, lines 42-43
logger.error("Incorrect plate type size specified. This should not happen")
#TODO for incorrect platetypes, we should make a custom error response from our side to UNS
return
```

### #47 — Recursive start_ws()
```python
# biobankapi.py, lines 342-344 (BiobankWebSocket_1)
ic("starting start_ws again as error occured..")
self.start_ws()
# Same pattern at biobankapi.py lines 461-463 (BiobankWebSocket_2)
```

### #48 — Queue overflow warning with no throttle
```python
# handlers.py, lines 388-390
if uow.biobankqueue.get_queue_len() > 5:
    logger.info("queue is too high at the moment. Must pause on sending jobs until time has passed!!")
uow.enqueue(uow.biobankqueue.send_job())  # <-- still sends
```

### #49 — Sustained rebirth loop (SCADA/Ignition)
```
File: flask.log, lines 7531–7780
30+ consecutive "Node Control/Rebirth" requests at ~6 s intervals (22:42:22–22:44:35 UTC)
```
