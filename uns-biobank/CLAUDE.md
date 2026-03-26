# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

UNS Biobank is a Python interface for controlling Liconic biobank systems via MQTT Sparkplug B protocol. The application acts as a bridge between the UNS (Universal Numbering System) and physical Liconic biobank hardware, managing import/export/pick operations for laboratory sample storage.

## Development Setup

**Dependencies**: Managed by Poetry (Python 3.11+), built via Nix flake with poetry2nix
- Enter dev shell: `nix develop` (from repo root, provides Python env + poetry + deploy-rs)
- Run tests: `pyt` (aliased in devShell) or `python -m pytest`
- Run Flask dev server: `poetry run runflask`
- Run production server: `poetry run rungunicorn` (gunicorn with TLS)
- Build package: `nix build .#uns-biobank` (from repo root)
**Adding a Python dependency** (poetry2nix):
1. Add the package to `pyproject.toml` under `[tool.poetry.dependencies]`
2. Run `CURL_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt poetry lock` to update the lock file (corporate proxy requires the CA bundle)
3. Run `nix build .#uns-biobank` from the repo root to verify it builds. This is the only real verification — `nix flake lock` only resolves flake inputs (nixpkgs, poetry2nix, etc.), NOT Python packages.
4. If the build fails with a `nativeBuildInputs` error, add an override in `flake.nix` under `overrides1` (see existing examples for asyncio, paho-mqtt, etc.)
5. If the build fails with a version mismatch (`not satisfied by version X`), the lock file likely wasn't regenerated — re-run step 2

**Testing**:
- Run all tests: `pytest`
- Run specific marker: `pytest -m integration` or `pytest -m slow`
- Run single test: `pytest tests/path/to/test.py::test_name`
- Watch mode: `pytest-watch`

Available test markers (defined in both `pyproject.toml` and `pytest.ini`):
- `integration`: Integration tests
- `slow`: Tests that take longer to run
- `fixt_data`: Tests that produce external files requiring cleanup
- `trouble`: Tests to isolate during debugging
- `hawk`: Tests for drop files
- `flaky`: Flaky tests (pytest.ini only)
- `app`: Tests for Flask app (pytest.ini only)

**Note**: `pyproject.toml` sets `pythonpath = ["unsbiobank"]`, so imports use `from unsbiobank.domain import ...` (not relative paths from root).

## Architecture

The codebase follows **domain-driven design** with clean architecture principles:

```
unsbiobank/
├── domain/          # Core business logic, commands, events, models
├── service_layer/   # Handlers, message bus, unit of work
├── adapters/        # External integrations (Liconic API, inventory)
└── entrypoints/     # Flask app, MQTT consumer
```

### Key Patterns

**Message Bus (Actor-Based)**:
- `messagebus.py` uses Pykka ThreadingActor for concurrent message handling
- Commands and events are queued and processed sequentially
- Access UoW via `bus.ask('uow')`

**Unit of Work Pattern**:
- `MQTTUnitOfWork` manages transactional boundaries
- Provides access to repositories (biobank, mqttpub, spblistener)
- WebSocket connections initialized during bootstrap: `biobankwebsocket1`, `biobankwebsocket2`

**Bootstrap Process** (`bootstrap.py`):
- Initializes message bus with event/command handlers
- Starts MQTT Sparkplug B consumer (HiveMQSubscribe)
- Establishes WebSocket connections to Liconic biobanks
- Injects dependencies into handlers via `inject_dependencies()` (inspects handler signatures)
- The `ispytest=True` flag skips MQTT consumer and WebSocket setup — used by all test fixtures

### MQTT Sparkplug B Integration

The application uses the `mqtt-spb-wrapper` library (v2.0.3+) for Sparkplug B protocol:
- Edge node publishes BIRTH/DEATH certificates
- Device metrics for job status, inventory, heartbeats
- SCADA can request rebirths via NODE_CMD messages
- Sequence numbers managed per Sparkplug B spec (bdSeq as int32)

**Important**: The Sparkplug B integration has specific quirks documented in `SIMULATOR_ISSUES_LOG.md`. Review this file when debugging MQTT or Ignition SCADA issues.

### Liconic Biobank API

Two biobank simulators/systems are supported:
- **Biobank 1** (TTLSWNPR149153): 0.5mL tubes (biobankid=1)
- **Biobank 2** (TTLSWNPR149071): 1.9mL tubes (biobankid=2)

Commands generate STXRequest XML format:
- `ImportCommand` → StorePlate
- `ExportCommand` → RetrievePlate
- `PickCommand` → RetrieveTube

Key fields in Liconic API:
- Use `RckBCR` for plate/rack barcodes (NOT `PltBCR`)
- Job IDs must be unique per session
- Vial size must be specified for exports on biobank 2

WebSocket connections handle real-time job status updates.

### Configuration Modes

`service_layer/config.py` auto-detects the environment:
- **test**: Active when `pytest` is in `sys.modules` (automatic during test runs)
- **dev**: When `FLASK_ENV=development`
- **local**: When `FLASK_ENV=local` (same DB as dev, different static storage paths)
- **prod**: Default fallback

