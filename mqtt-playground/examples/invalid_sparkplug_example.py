#!/usr/bin/env python3
"""
Invalid Sparkplug B Example
This script demonstrates common mistakes and violations of the Sparkplug B specification
to test the SCADA monitoring system's validation capabilities.
"""

import sys
import os
import time
import json
import paho.mqtt.client as mqtt
from datetime import datetime

def main():
    print("🔴 Starting Invalid Sparkplug B Example")
    
    # Configuration
    config = {
        "MQTT_BROKER_HOST": "localhost",
        "MQTT_BROKER_PORT": 1883,
        "GROUP_ID": "TestGroup",
        "EDGE_NODE_ID": "InvalidEdgeNode"
    }
    
    print(f"Connecting to MQTT broker at {config['MQTT_BROKER_HOST']}:{config['MQTT_BROKER_PORT']}")
    
    # Create basic MQTT client
    client = mqtt.Client()
    client.connect(config["MQTT_BROKER_HOST"], config["MQTT_BROKER_PORT"], 60)
    client.loop_start()
    
    time.sleep(1)
    
    print("📤 Publishing messages with various Sparkplug B violations...")
    
    # 1. Invalid topic structure - missing parts
    print("1. Publishing with INVALID topic (missing edge node ID)")
    invalid_topic = "spBv1.0/TestGroup/NBIRTH"  # Missing edge node ID
    client.publish(invalid_topic, json.dumps({"timestamp": int(time.time() * 1000)}))
    time.sleep(1)
    
    # 2. Invalid message type
    print("2. Publishing with INVALID message type")
    invalid_topic = f"spBv1.0/{config['GROUP_ID']}/INVALID_TYPE/{config['EDGE_NODE_ID']}"
    client.publish(invalid_topic, json.dumps({"timestamp": int(time.time() * 1000)}))
    time.sleep(1)
    
    # 3. Wrong topic structure for device message
    print("3. Publishing DBIRTH without device ID (should be INVALID)")
    invalid_topic = f"spBv1.0/{config['GROUP_ID']}/DBIRTH/{config['EDGE_NODE_ID']}"  # Missing device ID
    client.publish(invalid_topic, json.dumps({"timestamp": int(time.time() * 1000)}))
    time.sleep(1)
    
    # 4. Node message with device ID (should be invalid)
    print("4. Publishing NBIRTH with device ID (should be INVALID)")
    invalid_topic = f"spBv1.0/{config['GROUP_ID']}/NBIRTH/{config['EDGE_NODE_ID']}/SomeDevice"
    client.publish(invalid_topic, json.dumps({"timestamp": int(time.time() * 1000)}))
    time.sleep(1)
    
    # 5. Empty payload
    print("5. Publishing message with empty payload (should generate WARNING)")
    valid_topic = f"spBv1.0/{config['GROUP_ID']}/NDATA/{config['EDGE_NODE_ID']}"
    client.publish(valid_topic, "")
    time.sleep(1)
    
    # 6. Invalid JSON payload
    print("6. Publishing message with invalid JSON (should be WARNING/INVALID)")
    client.publish(valid_topic, "{ invalid json content")
    time.sleep(1)
    
    # 7. BIRTH message without sequence number
    print("7. Publishing NBIRTH without sequence number (should generate WARNING)")
    birth_payload_no_seq = {
        "timestamp": int(time.time() * 1000),
        "metrics": [
            {"name": "Temperature", "value": 25.0, "type": "Float"}
        ]
        # Missing "seq" field
    }
    client.publish(f"spBv1.0/{config['GROUP_ID']}/NBIRTH/{config['EDGE_NODE_ID']}", 
                  json.dumps(birth_payload_no_seq))
    time.sleep(1)
    
    # 8. Message with wrong namespace
    print("8. Publishing with wrong namespace (should be INVALID)")
    wrong_namespace_topic = f"spAv1.0/{config['GROUP_ID']}/NDATA/{config['EDGE_NODE_ID']}"
    client.publish(wrong_namespace_topic, json.dumps({"timestamp": int(time.time() * 1000)}))
    time.sleep(1)
    
    # 9. Complete garbage topic
    print("9. Publishing to completely invalid topic")
    client.publish("random/garbage/topic", "some data")
    time.sleep(1)
    
    # 10. Valid topic but with warnings
    print("10. Publishing valid message with potential warnings")
    warning_payload = {
        "timestamp": int(time.time() * 1000),
        # Missing sequence number - should generate warning for BIRTH
        "metrics": []  # Empty metrics array
    }
    client.publish(f"spBv1.0/{config['GROUP_ID']}/NBIRTH/{config['EDGE_NODE_ID']}", 
                  json.dumps(warning_payload))
    time.sleep(1)
    
    # 11. Oversized topic parts (edge case)
    print("11. Publishing with very long identifiers (edge case)")
    long_group = "A" * 100
    long_node = "B" * 100
    long_topic = f"spBv1.0/{long_group}/NDATA/{long_node}"
    client.publish(long_topic, json.dumps({"timestamp": int(time.time() * 1000)}))
    time.sleep(1)
    
    # 12. Binary payload that's not valid protobuf
    print("12. Publishing invalid binary payload")
    client.publish(f"spBv1.0/{config['GROUP_ID']}/NDATA/{config['EDGE_NODE_ID']}", 
                  b'\x00\x01\x02\x03\x04\x05\xFF\xFE\xFD')
    time.sleep(1)
    
    # Disconnect
    print("Disconnecting...")
    client.loop_stop()
    client.disconnect()
    
    print("✅ Invalid Sparkplug B Example completed!")
    print("Check the SCADA monitor to see how these violations were detected.")

if __name__ == "__main__":
    main()