# uns-biobank

TODO Add goals of project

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
