# UNS-Biobank API Wrapper

## Purpose

1. To perform as an API Wrapper between an MQTT broker that communicates with a Unified NameSpace and the Liconic Biobank's Customized WADL server.
2. Translates JSON messages from MQTT and communicates those requests as commands for the Biobank server to use.
3. Receives Biobank responses as XML and converts to JSON for messaging back to UNS for diagnostics.
4. Implements a FIFO queue system so that any commands going to WADL server is controlled and in order according to UNS user's commands.
5. Utilizes Flask App to receive responses from Liconic and MQTT-paho for UOW communications with the UNS

## Project Structure

```
uns-biobank/
├── mqtt-spb-wrapper/     # Sparkplug B protocol library (forked)
├── mqtt-playground/      # Example scripts for testing
├── uns-biobank/          # Main application code
│   ├── unsbiobank/
│   │   ├── domain/       # Events, commands, models
│   │   ├── service_layer/# Handlers, message bus, queue
│   │   ├── adapters/     # MQTT, WebSocket, Biobank API
│   │   └── entrypoints/  # Flask app, MQTT consumer
│   └── tests/            # Unit and integration tests
└── README.md
```

## Key Operations

| Operation | What it does | Data needed |
|-----------|--------------|-------------|
| **Import** | Put a whole plate INTO storage | Plate barcode, transfer station, partition |
| **Export** | Take a whole plate OUT of storage | Plate barcode, transfer station |
| **Pick** | Grab specific tubes from plates | Tube positions (PX, PY), plate barcode, volume |
| **Multi-pick** | Moves multiple types of specific tubes from plates | Tube barcodes |

## Starting up development

1. Make sure flake.nix has Curl_Ca_Bundle in devshells as well as in the envVars
2. Save and run `direnv reload .` to trigger flake.nix and add in the packages for using poetry and potentially docker containers (might need to also run `direnv allow` if not approved content)
3. Run `poetry install` from the `uns-biobank` folder to install all added packages
4. Verify your setup with the commands in "Quick Verification" below

## Running the Application

From the `uns-biobank` folder:

```bash
cd uns-biobank
python -m unsbiobank.entrypoints.flask_app
```

### What you should see

When the app starts successfully, you'll see:
- `url set as http://...` — Biobank API endpoints configured
- `Connected to MQTT server` — MQTT broker connected
- `Published BIRTH message` — Sparkplug B node announced
- `RECEIVED: {'Device': {...}}` — Hardware status updates arriving
- `Running on http://127.0.0.1:5000` — Flask server ready

## Running Tests

From the `uns-biobank` folder:

```bash
cd uns-biobank

# Run all unit tests
python -m pytest tests/unit -v

# Run a specific test file
python -m pytest tests/unit/test_util.py -v

# Run a specific test by name
python -m pytest tests/unit/test_commands.py::test_cmd_to_xml -v
```

## Quick Verification

Test that imports work:
```bash
cd uns-biobank
python -c "from unsbiobank.domain.events import PickRequest; print('Imports OK')"
```

Test parsing a PickRequest:
```bash
cd uns-biobank
python - <<'PY'
from unsbiobank.domain.events import PickRequest
r = PickRequest().from_json({
    'Command': {'PltType': '0.5', 'User': 'me'},
    'Tubes': [{'PlateBarcode': 'PLT001', 'PX': 1, 'PY': 1, 'PYA': 0, 'PTV': 50}]
})
print("PickRequest parsed OK")
print("  tubes count:", len(r.tubes) if r.tubes else 0)
print("  plttype:", r.plttype)
print("  user:", r.userid)
PY
```

## Understanding Console Output

When running the Flask app, you'll see device status messages like:

```
RECEIVED: {'Device': {'id': 'Interface11', 'init': 1, 'busy': 0, 'ready': 1, 'error': 0, 'door': 0, 'disabled': 0}}
```

**Field meanings:**

| Field | Meaning |
|-------|---------|
| `id` | Device name (Interface11, TubePicker11, Storage11, Lift, etc.) |
| `init` | 1 = initialized, 0 = not initialized |
| `busy` | 1 = currently executing a job, 0 = idle |
| `ready` | 1 = ready to accept work, 0 = not ready |
| `error` | Non-zero indicates an error condition |
| `door` | Physical door state (0 = closed, 1 = open) |
| `disabled` | 1 = administratively disabled, 0 = enabled |

## Testing Sparkplug B Messages

Working example scripts are in `mqtt-spb-wrapper/examples/`:

```bash
cd uns-biobank
python ../mqtt-spb-wrapper/examples/spb_eond_simple.py
```

