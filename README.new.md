# UNS-Biobank API Wrapper

<!-- TODO: Replace with actual badge URLs once CI is configured -->
<!-- ![Build](https://img.shields.io/badge/build-passing-brightgreen) -->
<!-- ![Tests](https://img.shields.io/badge/tests-passing-brightgreen) -->
<!-- ![Python](https://img.shields.io/badge/python-3.11+-blue) -->

## Purpose

1. API Wrapper between an MQTT broker communicating with a Unified Namespace (UNS) and the Liconic Biobank's customized WADL server.
2. Translates JSON messages from MQTT into XML commands for the Biobank server.
3. Receives Biobank responses as XML and converts to JSON for messaging back to UNS for diagnostics.
4. Implements a FIFO queue system so that commands going to the WADL server are controlled and ordered according to UNS user requests.
5. Uses Flask to receive responses from Liconic, Pykka actors for message bus concurrency, and MQTT-paho (via mqtt-spb-wrapper) for Sparkplug B communications with the UNS.

## Architecture

```
                        ┌───────────────────────┐
                        │    Ignition SCADA      │
                        │  (tarpmpduns04d:9088)  │
                        └──────────┬────────────┘
                                   │ Sparkplug B
                                   │ (NBIRTH/NDATA/NCMD/DDATA)
                        ┌──────────▼────────────┐
                        │    MQTT Broker         │
                        │  (HiveMQ / Mosquitto)  │
                        └──────────┬────────────┘
                                   │
                 ┌─────────────────▼─────────────────┐
                 │         uns-biobank Flask App      │
                 │  ┌─────────────────────────────┐   │
                 │  │ mqtt_eventconsumer.py        │   │
                 │  │  (HiveMQSubscribe)           │   │
                 │  │  - Edge Node + 16 Devices    │   │
                 │  │  - SCADA entity for dev cmds │   │
                 │  └──────────┬──────────────────┘   │
                 │             │ events                │
                 │  ┌──────────▼──────────────────┐   │
                 │  │ MessageBus (Pykka Actor)     │   │
                 │  │  - Event handlers            │   │
                 │  │  - Command handlers          │   │
                 │  └──────────┬──────────────────┘   │
                 │             │ commands              │
                 │  ┌──────────▼──────────────────┐   │
                 │  │ BioBankQueue (FIFO)          │   │
                 │  │  - Throttle at 5 jobs        │   │
                 │  └──────────┬──────────────────┘   │
                 │             │ XML                   │
                 │  ┌──────────▼──────────────────┐   │
                 │  │ BiobankWebSocket_1 / _2      │   │
                 │  │  (Pykka Actors)              │   │
                 │  └──────────┬──────────────────┘   │
                 └─────────────┼─────────────────────┘
                               │ HTTP POST + WebSocket
              ┌────────────────▼───┐  ┌──────────────────┐
              │ TTLSWNPR149153     │  │ TTLSWNPR149071   │
              │ (0.5ml tubes)      │  │ (1.9ml tubes)    │
              │ Liconic Biobank #1 │  │ Liconic Biobank #2│
              └────────────────────┘  └──────────────────┘
```

### Message Flow

1. **UNS → MQTT Consumer**: `mqtt_eventconsumer.py` receives SPB NCMD commands
2. **Event Parsing**: SPB payloads converted to domain events (`ImportRequest`, `ExportRequest`, `PickRequest`, `MultiPickRequest`)
3. **Message Bus**: Pykka actor routes events to handlers in `handlers.py`
4. **Command Queuing**: Handlers create `ImportCommand`/`ExportCommand`/`PickCommand` and add to `BioBankQueue`
5. **WebSocket API**: Commands converted to XML and POSTed to Liconic servers
6. **Status Publishing**: Responses and device statuses published back to UNS via SPB DDATA messages

## Key Operations

| Operation | What it does | Data needed |
|-----------|--------------|-------------|
| **Import** | Put a whole plate INTO storage | Plate barcode (`RckBCR`), transfer station, partition, optional tube metadata |
| **Export** | Take a whole plate OUT of storage | Plate barcode, transfer station, plate type |
| **Pick** | Grab specific tubes from plates | Tube barcodes, plate type, optional source/target partition |
| **Multi-pick** | Pick tubes across multiple plate types in one request | Tube barcodes grouped by plate type (`1.9`/`0.5`), target location |

### Plate Type Routing

| Plate Type | Biobank Host | Server ID | Default Partition |
|------------|-------------|-----------|-------------------|
| 0.5ml | TTLSWNPR149153 | 1 | Storage1 |
| 1.9ml | TTLSWNPR149071 | 2 | Test_21 |

## Project Structure

```
uns-biobank/
├── flake.nix                              # Nix flake: builds, dev shells, deploy config
├── Jenkins.groovy                         # CI/CD pipeline (Nix build → ECR → K8s deploy)
├── README.md
├── mqtt-spb-wrapper/                      # Sparkplug B protocol library (forked, EPL-2.0)
│   ├── pyproject.toml                     # mqtt_spb_wrapper v2.1.2
│   ├── Changelog.md                       # Wrapper release notes
│   ├── src/mqtt_spb_wrapper/              # MqttSpbEntity* classes
│   ├── examples/                          # Runnable SPB example scripts
│   └── tahu-1.0.10/                       # Eclipse Tahu protobuf definitions
├── mqtt-playground/                       # Local MQTT testing environment
│   ├── docker-compose.yml                 # Mosquitto broker on port 1883
│   ├── start.sh                           # Quick-start script
│   └── examples/                          # Valid/invalid/mixed SPB test scripts
└── uns-biobank/                           # Main application code
    ├── pyproject.toml                     # unsbiobank v0.1.0, Python ^3.11
    ├── conftest.py                        # Pytest fixtures and helpers
    ├── pytest.ini                         # Test markers
    ├── Dockerfile                         # Container build (Python 3.10)
    ├── docker-compose.yml                 # Local Docker dev environment
    ├── SIMULATOR_ISSUES_LOG.md            # Development history and known issues
    ├── tests/
    │   ├── unit/                           # Domain logic tests
    │   │   ├── test_commands.py
    │   │   ├── test_events.py
    │   │   ├── test_model.py
    │   │   ├── test_multipick.py
    │   │   ├── test_pick_positions.py
    │   │   ├── test_inventory.py
    │   │   └── test_util.py
    │   ├── integration/                    # Flask, MQTT, handler integration tests
    │   │   ├── test_flask.py
    │   │   ├── test_handlers.py
    │   │   ├── test_biobank.py
    │   │   ├── test_mqtt.py
    │   │   └── test_workflow_trace.py
    │   └── fixtures/                       # XML/JSON test data
    └── unsbiobank/
        ├── bootstrap.py                    # Dependency injection, actor startup
        ├── domain/                         # Events, commands, models, utilities
        │   ├── events.py                   # ImportRequest, ExportRequest, PickRequest, MultiPickRequest
        │   ├── commands.py                 # ImportCommand, ExportCommand, PickCommand (→ XML)
        │   ├── model.py                    # BioBankQueue (FIFO job queue)
        │   ├── udt.py                      # Plate, Tube, Parameter namedtuples
        │   ├── util.py                     # JSON↔XML conversion, Partition enum, timestamps
        │   └── position_allocator.py       # Tube position allocation for pick jobs
        ├── service_layer/
        │   ├── config.py                   # Environment configs (test/local/dev/prod)
        │   ├── handlers.py                 # Event→Command handlers, queue management
        │   ├── messagebus.py               # Pykka actor-based message bus
        │   └── unit_of_work.py             # UoW pattern: biobank APIs + queue + WebSockets
        ├── adapters/
        │   ├── biobankapi.py               # LiconicBioBankAPI, WebSocket actors
        │   └── inventory.py                # LiconicInventoryAdapter (tube/plate lookup)
        └── entrypoints/
            ├── flask_app.py                # Flask routes, app factory
            └── mqtt_eventconsumer.py       # HiveMQSubscribe: SPB edge node + device management
```

### Key Files to Understand First

| File | What it does |
|------|-------------|
| `uns-biobank/unsbiobank/bootstrap.py` | Wires everything together: message bus, WebSockets, MQTT subscriber |
| `uns-biobank/unsbiobank/entrypoints/mqtt_eventconsumer.py` | MQTT Sparkplug B edge node with 16 devices; publishes births, handles commands |
| `uns-biobank/unsbiobank/service_layer/handlers.py` | Converts events to commands and queues them |
| `uns-biobank/unsbiobank/domain/commands.py` | `ImportCommand`, `ExportCommand`, `PickCommand` with `toxml()` methods |
| `uns-biobank/unsbiobank/service_layer/config.py` | Environment-specific config (MQTT broker, Liconic hostnames, ports) |
| `uns-biobank/unsbiobank/adapters/biobankapi.py` | HTTP POST to Liconic + WebSocket actors for real-time communication |

## Starting Up Development

### Prerequisites

- [Nix](https://nixos.org/download.html) with flakes enabled
- [direnv](https://direnv.net/) (recommended)

### Environment Setup

```bash
# 1. Enter the Nix development shell
nix develop

# Or with direnv (auto-activates on cd):
direnv allow
direnv reload .

# 2. Install Python dependencies
cd uns-biobank
poetry install

# 3. Verify your setup
python -c "from unsbiobank.domain.events import PickRequest; print('Imports OK')"
```

**Notes:**
- Make sure `flake.nix` has `CURL_CA_BUNDLE` in devShells and envVars
- The Nix shell provides Python 3.11+, Poetry, and deploy-rs
- The `pyt` alias for `python -m pytest` is available in the dev shell

### Nix Build Targets

```bash
nix build .#uns-biobank     # Build the application
nix build .#container        # Build Docker container image
nix build .#mqtt-spb-wrapper # Build the SPB wrapper independently
nix develop .#poetry         # Shell with only Poetry (for dependency management)
```

## Running the Application

From the `uns-biobank` folder:

```bash
cd uns-biobank
python -m unsbiobank.entrypoints.flask_app
```

### What You Should See

When the app starts successfully, you'll see:
- `url set as http://...` — Biobank API endpoints configured
- `Connected to MQTT server` / `You are subscribed to the MQTT broker` — MQTT broker connected
- `Published BIRTH message` — Sparkplug B node and devices announced
- `Starting web socket of 1st Liconic server.` — WebSocket actors started
- `RECEIVED: {'Device': {...}}` — Hardware status updates arriving
- `Running on http://127.0.0.1:5000` — Flask server ready

### Environment Modes

| `FLASK_ENV` | Mode | MQTT Group | Liconic Hosts |
|-------------|------|-----------|---------------|
| `development` | Dev | `biobank` | `*.regeneron.regn.com` (FQDN) |
| `local` | Local | `biobanktestpick` | `*.regeneron.regn.com` (FQDN) |
| _(unset)_ | Prod | `biobank1` | `*.regeneron.regn.com` (FQDN) |
| _(pytest)_ | Test | `biobank` | Short hostnames |

## Running Tests

From the `uns-biobank` folder:

```bash
cd uns-biobank

# Run all unit tests
python -m pytest tests/unit -v

# Run a specific test file
python -m pytest tests/unit/test_util.py -v

# Run a specific test by name
python -m pytest tests/unit/test_commands.py::test_cmd_to_xml -v

# Run integration tests (requires MQTT broker / Liconic access)
python -m pytest tests/integration -v -m integration

# Run all tests
python -m pytest -v
```

### Test Markers

| Marker | Purpose |
|--------|---------|
| `integration` | Tests requiring external services (MQTT, Liconic) |
| `slow` | Long-running tests |
| `trouble` | Tests to isolate/debug |
| `hawk` | Tests for drop files |

## Quick Verification

Test that imports work:
```bash
cd uns-biobank
python -c "from unsbiobank.domain.events import PickRequest; print('Imports OK')"
```

Test parsing a PickRequest:
```bash
cd uns-biobank
python - <<'PY'
from unsbiobank.domain.events import PickRequest
r = PickRequest().from_json({
    'Command': {'PltType': '0.5', 'User': 'me'},
    'Tubes': [{'PlateBarcode': 'PLT001', 'PX': 1, 'PY': 1, 'PYA': 0, 'PTV': 50}]
})
print("PickRequest parsed OK")
print("  tubes count:", len(r.tubes) if r.tubes else 0)
print("  plttype:", r.plttype)
print("  user:", r.userid)
PY
```

Test JSON-to-XML conversion:
```bash
cd uns-biobank
python -c "
from unsbiobank.domain.util import json_to_xml
import json
xml = json_to_xml(json.dumps({'STXRequest': {'Command': {'Cmd': 'StorePlate'}}}))
print(xml[:80] + '...')
print('XML conversion OK')
"
```

Test partition mapping:
```bash
cd uns-biobank
python -c "
from unsbiobank.domain.util import Partition
print(Partition.from_string('Storage 1'))   # Storage1
print(Partition.from_string('Storage 21'))  # Test_21
print(Partition.from_string('Interface 1')) # Interface11
print('Partition mapping OK')
"
```

## Understanding Console Output

When running the Flask app, you'll see device status messages like:

```
RECEIVED: {'Device': {'id': 'Interface11', 'init': 1, 'busy': 0, 'ready': 1, 'error': 0, 'door': 0, 'disabled': 0}}
```

**Field meanings:**

| Field | Meaning |
|-------|---------|
| `id` | Device name (Interface11, TubePicker11, Storage11, Lift, etc.) |
| `init` | 1 = initialized, 0 = not initialized |
| `busy` | 1 = currently executing a job, 0 = idle |
| `ready` | 1 = ready to accept work, 0 = not ready |
| `error` | Non-zero indicates an error condition |
| `door` | Physical door state (0 = closed, 1 = open) |
| `disabled` | 1 = administratively disabled, 0 = enabled |

### Registered SPB Devices

The edge node (`unsbiobank`) manages 16 devices:

| Device | Type | Data Tags |
|--------|------|-----------|
| `TTLSWNPR149153` | Liconic Host (0.5ml) | CmdResponse, Heartbeat, Queue_Length, Plate_In_Use, Current_Job, Current_Job_Status, Last_Completed_Job, Next_Job, Last_Failed_Job, EventListener |
| `TTLSWNPR149071` | Liconic Host (1.9ml) | _(same as above)_ |
| `Interface11/12/21/22` | Transfer Interface | init, busy, ready, error, door, disabled |
| `Storage11/12/21/22` | Storage Unit | _(same as above)_ |
| `TubePicker11/12/21/22` | Tube Picker | _(same as above)_ |
| `Lift` | Lift | _(same as above)_ |
| `EventListener` | Event Listener | POST_Msg, POST_Msg_sim071 |

## Common Flask Endpoints

```bash
# Home
curl http://localhost:5000/

# View logs in browser
curl http://localhost:5000/logs

# Test import operations
curl http://localhost:5000/import

# Test export operations
curl http://localhost:5000/export

# Test pick operations
curl http://localhost:5000/pick

# Test multi-pick operations
curl http://localhost:5000/pick/multi

# Multi-pick to a specific location
curl http://localhost:5000/pick/multi/Interface21

# Event listener (POST from Liconic sim 153)
curl -X POST http://localhost:5000/eventlistener -H "Content-Type: application/json" -d '{"data": "test"}'

# Event listener (POST from Liconic sim 071)
curl -X POST http://localhost:5000/eventlistener071 -H "Content-Type: application/json" -d '{"data": "test"}'

# Get jobs from Liconic scheduler
curl http://localhost:5000/getjobs

# Get user-specific jobs
curl http://localhost:5000/getuserjobs
```

### Valid Multi-Pick Locations

`Interface1`, `Interface2`, `Interface11`, `Interface12`, `Interface21`, `Interface22`, `Storage11`, `Storage12`, `Storage21`, `Storage22`

## Testing Sparkplug B Messages

### Using mqtt-playground (Docker)

```bash
cd mqtt-playground
./start.sh              # Starts Mosquitto broker on localhost:1883

# In another terminal:
python3 examples/valid_sparkplug_example.py     # Correct SPB message sequence
python3 examples/invalid_sparkplug_example.py   # Spec violations for testing
python3 examples/mixed_sparkplug_example.py     # Continuous mixed messages

# Stop:
docker-compose down
```

### Using mqtt-spb-wrapper examples

```bash
cd uns-biobank
python ../mqtt-spb-wrapper/examples/spb_eond_simple.py
```

Note: Requires an MQTT broker running on localhost:1883.

## Adding New Dependencies

From a top-level shell run `nix develop .#poetry`, then:

1. Go to nix development shell and run `poetry search <package>`
2. Add in the wanted version in `pyproject.toml` (or use `poetry add --lock packagename`)
3. `direnv reload .` to restart flake and have package installed
4. If step 3 doesn't work for poetry commands, use `poetry add <package>@<version>`

The `poetry.lock` file should show changes in git, and your dependency should be an entry in `pyproject.toml`.

Then `exit` to go back to top-level shell and `nix build .` will try to build the dependency environment. **This can possibly introduce a Nix error.** If that happens, try updating the version of poetry2nix or ask Matt for help.

`nix develop` will return you to the working environment.

## Reloading Changes in mqtt-spb-wrapper

If you make changes to the `mqtt-spb-wrapper` subfolder, reload your development environment:

```bash
direnv reload .
```

This reloads the flake and refreshes the environment, ensuring changes in `mqtt-spb-wrapper` are picked up.

## CI/CD Pipeline

The project uses a Jenkins pipeline (`Jenkins.groovy`) that:

1. **Build**: Uses a Nix container to run `buildWithNix container`, producing a Docker image
2. **Push**: Copies the image to a private registry via `skopeo`
3. **ECR**: Builds and publishes to AWS ECR (`pmpd/frappe` repo)
4. **Deploy**: Triggers a downstream K8s deploy job (`UNS/Biobank-UNS/manual_k8s_deploy`)

Deployable branches: `development`, `master`

### Nix Deployment

The flake also defines a `deploy-rs` target for systemd-based deployment:

```bash
# Deploy to tarpmpdapp03t
nix run .#deploy -- .#app03t.unsbiobank
```

## Troubleshooting

### "ModuleNotFoundError: No module named 'mqtt_spb_wrapper'"

Make sure you're in the Nix environment:
```bash
direnv reload .
```

Or set PYTHONPATH manually:
```bash
cd uns-biobank
PYTHONPATH=$(pwd):$(pwd)/../mqtt-spb-wrapper/src python -m pytest tests/unit -v
```

### "Could not send publish_birth(), not connected to MQTT server"

This warning appears briefly at startup before the connection is established. If it persists, check:
- MQTT broker is running and reachable
- Broker hostname/port in `config.py` are correct
- Network connectivity to `tarpmpduns04d` (port 1883)

### No "RECEIVED" messages appearing

- Check that Liconic servers are reachable (ping `TTLSWNPR149153`, `TTLSWNPR149071`)
- Verify WebSocket URLs in `biobankapi.py`
- Check FLASK_ENV is set correctly for your environment

### Poetry commands not working

If `poetry run` gives errors, use plain `python` instead (the Nix environment sets up paths correctly):
```bash
# Instead of: poetry run python -m ...
# Use: python -m ...
```

### "Job Id already exists" from Liconic

Job IDs are timestamped (`MMDDYYYY_HHMMSS_Import_user`). Rapid successive calls can collide. Wait a second between test commands, or restart the Liconic simulator to clear its job database.

### Connection reset errors (hostname 2)

```
ConnectionResetError(104, 'Connection reset by peer')
```
The app will log a warning and halt data to that host until reconnection. Check if the Liconic simulator/server is running and reachable.

## SPB Troubleshooting

### How to Run the Project

`nix develop` will drop you into a shell with the right dependencies, Python, and pytest.

`nix build .#uns-biobank` and `nix build .#container` will check if it will build on CI/CD.

1. Install into nixos environment and reload with `direnv reload .`
2. Move into `uns-biobank`. Your path should end with `.../uns-biobank/uns-biobank`
3. Run `python -m unsbiobank.entrypoints.flask_app`
4. It will take a couple of seconds for all MQTT items to begin updating
5. For editing Sparkplug B communications, look at `mqtt_eventconsumer.py`

### How to View Logs and What Errors to Watch

1. After running the project, log in to the Ignition UNS at `tarpmpduns04d:9088`
2. Go to **Status** → **Logs** under Diagnostics
3. Check for messages with logger title `SparkplugBPayloadHandler`

### Common SPB Errors

| Error | What it means | What to do |
|-------|-------------|-----------|
| `Unknown metric CmdResponse` from TTLSWNPR149153 | Device DBIRTH didn't include CmdResponse metric before DDATA published it | Check that `publish_all_births()` runs before any `publish_data()` calls |
| `Failed to handle sequence number check on DBIRTH...expected=x but received=y` | Sequence number mismatch between edge node and devices | Known issue with shared global `seqNum` in `sparkplug_b.py`. The wrapper shares one counter across all devices |
| Edge node shows `OFFLINE` in Ignition despite local logs showing connected | Ignition didn't receive or process NBIRTH correctly | Trigger rebirth via Ignition or wait for the app to reconnect. Check MQTT broker logs |
| Continuous rebirth loop (~6s interval) | Ignition keeps requesting rebirths after detecting metric/sequence issues | Known issue. App processes rebirth each time. A debounce mechanism is not yet implemented (see `SIMULATOR_ISSUES_LOG.md` #49) |

### SPB Topic Structure

```
spBv1.0/{group_name}/NBIRTH/{edge_node}           # Node birth
spBv1.0/{group_name}/NDEATH/{edge_node}           # Node death
spBv1.0/{group_name}/NDATA/{edge_node}            # Node data
spBv1.0/{group_name}/NCMD/{edge_node}             # Node command (from SCADA)
spBv1.0/{group_name}/DBIRTH/{edge_node}/{device}  # Device birth
spBv1.0/{group_name}/DDEATH/{edge_node}/{device}  # Device death
spBv1.0/{group_name}/DDATA/{edge_node}/{device}   # Device data
spBv1.0/{group_name}/DCMD/{edge_node}/{device}    # Device command
```

Default: `group_name=biobank`, `edge_node=unsbiobank`

## Known Issues

See `uns-biobank/SIMULATOR_ISSUES_LOG.md` for the complete development history with 49 documented issues. Key open items:

| # | Issue | Impact |
|---|-------|--------|
| 40, 41 | `biobankapi.py` hard-codes `configfile["dev"]` instead of `create_config()` | Prod/local use dev hostnames |
| 44 | Position allocator can't continue from partially-filled plates | Multi-step picks won't resume |
| 45 | `PltBCR` used in XML output; Liconic may expect `RckBCR` | Commands may be rejected by real hardware |
| 48 | Queue overflow guard logs but doesn't throttle | Queue can grow unbounded |
| 49 | No rebirth debounce — sustained loops observed (30+ rebirths) | Blocks all processing |

## Contributing

### Workflow

1. Create a feature branch from `development` (e.g., `feature/anly-your-feature`)
2. Make changes in `uns-biobank/` — avoid modifying `mqtt-spb-wrapper/` directly
3. Run tests: `cd uns-biobank && python -m pytest tests/unit -v`
4. If modifying mqtt-spb-wrapper, reload env: `direnv reload .`
5. Open a PR against `development`

### Commit Message Format

```
<type>: <short description>

Types: feat, fix, docs, chore, refactor, test
Examples:
  feat: add multipick handler for cross-simulator tube picking
  fix: corrected export command vial size for second biobank
  docs: update README with accurate testing instructions
```

### Project Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| Flask | ^3.0.1 | Web framework and test endpoints |
| pykka | ^4.0.1 | Actor model for MessageBus and WebSocket actors |
| mqtt-spb-wrapper | ^2.0.3 | Sparkplug B protocol (local fork, v2.1.2) |
| websocket-client | ^1.8.0 | Sync WebSocket connections to Liconic |
| xmltodict | 0.13.0 | JSON ↔ XML conversion |
| loguru | ^0.7.2 | Structured logging |
| icecream | ^2.1.3 | Debug printing |
| funcy | ^2.0 | Functional utilities (used for `where` queries on metrics) |
| requests | ^2.31.0 | HTTP client for Liconic REST API |

## mqtt-spb-wrapper Changelog

The forked `mqtt-spb-wrapper` (v2.1.2) includes several fixes beyond upstream:

| Version | Key Changes |
|---------|------------|
| 2.0.4 | Fixed SCADA send command, `getValueDataType()`, timestamp as int, DEATH on graceful disconnect |
| 2.0.3 | Removed unnecessary pandas dependency |
| 2.0.2 | Support for extra spB metric datatypes (bytes, File, UUID, DataSet); unit tests added |
| 2.0.1 | SCADA and Application entity classes; internal restructure; birth persistence; QoS; protobuf 3.20.3 |

Local fork additions: `int32` bdSeq (was int64), int array support, JSON metric values for Ignition, `MqttSpbEntityEdgeNodeWithDevices` class, rebirth handling.

## License

- **uns-biobank**: Copyright Regeneron Pharmaceuticals, 2024
- **mqtt-spb-wrapper**: [Eclipse Public License 2.0 (EPL-2.0)](mqtt-spb-wrapper/LICENSE)
- **Eclipse Tahu**: See [mqtt-spb-wrapper/tahu-1.0.10/LICENCE](mqtt-spb-wrapper/tahu-1.0.10/LICENCE)
