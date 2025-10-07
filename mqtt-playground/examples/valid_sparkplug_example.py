#!/usr/bin/env python3
"""
Valid Sparkplug B Example
This script demonstrates proper usage of the mqtt-spb-wrapper library
to create valid Sparkplug B messages.
"""

import sys
import os
import time
import json
from datetime import datetime

# Add the mqtt-spb-wrapper to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'mqtt-spb-wrapper', 'src'))

from mqtt_spb_wrapper import MqttSpbEntityEdgeNode

def main():
    print("🟢 Starting Valid Sparkplug B Example")
    
    # Configuration
    config = {
        "MQTT_BROKER_HOST": "localhost",
        "MQTT_BROKER_PORT": 1883,
        "GROUP_ID": "TestGroup",
        "EDGE_NODE_ID": "ValidEdgeNode",
        "DEVICE_ID": "TestDevice"
    }
    
    print(f"Connecting to MQTT broker at {config['MQTT_BROKER_HOST']}:{config['MQTT_BROKER_PORT']}")
    
    # Create Edge Node
    edge_node = MqttSpbEntityEdgeNode(
        group_id=config["GROUP_ID"],
        edge_node_id=config["EDGE_NODE_ID"],
        debug=True
    )
    
    # Configure MQTT connection
    edge_node.set_mqtt_broker_data(
        config["MQTT_BROKER_HOST"],
        config["MQTT_BROKER_PORT"]
    )
    
    # Add some test metrics to the edge node
    edge_node.data.add_metric("Temperature", 25.5, "Celsius")
    edge_node.data.add_metric("Pressure", 1013.25, "hPa") 
    edge_node.data.add_metric("Humidity", 65.0, "%")
    edge_node.data.add_metric("Status", "Online", "String")
    edge_node.data.add_metric("Uptime", int(time.time()), "Unix Timestamp")
    
    # Connect to broker
    print("Connecting to MQTT broker...")
    edge_node.connect()
    
    # Wait for connection
    time.sleep(2)
    
    # Publish NBIRTH (Node Birth) message - this should be valid
    print("📤 Publishing NBIRTH message (should be VALID)")
    edge_node.publish_birth()
    
    time.sleep(1)
    
    # Publish NDATA messages with updated values
    for i in range(5):
        print(f"📤 Publishing NDATA message #{i+1} (should be VALID)")
        
        # Update some metrics
        edge_node.data.set_value("Temperature", 25.5 + (i * 0.1))
        edge_node.data.set_value("Pressure", 1013.25 + (i * 0.5))
        edge_node.data.set_value("Uptime", int(time.time()))
        
        # Publish data
        edge_node.publish_data()
        time.sleep(2)
    
    # Add a device
    print("📤 Adding device and publishing DBIRTH (should be VALID)")
    device = edge_node.create_device_entity(config["DEVICE_ID"])
    
    # Add device metrics
    device.data.add_metric("DeviceTemp", 22.1, "Celsius")
    device.data.add_metric("DeviceStatus", True, "Boolean")
    device.data.add_metric("DeviceModel", "TestSensor-v1.0", "String")
    
    # Publish device birth
    device.publish_birth()
    
    time.sleep(1)
    
    # Publish device data
    for i in range(3):
        print(f"📤 Publishing DDATA message #{i+1} (should be VALID)")
        
        device.data.set_value("DeviceTemp", 22.1 + (i * 0.2))
        device.data.set_value("DeviceStatus", i % 2 == 0)
        
        device.publish_data()
        time.sleep(2)
    
    # Publish device death
    print("📤 Publishing DDEATH message (should be VALID)")
    device.publish_death()
    
    time.sleep(1)
    
    # Publish node death
    print("📤 Publishing NDEATH message (should be VALID)")
    edge_node.publish_death()
    
    time.sleep(1)
    
    # Disconnect
    print("Disconnecting...")
    edge_node.disconnect()
    
    print("✅ Valid Sparkplug B Example completed successfully!")

if __name__ == "__main__":
    main()