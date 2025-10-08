#!/bin/bash

# Make all Python scripts executable
chmod +x /home/matt/code/uns-biobank/mqtt-playground/examples/*.py

echo "🚀 MQTT Playground - Quick Start Script"
echo "======================================"
echo

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker is not running. Please start Docker first."
    exit 1
fi

echo "🐳 Starting MQTT Playground environment..."
echo

# Navigate to the mqtt-playground directory
cd "$(dirname "$0")"



# Start the Docker Compose environment
echo "Starting Mosquitto broker..."
COMPOSE_BAKE=true docker-compose up -d

echo
echo "⏳ Waiting for services to start..."
sleep 5

echo
echo "🎯 Services should now be running:"
echo "  📡 MQTT Broker (Mosquitto): localhost:1883"
echo "   WebSocket MQTT: localhost:9001"
echo

echo "🧪 Available test scripts:"
echo "  ./examples/valid_sparkplug_example.py    - Generates valid Sparkplug B messages"
echo "  ./examples/invalid_sparkplug_example.py  - Generates invalid messages for testing"
echo "  ./examples/mixed_sparkplug_example.py    - Continuous mixed valid/invalid messages"
echo

echo "💡 Usage examples:"
echo "  # Run valid example"
echo "  python3 examples/valid_sparkplug_example.py"
echo
echo "  # Run invalid example"  
echo "  python3 examples/invalid_sparkplug_example.py"
echo
echo "  # Run continuous mixed test (Ctrl+C to stop)"
echo "  python3 examples/mixed_sparkplug_example.py"
echo

echo "📋 To monitor messages:"
echo "  Use your preferred MQTT viewer app to connect to localhost:1883 or ws://localhost:9001"
echo "  Run any of the example scripts to generate messages."
echo

echo "🛑 To stop the environment:"
echo "  docker-compose down"
echo

echo "✅ MQTT Playground is ready!"