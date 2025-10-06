# MQTT Sparkplug B Wrapper - Usage Guide

This guide covers how to use the enhanced mqtt-spb-wrapper fork, particularly the `MqttSpbEntityEdgeNodeWithDevices` class for managing multiple devices through a single edge node.

## Table of Contents

- [Basic Concepts](#basic-concepts)
- [Standard Single Device Usage](#standard-single-device-usage)
- [Enhanced Multi-Device Usage](#enhanced-multi-device-usage)
- [Message Publishing Patterns](#message-publishing-patterns)
- [Complete Example](#complete-example)
- [Best Practices](#best-practices)

## Basic Concepts

### Sparkplug B Entity Types

- **Edge Node (EoN)**: Primary gateway that manages devices
- **Device (EoND)**: Individual devices connected through an edge node
- **SCADA**: Supervisory control system that monitors/controls entities
- **Application**: Software applications that participate in the network

### Message Types

- **BIRTH**: Initial message declaring entity presence and current state
- **DATA**: Regular telemetry/data updates
- **DEATH**: Message indicating entity disconnection
- **CMD**: Command messages sent to entities

## Standard Single Device Usage

### 1. Create and Configure Device

```python
from mqtt_spb_wrapper import MqttSpbEntityDevice, MetricDataType

# Create device entity
device = MqttSpbEntityDevice(
    spb_domain_name="MyDomain",
    spb_eon_name="EdgeNode01", 
    spb_eon_device_name="Device01",
    retain_birth=True,
    debug_enabled=True
)

# Set up data metrics with initial values
device.data.set_value("temperature", 25.0)
device.data.set_value("pressure", 1013.25)
device.data.set_value("status", "online")

# Set up attributes (metadata)
device.attributes.set_value("description", "Temperature/Pressure Sensor")
device.attributes.set_value("location", "Building A, Room 101")
device.attributes.set_value("version", "1.0.0")

# Set up commands (if device accepts commands)
device.commands.set_value("reset", False)
device.commands.set_value("calibrate", False)
```

### 2. Connect and Publish Birth

```python
# Connect to MQTT broker
connected = device.connect(
    host="mqtt.example.com",
    port=1883,
    user="username",
    password="password"
)

if connected:
    # Publish birth message (announces device with all current data/attributes)
    device.publish_birth()
    print("Device birth published successfully")
else:
    print("Failed to connect to MQTT broker")
```

### 3. Update and Publish Data

```python
import time

# Main application loop
for i in range(10):
    # Update metric values
    device.data.set_value("temperature", 25.0 + i * 0.5)
    device.data.set_value("pressure", 1013.25 + i * 0.1)
    
    # Publish only changed data (efficient)
    device.publish_data()
    
    time.sleep(5)

# Graceful disconnect (triggers DEATH message)
device.disconnect()
```

## Enhanced Multi-Device Usage

### 1. Create Edge Node with Multiple Devices

```python
from mqtt_spb_wrapper import (MqttSpbEntityEdgeNodeWithDevices, 
                              MqttSpbEntityDevice, MetricDataType)

# Create the enhanced edge node
edge_node = MqttSpbEntityEdgeNodeWithDevices(
    spb_group_name="BioLab",
    spb_eon_name="LabEdge01",
    debug_info=True,
    include_spb_rebirth=True
)

# Configure edge node level data/commands
edge_node.data.set_value("edge_status", "active")
edge_node.data.set_value("device_count", 0)
edge_node.commands.set_value("STXRequest", "{}", spb_data_type=MetricDataType.String)
edge_node.commands.set_value("Node Control/Rebirth", False)
```

### 2. Create and Add Multiple Devices

```python
# Define devices to create
devices_config = [
    {"name": "TempSensor01", "type": "temperature"},
    {"name": "PressureSensor01", "type": "pressure"}, 
    {"name": "FlowMeter01", "type": "flow"},
    {"name": "Storage11", "type": "storage"},
    {"name": "Interface11", "type": "interface"}
]

devices = {}

for config in devices_config:
    device_name = config["name"]
    device_type = config["type"]
    
    # Create device
    device = MqttSpbEntityDevice(
        spb_domain_name="BioLab",
        spb_eon_name="LabEdge01", 
        spb_eon_device_name=device_name,
        debug_enabled=False
    )
    
    # Configure device based on type
    if device_type == "temperature":
        device.data.set_value("temperature", 20.0)
        device.data.set_value("humidity", 45.0)
        device.data.set_value("status", "online")
        
    elif device_type == "storage":
        device.data.set_value("init", 0)
        device.data.set_value("busy", 0) 
        device.data.set_value("ready", 1)
        device.data.set_value("error", 0)
        device.data.set_value("door", 0)
        device.data.set_value("disabled", 0)
        
    elif device_type == "interface":
        device.data.set_value("queue_length", 0)
        device.data.set_value("current_job", "none")
        device.data.set_value("last_completed", "none")
    
    # Add device attributes
    device.attributes.set_value("device_type", device_type)
    device.attributes.set_value("location", f"Lab Station {device_name[-2:]}")
    
    # Add device to edge node
    edge_node.add_device(device)
    devices[device_name] = device

# Update edge node device count
edge_node.data.set_value("device_count", len(devices))
```

### 3. Connect and Publish All Births

```python
# Connect edge node (this connects all devices through shared connection)
connected = edge_node.connect(
    host="mqtt.biolab.com",
    port=1883,
    user="biolab_user",
    password="biolab_pass",
    timeout=60
)

if connected:
    print("Edge node and all devices connected successfully")
    
    # Publish birth messages for edge node AND all devices
    edge_node.publish_all_births()
    print("All birth messages published")
    
    # Wait a moment for birth messages to be processed
    time.sleep(1)
else:
    print("Failed to connect to MQTT broker")
    exit(1)
```

## Message Publishing Patterns

### Birth Messages

Birth messages should be published:
- Immediately after connection establishment
- When recovering from connection loss
- When explicitly commanded (via rebirth command)

```python
# Publish births for all entities
edge_node.publish_all_births()

# Or publish individual births (if needed)
edge_node.edgenode.publish_birth()  # Edge node only
devices["TempSensor01"].publish_birth()  # Single device
```

### Data Updates

```python
# Update individual device data
devices["TempSensor01"].data.set_value("temperature", 23.5)
devices["TempSensor01"].publish_data()

# Update multiple devices
for device_name, device in devices.items():
    if "Sensor" in device_name:
        # Update sensor readings
        device.data.set_value("timestamp", int(time.time()))
        device.publish_data()

# Update edge node data
edge_node.data.set_value("edge_status", "processing")
edge_node.edgenode.publish_data()
```

### Command Handling

```python
# Set up command callbacks
def handle_device_command(cmd_payload):
    print(f"Device received command: {cmd_payload}")

def handle_rebirth_command(rebirth_value):
    if rebirth_value:
        print("Rebirth command received - republishing births")
        edge_node.publish_all_births()

# Assign callbacks
for device in devices.values():
    device.on_command = handle_device_command

edge_node.commands.set_callback("Node Control/Rebirth", handle_rebirth_command)
```

## Complete Example

```python
#!/usr/bin/env python3
import time
import json
from mqtt_spb_wrapper import (MqttSpbEntityEdgeNodeWithDevices, 
                              MqttSpbEntityDevice, MetricDataType)

def main():
    # Configuration
    MQTT_HOST = "mqtt.example.com"
    MQTT_PORT = 1883
    MQTT_USER = "user"
    MQTT_PASS = "pass"
    
    # Create edge node
    edge_node = MqttSpbEntityEdgeNodeWithDevices(
        spb_group_name="Production",
        spb_eon_name="Line01",
        debug_info=True
    )
    
    # Configure edge node
    edge_node.data.set_value("line_status", "initializing")
    edge_node.commands.set_value("line_control", "{}")
    
    # Create devices
    sensor = MqttSpbEntityDevice("Production", "Line01", "TempSensor", debug_enabled=False)
    sensor.data.set_value("temperature", 20.0)
    sensor.data.set_value("status", "ok")
    
    actuator = MqttSpbEntityDevice("Production", "Line01", "Valve01", debug_enabled=False) 
    actuator.data.set_value("position", 0)
    actuator.data.set_value("status", "closed")
    actuator.commands.set_value("set_position", 0)
    
    # Add devices to edge node
    edge_node.add_device(sensor)
    edge_node.add_device(actuator)
    
    # Connect
    if not edge_node.connect(host=MQTT_HOST, port=MQTT_PORT, user=MQTT_USER, password=MQTT_PASS):
        print("Failed to connect")
        return
    
    # Publish all births
    edge_node.publish_all_births()
    edge_node.data.set_value("line_status", "running")
    edge_node.edgenode.publish_data()
    
    # Main loop
    try:
        for i in range(100):
            # Update sensor data
            sensor.data.set_value("temperature", 20.0 + (i % 10))
            sensor.publish_data()
            
            # Update actuator occasionally
            if i % 10 == 0:
                new_position = (i // 10) % 4 * 25  # 0, 25, 50, 75, 0...
                actuator.data.set_value("position", new_position)
                actuator.publish_data()
            
            time.sleep(2)
            
    except KeyboardInterrupt:
        print("Shutting down...")
    
    finally:
        # Graceful disconnect
        edge_node.disconnect()

if __name__ == "__main__":
    main()
```

## Best Practices

### 1. Birth Message Strategy
- Always publish birth messages immediately after connection
- Include all current data values in birth messages
- Use birth messages to recover from connection loss

### 2. Data Publishing
- Only publish data when values actually change
- Use appropriate data types (`MetricDataType`)
- Include timestamps for time-sensitive data

### 3. Connection Management
- Use connection timeouts to handle network issues
- Implement retry logic for failed connections
- Set up proper disconnect handling

### 4. Device Organization
- Group related devices under the same edge node
- Use meaningful naming conventions
- Set appropriate debug levels (edge node: True, devices: False)

### 5. Error Handling
- Always check connection status before publishing
- Implement command callbacks for remote control
- Use graceful disconnect to send proper DEATH messages

### 6. Performance
- Prefer `MqttSpbEntityEdgeNodeWithDevices` for multiple devices
- Batch related updates when possible
- Monitor connection status and implement reconnection logic

This usage pattern ensures proper Sparkplug B compliance while taking advantage of the enhanced multi-device architecture provided by this fork.