import os
import re
import json
import sys
from loguru import logger
from icecream import ic


configfile = {
    "test": {
        "env": "test",
        "mqtt_server_type": "mosquitto",
        "mqtt_redis": {
            "hostname": "tarpmpdapp03d",
            "username": None,
            "password": None,
            "port": 1883,
            "group_name": "biobank",
            "edge_node": "unsbiobank",
            "device": "LiconicAPI",
            "timeout": 60
        },
        "liconicapi1": {
            "hostname": "TTLSWNPR149153",
            "password": "",
            "port": 8080
        },
        "liconicapi2": {
            "hostname": "TTLSWNPR149071", #need to find out second Liconic server name to replace here..
            "password": "",
            "port": 8080
        }
  },
  "dev": {
        "env": "dev",
        "mqtt_server_type": "mosquitto",
        "mqtt_redis": {
            "hostname": "tarpmpdapp03d",
            "username": None,
            "password": None,
            "port": 1883,
            "group_name": "biobank2", #
            "edge_node": "unsbiobank",
            "device": "LiconicAPI",
            "timeout": 60
        },
        "liconicapi1": {
            "hostname": "TTLSWNPR149153",
            "password": "",
            "port": 8080
        },
        "liconicapi2": {
            "hostname": "TTLSWNPR149071", #need to find out second Liconic server name to replace here..
            "password": "",
            "port": 8080
        }
  },
  "prod": {
        "env": "prod",
        "mqtt_server_type": "hivemq",
        "mqtt_redis": {
            "hostname": "tarpmpdapp03d",
            "password": "",
            "port": 1883,
            "group_name": "biobank",
            "edge_node": "unsbiobank",
            "device": "LiconicAPI",
            "timeout": 60
        },
        "liconicapi1": {
            "hostname": "TTLSWNPR149153",
            "password": "",
            "port": 8080
        },
        "liconicapi2": {
            "hostname": "TTLSWNPR149071",
            "password": "",
            "port": 8080
        }
  }
    
    
}