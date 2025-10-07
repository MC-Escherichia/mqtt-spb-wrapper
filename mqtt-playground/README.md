# MQTT Playground - Sparkplug B Testing Environment

A comprehensive testing environment for validating MQTT Sparkplug B implementations using the `mqtt-spb-wrapper` library. This playground provides a Mosquitto MQTT broker and a real-time SCADA monitoring system that validates message compliance with the Sparkplug B specification.

## 🏗️ Architecture

```
mqtt-playground/
├── docker-compose.yml          # Orchestrates all services
├── broker/                     # Mosquitto MQTT broker configuration
│   ├── mosquitto.conf         # Broker configuration
│   ├── data/                  # Persistent data storage
│   └── logs/                  # Broker logs

├── examples/                  # Test scripts and examples
│   ├── valid_sparkplug_example.py      # Valid message examples
│   ├── invalid_sparkplug_example.py    # Invalid message examples
│   └── mixed_sparkplug_example.py      # Continuous mixed testing
├── start.sh                   # Quick start script
└── README.md                  # This documentation
```

## 🚀 Quick Start

### Prerequisites

- Docker and Docker Compose
- Python 3.7+ with `paho-mqtt` library
- Access to the `mqtt-spb-wrapper` library (in parent directory)

### 1. Start the Environment

```bash
cd mqtt-playground
./start.sh
```


This will:
- Start the Mosquitto MQTT broker on port 1883
- Display usage instructions


### 2. Monitor MQTT Messages

Use your preferred MQTT viewer app (such as MQTT Explorer, MQTT.fx, or similar) to connect to:
- **localhost:1883** (MQTT)
- **ws://localhost:9001** (WebSocket, if supported)

You can observe all published messages and topics in real time.

### 3. Run Test Scripts

#### Valid Messages Test
```bash
python3 examples/valid_sparkplug_example.py
```
Generates proper Sparkplug B messages using the mqtt-spb-wrapper library.

#### Invalid Messages Test
```bash
python3 examples/invalid_sparkplug_example.py
```
Generates various spec violations to test monitoring capabilities.

#### Continuous Mixed Test
```bash
python3 examples/mixed_sparkplug_example.py
```
Runs continuously, generating a mix of valid, invalid, and warning messages.


## 📊 Message Validation

You can use your MQTT viewer app to inspect:
- **Topic structure** (should follow Sparkplug B spec)
- **Payload format** (JSON or binary)
- **Required fields** (timestamp, sequence number for BIRTH)
- **Message types** (NBIRTH, NDEATH, DBIRTH, DDEATH, NDATA, DDATA, NCMD, DCMD)

Refer to the Sparkplug B specification for details on valid topics and payloads.

## 🧪 Test Examples Explained

### Valid Example (`valid_sparkplug_example.py`)

Demonstrates proper Sparkplug B implementation:

```python
# Creates edge node with proper configuration
edge_node = MqttSpbEntityEdgeNode(
    group_id="TestGroup",
    edge_node_id="ValidEdgeNode"
)

# Publishes in correct sequence:
# 1. NBIRTH - Node birth certificate
# 2. NDATA - Node data updates  
# 3. DBIRTH - Device birth certificate
# 4. DDATA - Device data updates
# 5. DDEATH - Device death certificate
# 6. NDEATH - Node death certificate
```

**Expected Results:** All messages show as 🟢 Valid in the monitor.

### Invalid Example (`invalid_sparkplug_example.py`)

Tests various specification violations:

1. **Missing topic parts**: `spBv1.0/TestGroup/NBIRTH` (missing edge node)
2. **Invalid message types**: `spBv1.0/TestGroup/INVALID_TYPE/EdgeNode`
3. **Wrong topic structure**: DBIRTH without device ID
4. **Incorrect namespace**: `spAv1.0/...` instead of `spBv1.0/...`
5. **Empty payloads**
6. **Invalid JSON format**
7. **Missing sequence numbers**

**Expected Results:** Messages show as 🔴 Invalid or ⚠️ Warning in the monitor.

### Mixed Example (`mixed_sparkplug_example.py`)

Continuous testing scenario that generates:
- Valid messages every 5 seconds
- Invalid messages every 7 seconds  
- Warning messages every 10 seconds

**Expected Results:** Real-time stream showing all three validation states.

## 🔧 Configuration

### MQTT Broker Settings

Edit `broker/mosquitto.conf` to modify:
- **Port configuration**: Default 1883 (MQTT), 9001 (WebSocket)
- **Authentication**: Currently disabled for testing
- **Logging levels**: Configurable log detail
- **Message size limits**: Unlimited for testing
- **Persistence**: Enabled with data retention

### SCADA Monitor Settings

Environment variables in `docker-compose.yml`:
- `MQTT_BROKER_URL`: MQTT broker connection string
- `PORT`: Web interface port (default: 3000)