Each mode configures MQTT broker hostname and Liconic API endpoints. The `test` config uses short hostnames (no FQDN), while others use `.regeneron.regn.com` suffixes.

## Testing Infrastructure

**Key Fixtures** (conftest.py):
- `fake_uow`: Mock UnitOfWork with FakeBiobank and MqttPub mock
- `stub_bus`: Creates a real MessageBus actor via bootstrap with `ispytest=True`, returns `(bus, event_stub, cmd_stub, stop)` — call `stop()` to clean up
- `fake_biobank`: Simulates Liconic API responses (importing returns XML with OK status)
- `fake_mqtt_pub`: Mock MQTT publisher that logs messages
- `flask_client` / `real_client`: Flask test clients with varying levels of mocking

When writing tests:
- Use `stub_bus` fixture to test message bus interactions — it's a factory: `bus, evt_stub, cmd_stub, stop = stub_bus(evt_type=MyEvent, cmd_type=MyCommand)`
- Import/export/pick JSON fixtures are available in `tests/fixtures/`
- Thread cleanup: `thread_kill()` helper in conftest.py marks all child threads as daemon
- Tests with external dependencies should use `@pytest.mark.integration`

## Common Patterns

**Handling Commands**:
1. Commands defined in `domain/commands.py` as dataclasses
2. Command handlers in `service_layer/handlers.py`
3. Commands generate XML via `.toxml()` method
4. Handlers post to Liconic API and publish status events

**Event Flow**:
1. MQTT consumer receives Sparkplug B message
2. Converted to internal Command/Event
3. Message bus routes to appropriate handler
4. Handler processes, emits new events
5. Events trigger additional handlers (recursive processing)

**Position Allocation** (for pick operations):
- `position_allocator.py` manages tube-to-plate assignment
- Uses `TubePosition` and `DestinationPlate` abstractions
- Validates tube/plate compatibility by size
- Handles multi-pick scenarios with plate capacity constraints

## Important Files

- `SIMULATOR_ISSUES_LOG.md`: Comprehensive log of all issues encountered with simulators (38+ documented issues). Review when debugging.
- `bootstrap.py`: Application entry point and dependency wiring
- `service_layer/handlers.py`: All event/command handler implementations
- `domain/events.py`: Event definitions (BiobankJobStatus, etc.)
- `adapters/biobankapi.py`: Liconic API client and WebSocket actors
- `entrypoints/mqtt_eventconsumer.py`: MQTT Sparkplug B consumer
- `conftest.py`: Pytest fixtures and test utilities

## Known Issues & Gotchas

1. **Sparkplug B rebirths**: Ignition SCADA may request frequent rebirths if sequence numbers are incorrect or new devices appear unexpectedly
2. **Job ID collisions**: Liconic API rejects duplicate job IDs; use timestamps. Job IDs also have a 50-char max — `_enforce_max_jobid_length()` in handlers.py hashes long IDs
3. **Connection resets**: Biobank simulators occasionally drop connections; app logs warnings and waits for reconnection
4. **Empty plate imports**: Supported as of commit e7afb9c
5. **Multipick operations**: Create one PickCommand per tube size/plate capacity, NOT one command for all tubes
6. **Interface naming**: Sim 1 uses Interface11/12, Sim 2 uses Interface21/22

## Deployment

Built and deployed via **Nix flakes** using `poetry2nix`. The flake (`../flake.nix`) defines:

- **`packages.uns-biobank`**: The application package (built from pyproject.toml via poetry2nix)
- **`packages.container`**: Docker image running `rungunicorn` (gunicorn with TLS)
- **`packages.service`**: systemd service unit deployed via `deploy-rs` to `tarpmpdhpmq03p`

**Production server**: Gunicorn with TLS, configured via CLI args in `rungunicorn()` (`flask_app.py`):
- TLS cert/key paths default to `/etc/ssl/certs/biobank.crt` and `/etc/ssl/private/biobank.key`
- Override with env vars: `TLS_CERTFILE`, `TLS_KEYFILE`, `GUNICORN_BIND`
- Single worker (required — app uses Pykka actors with shared state)
- Run locally: `poetry run rungunicorn`

**Local TLS setup** (self-signed cert for development):
```bash
sudo openssl req -x509 -newkey rsa:2048 \
  -keyout /etc/ssl/certs/biobank.key \
  -out /etc/ssl/certs/biobank.crt \
  -days 365 -nodes -subj '/CN=localhost'
```

**Environment variables**:
- `FLASK_ENV` controls config mode (see Configuration Modes above)
- `NETWORK_LEVEL=4` for UNS network hierarchy

## Development Branches

- `master`: Main production branch (use for PRs)
- `development`: Current development branch
- `staging`: Staging environment testing

## Flask Endpoints (Development/Testing)

- `/import`: Test import operation (publishes SPB import)
- `/export`: Test export operation
- `/pick`: Test pick operation
- `/pick/multi`: Test multi-pick operation
- `/pick/multi/<location>`: Multi-pick to specific location (Interface1, Interface2, Storage11, etc.)

Valid pick locations: Interface1, Interface2, Interface11, Interface12, Interface21, Interface22, Storage11, Storage12, Storage21, Storage22
