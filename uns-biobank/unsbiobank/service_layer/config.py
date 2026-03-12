import os
import re
import json
import sys
from loguru import logger
from icecream import ic

def mergedicts(dict1, dict2):
    for k in set(dict1.keys()).union(dict2.keys()):
        if k in dict1 and k in dict2:
            if isinstance(dict1[k], dict) and isinstance(dict2[k], dict):
                yield (k, dict(mergedicts(dict1[k], dict2[k])))
            else:
                # If one of the values is not a dict, you can't continue merging it.                # Value from second dict overrides one in first and we move on.
                yield (k, dict2[k])
                # Alternatively, replace this with exception raiser to alert you of value conflicts
        elif k in dict1:
            yield (k, dict1[k])
        else:
            yield (k, dict2[k])

configfile = {
    
    "common": {},
    "test": {
        "env": "test",
        "mqtt_server_type": "mosquitto",
        "mqtt_redis": {
            "hostname": "tarpmpduns04d",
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
    "local": {
        "env": "local",
        "mqtt_server_type": "hivemq",
        "mqtt_redis": {
            "hostname": "tarpmpduns04d.regeneron.regn.com",
            "username": None,
            "password": None,
            "port": 1883,
            "group_name": "biobanktest", #
            "edge_node": "unsbiobank",
            "device": "LiconicAPI",
            "timeout": 60
        },
        "liconicapi1": {
            "hostname": "TTLSWNPR149153.regeneron.regn.com",
            "password": "",
            "port": 8080
        },
        "liconicapi2": {
            "hostname": "TTLSWNPR149071.regeneron.regn.com", #need to find out second Liconic server name to replace here..
            "password": "",
            "port": 8080
        }
    },
    "dev": {
        "env": "dev",
        "mqtt_server_type": "hivemq",
        "mqtt_redis": {
            "hostname": "tarpmpduns04d.regeneron.regn.com",
            "username": None,
            "password": None,
            "port": 1883,
            "group_name": "biobank", #
            "edge_node": "unsbiobank",
            "device": "LiconicAPI",
            "timeout": 60
        },
        "liconicapi1": {
            "hostname": "TTLSWNPR149153.regeneron.regn.com",
            "password": "",
            "port": 8080
        },
        "liconicapi2": {
            "hostname": "TTLSWNPR149071.regeneron.regn.com", 
            "password": "",
            "port": 8080
        }
    },
    "prod": {
        "env": "prod",
        "mqtt_server_type": "hivemq",
        "mqtt_redis": {
            "hostname": "tarpmpduns03p.regeneron.regn.com",
            "username": None,
            "password": None,
            "port": 1883,
            "group_name": "biobank1",
            "edge_node": "unsbiobank",
            "device": "LiconicAPI",
            "timeout": 60
        },
        "liconicapi1": {
            "hostname": "TTLSWNPR149153.regeneron.regn.com", #TODO: change to new host in floor 1
            "password": "",
            "port": 8080
        },
        "liconicapi2": {
            "hostname": "TTLSWNPR149071.regeneron.regn.com", #TODO: change to new host in floor 2
            "password": "",
            "port": 8080
        }
  }
    
    
}

def create_config(test=False, admin = False):

    if "pytest" in sys.modules:
      mode = "test"
    elif os.getenv("FLASK_ENV")=="development":
      mode = "dev"
    #NOTE: manually setting env to local will give same db as dev
    # difference is where we place flask static storage for reports
    elif os.getenv("FLASK_ENV")=="local":
      mode = "local"
    else:
      mode = "prod"

    logger.info(f"""Config file loaded in {mode} mode.""")

    #dev = os.getenv("FLASK_ENV") == "development"
    #suffix = "dev" if "pytest" not in sys.modules else "test"
    # dev = os.getenv("FLASK_ENV") == "development"
    # suffix = "dev" if "pytest" not in sys.modules else "test"
    #d = dict(mergedicts(configfile["common"], configfile[mode])) #no common existent for now
    d = dict(configfile[mode])
    return d