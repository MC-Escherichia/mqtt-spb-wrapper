# UNS Biobank - MQTT Sparkplug B Industrial IoT System

## Project Overview

This is a dual-component system that combines:
1. **mqtt-spb-wrapper** - A forked Python library implementing Eclipse Sparkplug B v1.0 protocol
2. **uns-biobank** - A Flask-based API wrapper that bridges MQTT/UNS communication with Liconic Biobank WADL servers

The system translates JSON messages from MQTT into commands for biobank hardware, implements FIFO queue management, and provides real-time status monitoring through a Unified Namespace (UNS) architecture.

## Core Architecture

### Event-Driven Architecture (uns-biobank)
```python
# Domain-driven design with clear separation
unsbiobank/
├── domain/           # Events, commands, models, business logic
├── service_layer/    # Handlers, message bus, unit of work
├── adapters/         # External integrations (MQTT, WebSocket, Biobank API)
└── entrypoints/      # Flask app, MQTT consumer
```

**Key Pattern**: Event-driven command/query separation using `messagebus.MessageBus` with dependency injection via `bootstrap.py`.

### MQTT Sparkplug B Integration
- **MqttSpbEntityEdgeNodeWithDevices** manages multiple devices through a single MQTT connection
- Devices include Liconic hosts (`TTLSWNPR149153`, `TTLSWNPR149071`) and hardware components (`Interface11`, `Storage11`, etc.)
- Real-time publishing of device status, job queues, and heartbeats via SPB DDATA messages

### FIFO Queue System
```python
# Domain model pattern for job management
class BioBankQueue(JobQueue):
    def _send_job(self):
        if len(self.queue) > 5:  # Throttling mechanism
            return None
        return self.get_job()
```

## Development Workflow

### Environment Setup (Nix + Poetry)
```bash
# 1. Enter Nix development environment
nix develop

# 2. Install Python dependencies
cd uns-biobank && poetry install

# 3. Run application
poetry run python -m unsbiobank.entrypoints.flask_app

# 4. Run tests
poetry run pytest tests/unit/test_events.py
```

### Testing Patterns
- **Unit tests**: Domain logic testing with mocks (`tests/unit/`)
- **Integration tests**: Flask app, MQTT, and biobank API testing (`tests/integration/`)
- **Fixtures**: Predefined XML/JSON test data in `tests/fixtures/`
- **Pytest markers**: `@pytest.mark.integration`, `@pytest.mark.slow`

### Configuration Management
```python
# service_layer/config.py pattern
conf = config.create_config("config.json")
# Environment-specific MQTT settings (dev/prod topics)
```

## Critical Integration Patterns

### Message Flow
1. **UNS → MQTT Consumer** (`mqtt_eventconsumer.py`) receives SPB commands
2. **Event parsing** converts SPB payloads to domain events (`ImportRequest`, `ExportRequest`, `PickRequest`)
3. **Message bus** routes events to appropriate handlers (`service_layer/handlers.py`)
4. **Command queuing** via `BioBankQueue` for ordered execution
5. **WebSocket API** communicates with Liconic biobank servers
6. **Status publishing** back to UNS via SPB DDATA messages

### Device Status Management
```python
# Real devices mapped to SPB entities
devices = ["TTLSWNPR149153", "TTLSWNPR149071", "Interface11", "Storage11", 
          "TubePicker11", "Lift", etc.]
# Each device publishes: init, busy, ready, error, door, disabled status
```

### Data Type Conventions
- **Plates**: Use `Plate` dataclass with barcode (`RckBCR`) and position metadata
- **Tubes**: `Tube` objects with position (`PX`, `PY`, `PYA`) and volume (`PTV`)
- **Commands**: Timestamped with `util.nearest_second()` and user attribution

## Biobank-Specific Knowledge

### Plate Types & Command Mapping
```python
def platetype_to_cmd(self):
    if '1.9' in self.plttype: return 2    # 1.9ml tubes
    elif '.5' in self.plttype: return 1   # 0.5ml tubes  
    else: return 3                        # Default
```

### Environment Context
- **Development**: `development=True` subscribes to `/dev` MQTT topics
- **Production**: Production topics without `/dev` prefix
- **Ignition UNS**: Login at `tarpmpduns04d:9088` for monitoring

### WebSocket Integration
- **BiobankWebSocket_1/2**: Async actors managing Liconic server connections
- **XML ↔ JSON conversion**: Liconic responses converted for UNS consumption
- **Job status tracking**: Real-time updates on import/export/pick operations

## Key Files to Understand

- `bootstrap.py` - Dependency injection and actor system initialization
- `mqtt_eventconsumer.py` - SPB message handling and device management
- `handlers.py` - Event/command processing logic
- `model.py` - Business logic and queue management
- `flask_app.py` - Web interface and manual testing endpoints

## Development Guidelines

### DO NOT EDIT
- **mqtt-spb-wrapper module** - Only suggest enhancements, don't modify directly
- Focus development on `uns-biobank/` components

### Key Patterns to Follow
- Use domain events for all state changes
- Maintain message bus pattern for loose coupling
- Test with provided fixtures and mock WebSocket connections
- Follow dataclass patterns for domain objects
- Use loguru for structured logging throughout

### Common Commands
```bash
# View logs in browser
curl localhost:5000/logs

# Test import/export operations  
curl localhost:5000/import
curl localhost:5000/export

# Monitor MQTT topics
# Check Ignition UNS dashboard for real-time status
``` 