### Example Script Configuration

All example scripts support configuration via variables at the top:
```python
config = {
    "MQTT_BROKER_HOST": "localhost",  # Broker hostname
    "MQTT_BROKER_PORT": 1883,         # Broker port
    "GROUP_ID": "TestGroup",          # Sparkplug group ID
    "EDGE_NODE_ID": "EdgeNode"        # Edge node identifier
}
```

## 🐛 Troubleshooting

### Common Issues

#### 1. Docker Services Won't Start
```bash
# Check Docker is running
docker info

# Check port availability
netstat -an | grep :1883
netstat -an | grep :3000

# View logs
docker-compose logs mosquitto
docker-compose logs scada-monitor
```

#### 2. SCADA Monitor Shows "Disconnected"
- Verify Mosquitto broker is running: `docker-compose ps`
- Check broker logs: `docker-compose logs mosquitto`
- Ensure network connectivity between containers

#### 3. Python Scripts Can't Connect
```bash
# Test broker connectivity
mosquitto_pub -h localhost -p 1883 -t test -m "hello"

# Check if mqtt-spb-wrapper is accessible
python3 -c "import sys; sys.path.insert(0, '../mqtt-spb-wrapper/src'); import mqtt_spb_wrapper"
```

#### 4. No Messages in SCADA Monitor
- Verify scripts are running without errors
- Check the browser console for JavaScript errors
- Ensure WebSocket connection is established (check browser dev tools)

### Log Locations

- **Mosquitto logs**: `broker/logs/mosquitto.log`
- **SCADA monitor logs**: `docker-compose logs scada-monitor`
- **Browser console**: F12 → Console tab

## 🔍 Advanced Usage

### Custom Test Scripts

Create your own test scripts by following these patterns:

```python
# For valid messages - use mqtt-spb-wrapper
from mqtt_spb_wrapper import MqttSpbEntityEdgeNode

# For invalid/custom messages - use paho-mqtt directly
import paho.mqtt.client as mqtt
client = mqtt.Client()
client.connect("localhost", 1883, 60)
client.publish("custom/topic", "payload")
```

### Integration with Existing Projects

The playground can be used to test existing Sparkplug B implementations:

1. **Point your application** to `localhost:1883`
2. **Monitor validation** in the web interface
3. **Identify compliance issues** and fix them
4. **Validate fixes** with continuous monitoring

### Performance Testing

For load testing:
```bash
# Run multiple mixed test instances
for i in {1..5}; do
    python3 examples/mixed_sparkplug_example.py &
done
```

Monitor the SCADA interface to see how it handles high message volumes.

## 📚 Sparkplug B Reference

### Valid Message Types

| Type | Description | Topic Pattern |
|------|-------------|---------------|
| NBIRTH | Node Birth Certificate | `spBv1.0/{group}/NBIRTH/{edgeNode}` |
| NDEATH | Node Death Certificate | `spBv1.0/{group}/NDEATH/{edgeNode}` |
| NDATA | Node Data | `spBv1.0/{group}/NDATA/{edgeNode}` |
| NCMD | Node Command | `spBv1.0/{group}/NCMD/{edgeNode}` |
| DBIRTH | Device Birth Certificate | `spBv1.0/{group}/DBIRTH/{edgeNode}/{device}` |
| DDEATH | Device Death Certificate | `spBv1.0/{group}/DDEATH/{edgeNode}/{device}` |
| DDATA | Device Data | `spBv1.0/{group}/DDATA/{edgeNode}/{device}` |
| DCMD | Device Command | `spBv1.0/{group}/DCMD/{edgeNode}/{device}` |
| STATE | Host Application State | `STATE/{hostId}` |

### Required Payload Fields

- **All messages**: `timestamp` (Unix timestamp in milliseconds)
- **BIRTH messages**: `seq` (sequence number)
- **Data messages**: `metrics` array (for data payloads)

## 🛑 Stopping the Environment

```bash
# Stop all services
docker-compose down

# Stop and remove volumes (clears all data)
docker-compose down -v

# Stop individual services
docker-compose stop mosquitto
docker-compose stop scada-monitor
```

## 📖 Additional Resources

- [Sparkplug B Specification](https://www.eclipse.org/tahu/spec/sparkplug_spec.pdf)
- [mqtt-spb-wrapper Documentation](../mqtt-spb-wrapper/README.md)
- [Eclipse Mosquitto Documentation](https://mosquitto.org/documentation/)
- [Paho MQTT Python Client](https://github.com/eclipse/paho.mqtt.python)

## 🤝 Contributing

To extend the playground:

1. **Add new test scenarios** in the `examples/` directory
2. **Enhance SCADA validation** in `scada/server.js`
3. **Improve web interface** in `scada/public/`
4. **Update documentation** as needed

The playground is designed to be easily extensible for testing various Sparkplug B scenarios and edge cases.