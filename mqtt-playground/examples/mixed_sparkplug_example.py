#!/usr/bin/env python3
"""
Mixed Sparkplug B Example
This script generates a mix of valid and invalid messages to provide
a comprehensive test of the SCADA monitoring system.
"""

import sys
import os
import time
import json
import threading
import paho.mqtt.client as mqtt
from datetime import datetime

# Add the mqtt-spb-wrapper to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'mqtt-spb-wrapper', 'src'))

try:
    from mqtt_spb_wrapper import MqttSpbEntityEdgeNode
    SPB_WRAPPER_AVAILABLE = True
except ImportError:
    print("⚠️ mqtt-spb-wrapper not available, using manual MQTT client only")
    SPB_WRAPPER_AVAILABLE = False

class MixedSparkplugTester:
    def __init__(self):
        self.config = {
            "MQTT_BROKER_HOST": "localhost",
            "MQTT_BROKER_PORT": 1883,
            "GROUP_ID": "MixedTestGroup",
            "VALID_EDGE_NODE_ID": "ValidNode",
            "INVALID_EDGE_NODE_ID": "InvalidNode"
        }
        
        self.mqtt_client = mqtt.Client()
        self.running = True
        
    def setup_mqtt(self):
        """Setup basic MQTT client for invalid messages"""
        self.mqtt_client.connect(
            self.config["MQTT_BROKER_HOST"], 
            self.config["MQTT_BROKER_PORT"], 
            60
        )
        self.mqtt_client.loop_start()
        
    def send_valid_messages(self):
        """Send valid Sparkplug B messages using the wrapper library"""
        if not SPB_WRAPPER_AVAILABLE:
            print("⚠️ Skipping valid messages - mqtt-spb-wrapper not available")
            return
            
        print("🟢 Starting valid message thread...")
        
        try:
            # Create Edge Node
            edge_node = MqttSpbEntityEdgeNode(
                group_id=self.config["GROUP_ID"],
                edge_node_id=self.config["VALID_EDGE_NODE_ID"],
                debug=False
            )
            
            edge_node.set_mqtt_broker_data(
                self.config["MQTT_BROKER_HOST"],
                self.config["MQTT_BROKER_PORT"]
            )
            
            # Add metrics
            edge_node.data.add_metric("Temperature", 25.0, "Celsius")
            edge_node.data.add_metric("Status", "Online", "String")
            edge_node.data.add_metric("Counter", 0, "Int32")
            
            # Connect and publish birth
            edge_node.connect()
            time.sleep(1)
            
            edge_node.publish_birth()
            print("✅ Published valid NBIRTH")
            
            counter = 0
            while self.running:
                # Update metrics
                edge_node.data.set_value("Temperature", 25.0 + (counter % 10))
                edge_node.data.set_value("Counter", counter)
                
                # Publish data
                edge_node.publish_data()
                print(f"✅ Published valid NDATA #{counter}")
                
                counter += 1
                time.sleep(5)
                
        except Exception as e:
            print(f"❌ Error in valid message thread: {e}")
    
    def send_invalid_messages(self):
        """Send various invalid Sparkplug B messages"""
        print("🔴 Starting invalid message thread...")
        
        invalid_patterns = [
            # Pattern 1: Wrong topic structure
            {
                "topic": "spBv1.0/TestGroup/NBIRTH",  # Missing edge node
                "payload": '{"timestamp": %d}',
                "description": "Missing edge node ID"
            },
            # Pattern 2: Invalid message type
            {
                "topic": f"spBv1.0/{self.config['GROUP_ID']}/BADTYPE/{self.config['INVALID_EDGE_NODE_ID']}",
                "payload": '{"timestamp": %d}',
                "description": "Invalid message type"
            },
            # Pattern 3: Empty payload
            {
                "topic": f"spBv1.0/{self.config['GROUP_ID']}/NDATA/{self.config['INVALID_EDGE_NODE_ID']}",
                "payload": "",
                "description": "Empty payload"
            },
            # Pattern 4: Invalid JSON
            {
                "topic": f"spBv1.0/{self.config['GROUP_ID']}/NDATA/{self.config['INVALID_EDGE_NODE_ID']}",
                "payload": "{ invalid json",
                "description": "Invalid JSON"
            },
            # Pattern 5: Wrong namespace
            {
                "topic": f"spAv1.0/{self.config['GROUP_ID']}/NDATA/{self.config['INVALID_EDGE_NODE_ID']}",
                "payload": '{"timestamp": %d}',
                "description": "Wrong namespace"
            }
        ]
        
        pattern_index = 0
        counter = 0
        
        while self.running:
            pattern = invalid_patterns[pattern_index]
            
            # Format payload with current timestamp
            if "%d" in pattern["payload"]:
                payload = pattern["payload"] % int(time.time() * 1000)
            else:
                payload = pattern["payload"]
            
            # Publish invalid message
            self.mqtt_client.publish(pattern["topic"], payload)
            print(f"❌ Published invalid message #{counter}: {pattern['description']}")
            
            # Move to next pattern
            pattern_index = (pattern_index + 1) % len(invalid_patterns)
            counter += 1
            
            time.sleep(7)  # Different interval than valid messages
    
    def send_warning_messages(self):
        """Send messages that are valid but should generate warnings"""
        print("⚠️ Starting warning message thread...")
        
        counter = 0
        
        while self.running:
            # BIRTH message without sequence number
            warning_payload = {
                "timestamp": int(time.time() * 1000),
                "metrics": [
                    {"name": "TestMetric", "value": counter, "type": "Int32"}
                ]
                # Missing "seq" field - should generate warning
            }
            
            topic = f"spBv1.0/{self.config['GROUP_ID']}/NBIRTH/WarningNode{counter % 3}"
            
            self.mqtt_client.publish(topic, json.dumps(warning_payload))
            print(f"⚠️ Published warning message #{counter}: BIRTH without sequence")
            
            counter += 1
            time.sleep(10)
    
    def run(self):
        """Run the mixed test scenario"""
        print("🚀 Starting Mixed Sparkplug B Test Scenario")
        print(f"Broker: {self.config['MQTT_BROKER_HOST']}:{self.config['MQTT_BROKER_PORT']}")
        print("This will generate a mix of valid, invalid, and warning messages...")
        print("Press Ctrl+C to stop")
        
        # Setup MQTT
        self.setup_mqtt()
        time.sleep(1)
        
        # Start threads
        threads = []
        
        if SPB_WRAPPER_AVAILABLE:
            valid_thread = threading.Thread(target=self.send_valid_messages)
            valid_thread.daemon = True
            threads.append(valid_thread)
            valid_thread.start()
        
        invalid_thread = threading.Thread(target=self.send_invalid_messages)
        invalid_thread.daemon = True
        threads.append(invalid_thread)
        invalid_thread.start()
        
        warning_thread = threading.Thread(target=self.send_warning_messages)
        warning_thread.daemon = True
        threads.append(warning_thread)
        warning_thread.start()
        
        try:
            # Keep main thread alive
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n🛑 Stopping test scenario...")
            self.running = False
            
            # Wait for threads to finish
            for thread in threads:
                thread.join(timeout=2)
            
            # Cleanup
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()
            
            print("✅ Mixed test scenario stopped")

def main():
    tester = MixedSparkplugTester()
    tester.run()

if __name__ == "__main__":
    main()