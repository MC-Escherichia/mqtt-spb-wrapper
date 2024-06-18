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


### Adding in new dependencies
1. Go to nix development shell and run `poetry search <package>`
2. add in the wanted version in pyproject.toml (you can also substitute manually adding in package by doing 'poetry add --lock packagename)
3. direnv reload . to restart flake and have package installed for poetry and python usage
4. if step 3 doesn't work for poetry commands, use `poetry add <package>@<version>`

## Development 

`nix develop` will drop you into a shell with the right dependencies, python and pytest.

`nix build .#uns-biobank` and `nix build .#container` will check if it will build on CI/CD.

### To add a dependency 

From a top-level shell run 
`nix develop .#poetry`
`poetry add <dependency>`

The poetry.lock file should show changes in git, and your dependency should be an entry in pyproject.toml.

Then `exit` to go back to top-level shell and `nix build .` will try to build the dependency environment to make sure that the nix version of the dependency is valid.  THIS CAN POSSIBLY INTRODUCE A NIX ERROR.  If that happens, you can try to update the version of poetry2nix if you know what your are doing, or ask Matt for help.

`nix develop` will return you to the working environment for the project. 
