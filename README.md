# UNS-Biobank API Wrapper

## Purpose

1. To perform as an API Wrapper between an MQTT broker that communicates with a Unified NameSpace and the Liconic Biobank's Customized WADL server.
2. Translates JSON messages from MQTT and communicates those requests as commands for the Biobank server to use.
3. Receives Biobank responses as XML and converts to JSON for messaging back to UNS for diagnostics.
4. Implements a FIFO queue system so that any commands going to WADL server is controlled and in order according to UNS user's commands.
5. Utilizes Flask App to receive responses from Liconic and MQTT-paho for UOW communications with the UNS

## Starting up development

1. Make sure flake.nix has Curl_Ca_Bundle in devshells as well as in the envVars
2. Save and run "direnv reload ." to trigger flake.nix and add in the packages for using poetry and potentially docker containers (might need to also run direnv allow if not approved content)
3. Run "poetry install" to install all added packages inside the python src folder
4. Test poetry with something like "poetry run pytest tests/unit/test_biobank.py" 
5. Run flask_app on entrypoints by running 'poetry run python -- -m unsbiobank.entrypoints.flask_app
6. If 4 or 5 does not work, chances are that the poetry environment is not meant to be run at the moment. Sometimes installing a package mayh not have been imported correctly.  Try `python -m unsbiobank.entrypoints.flask_app` or for tests: `python -m pytest tests/unit/test_events.py`

## Adding in new dependencies
From a top-level shell run 
`nix develop .#poetry`, then:

1. Go to nix development shell and run `poetry search <package>`
2. add in the wanted version in pyproject.toml (you can also substitute manually adding in package by doing 'poetry add --lock packagename)
3. direnv reload . to restart flake and have package installed for poetry and python usage
4. if step 3 doesn't work for poetry commands, use `poetry add <package>@<version>`

The poetry.lock file should show changes in git, and your dependency should be an entry in pyproject.toml.

Then `exit` to go back to top-level shell and `nix build .` will try to build the dependency environment to make sure that the nix version of the dependency is valid.  THIS CAN POSSIBLY INTRODUCE A NIX ERROR.  If that happens, you can try to update the version of poetry2nix if you know what your are doing, or ask Matt for help.

`nix develop` will return you to the working environment for the project. 

## Reloading Changes in mqtt-spb-wrapper

If you make changes to the `mqtt-spb-wrapper` subfolder (for example, updating code or pulling new changes from its repository), you need to reload your development environment so that Nix and Poetry recognize the updates. To do this, simply run:

```
direnv reload .
```

in your project root directory. This will reload the flake and refresh the environment, ensuring that any changes in `mqtt-spb-wrapper` are picked up by your development shell and Python environment.

## SPB Troubleshooting

### How to run the project
`nix develop` will drop you into a shell with the right dependencies, python and pytest.

`nix build .#uns-biobank` and `nix build .#container` will check if it will build on CI/CD.

1. Install into nixos environment and reload the environment with "direnv reload ." on the project (if applicable)
2. Move into the directory "uns-biobank".  You should see the path ending with something like .../uns-biobank/uns-biobank
3. To run the project, we will run the flask app file under entrypoints/flask_app.  However, we will need to run the file from the directory in step 2. Type in "python -m unsbiobank.entrypoints.flask_app".
4. It will take a couple of seconds for all of the mqtt items to begin updating. The terminal will also display multiple logs and when certain nodes/devices are connected or not.
5. For editing sparkplug b mqtt communications, the area where we publish birth commands and data publishes are in the mqtt_eventconsumer.py module.

### How to View logs and What Errors to Watch

1. After running the project, log in to the ignition UNS at tarpmpduns04d:9088
2. After logging in go to "Status" tab in the sidebar and then "click on Logs" under Diagnostics
3. On the logs, check for messages with the logger title "SparkplugBPayloadHandler". These messages correlate to the DDATA being received by the UNS. However, there is a persistent warning message that the edge node is OFFLINE and that the edge node has not published its NDATA birth yet, even though the logs in the application's runtime says so.
4. One persistent error across the "SparkplugBPayloadHandler" is that we get an "Unknown metric CmdResponse" from the TTLSWNPR149153 device under the edge node even after publishing birth before publishing the data for CmdResponse.
5. An occassional error to watch for correlates to a Message Sequence number ERROR in the same Logger title from step 3. It usually says "Failed to handle sequence number check on DBIRTH...expected=x but received=not x" That may be due to the package's mishandling of sequencing for devices under the edge node being birthed.
