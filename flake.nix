{
  description = "Application packaged using poetry2nix";
  inputs.poetry2nix.url = "github:nix-community/poetry2nix";
  inputs.flake-utils.url = "github:numtide/flake-utils";
  inputs.nixpkgs.url = "nixpkgs/nixos-23.11";
  inputs.tirlib = {
    url = "git+ssh://ritscm.regeneron.com/pmpd/tiramisu?dir=lib";
  };

  outputs = { self, nixpkgs, tirlib, flake-utils, poetry2nix }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        # see https://github.com/nix-community/poetry2nix/tree/master#api for more functions and examples.
        pkgs = import "${nixpkgs}" { system = system; };
        inherit (poetry2nix.lib.mkPoetry2Nix { inherit pkgs; })
          mkPoetryApplication overrides;

        lib = pkgs.lib;
        libPath = "${pkgs.stdenv.cc.cc.lib}/lib64";
        envVars = {
          CURL_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt";
          FLASK_APP = "biobank/entrypoints/flask_app.py";
          LD_LIBRARY_PATH = libPath;
          DYLD_LIBRARY_PATH = libPath;
          NETWORK_LEVEL = 4;
        };
      in {
        packages = {
          uns-biobank = mkPoetryApplication ({ projectDir = ./uns-biobank; } // envVars);
          container = let uns-biobank = self.packages.x86_64-linux.uns-biobank;
          in pkgs.dockerTools.buildImage {
            name = "uns-biobank";
            tag = "latest";
            created = "now";
            copyToRoot = uns-biobank;
            config = { Cmd = [ "/bin/biobank" "watch" ]; };
          };
          default = self.packages.${system}.uns-biobank.dependencyEnv;
        };

        devShells = {

          poetry = pkgs.mkShell {
            packages = [ pkgs.poetry ];
            CURL_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt";
          };
          default = pkgs.mkShell ({
            packages = [ self.packages.${system}.default pkgs.poetry ];
            shellHook = ''
              echo "Welcome to uns-biobank"
            '';
          } // envVars);
        };
      });
}