Note: Requires an MQTT broker running on localhost.

## Common Flask Endpoints

```bash
# View logs in browser
curl http://localhost:5000/logs

# Test import operations
curl http://localhost:5000/import

# Test export operations
curl http://localhost:5000/export

# Test pick operations
curl http://localhost:5000/pick

# Test multi-pick operations
curl http://localhost:5000/pick/multi

# Multi-pick to a specific location
curl http://localhost:5000/pick/multi/<location>
```

## Adding in new dependencies

From a top-level shell run `nix develop .#poetry`, then:

1. Go to nix development shell and run `poetry search <package>`
2. Add in the wanted version in pyproject.toml (you can also substitute manually adding in package by doing `poetry add --lock packagename`)
3. `direnv reload .` to restart flake and have package installed for poetry and python usage
4. If step 3 doesn't work for poetry commands, use `poetry add <package>@<version>`

The poetry.lock file should show changes in git, and your dependency should be an entry in pyproject.toml.

Then `exit` to go back to top-level shell and `nix build .` will try to build the dependency environment to make sure that the nix version of the dependency is valid. THIS CAN POSSIBLY INTRODUCE A NIX ERROR. If that happens, you can try to update the version of poetry2nix if you know what you are doing, or ask Matt for help.

`nix develop` will return you to the working environment for the project.

## Reloading Changes in mqtt-spb-wrapper

If you make changes to the `mqtt-spb-wrapper` subfolder (for example, updating code or pulling new changes from its repository), you need to reload your development environment so that Nix and Poetry recognize the updates. To do this, simply run:

```bash
direnv reload .
```

in your project root directory. This will reload the flake and refresh the environment, ensuring that any changes in `mqtt-spb-wrapper` are picked up by your development shell and Python environment.

## Troubleshooting

### "ModuleNotFoundError: No module named 'mqtt_spb_wrapper'"

If you get import errors, make sure you're in the Nix environment:
```bash
direnv reload .
```

Or set PYTHONPATH manually:
```bash
cd uns-biobank
PYTHONPATH=$(pwd):$(pwd)/../mqtt-spb-wrapper/src python -m pytest tests/unit -v
```

### "Could not send publish_birth(), not connected to MQTT server"

This warning appears briefly at startup before the connection is established. If it persists, check:
- MQTT broker is running and reachable
- Broker hostname/port in config are correct

### No "RECEIVED" messages appearing

- Check that Liconic servers are reachable (ping the hostnames)
- Verify WebSocket URLs in the config file

### Poetry commands not working

If `poetry run` gives errors, use plain `python` instead (the Nix environment sets up paths correctly):
```bash
# Instead of: poetry run python -m ...
# Use: python -m ...
```

## SPB Troubleshooting

### How to run the project

`nix develop` will drop you into a shell with the right dependencies, python and pytest.

`nix build .#uns-biobank` and `nix build .#container` will check if it will build on CI/CD.

1. Install into nixos environment and reload the environment with `direnv reload .` on the project (if applicable)
2. Move into the directory `uns-biobank`. You should see the path ending with something like `.../uns-biobank/uns-biobank`
3. To run the project, we will run the flask app file under entrypoints/flask_app. However, we will need to run the file from the directory in step 2. Type in `python -m unsbiobank.entrypoints.flask_app`
4. It will take a couple of seconds for all of the mqtt items to begin updating. The terminal will also display multiple logs and when certain nodes/devices are connected or not.
5. For editing sparkplug b mqtt communications, the area where we publish birth commands and data publishes are in the mqtt_eventconsumer.py module.

### How to View logs and What Errors to Watch

1. After running the project, log in to the ignition UNS at tarpmpduns04d:9088
2. After logging in go to "Status" tab in the sidebar and then click on "Logs" under Diagnostics
3. On the logs, check for messages with the logger title "SparkplugBPayloadHandler". These messages correlate to the DDATA being received by the UNS. However, there is a persistent warning message that the edge node is OFFLINE and that the edge node has not published its NDATA birth yet, even though the logs in the application's runtime says so.
4. One persistent error across the "SparkplugBPayloadHandler" is that we get an "Unknown metric CmdResponse" from the TTLSWNPR149153 device under the edge node even after publishing birth before publishing the data for CmdResponse.
5. An occasional error to watch for correlates to a Message Sequence number ERROR in the same Logger title from step 3. It usually says "Failed to handle sequence number check on DBIRTH...expected=x but received=not x" That may be due to the package's mishandling of sequencing for devices under the edge node being birthed.