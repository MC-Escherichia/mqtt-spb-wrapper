{
  description = "Application packaged using poetry2nix";
  inputs.poetry2nix.url = "github:nix-community/poetry2nix";
  inputs.flake-utils.url = "github:numtide/flake-utils";
  inputs.nixpkgs.url = "nixpkgs/nixos-24.05";
  inputs.tirlib = {
    url = "git+ssh://ritscm.regeneron.com/pmpd/tiramisu?dir=lib";
  };
  inputs.deploy-rs = {
    url =
      "github:serokell/deploy-rs?rev=1776009f1f3fb2b5d236b84d9815f2edee463a9b";
  };
  inputs.systemd = { url = "git+ssh://ritscm.regeneron.com/pmpd/systemd-nix"; };

  outputs =
    { self, nixpkgs, tirlib, flake-utils, poetry2nix, systemd, deploy-rs }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        # see https://github.com/nix-community/poetry2nix/tree/master#api for more functions and examples.
        pkgs = import "${nixpkgs}" { system = system; };
        inherit (poetry2nix.lib.mkPoetry2Nix { inherit pkgs; })
          mkPoetryApplication mkPoetryEnv overrides;

        lib = pkgs.lib;
        envVars = {
          CURL_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt";
          FLASK_APP = "biobank/entrypoints/flask_app.py";
          NETWORK_LEVEL = 4;
        };

        mqtt-spb-wrapper = mkPoetryApplication ({
          projectDir = ./mqtt-spb-wrapper;
          overrides = overrides1;
        } // envVars);

        overrides1 = overrides.withDefaults (self: super: {
          inherit mqtt-spb-wrapper;
          asyncio = super.asyncio.overridePythonAttrs (old: {
            nativeBuildInputs = (old.nativeBuildInputs or [ ])
              ++ [ self.setuptools ];
          });
          paho-mqtt = super.paho-mqtt.overridePythonAttrs (old: {
            nativeBuildInputs = (old.nativeBuildInputs or [ ])
              ++ [ self.hatchling ];
          });
          itsdangerous = super.itsdangerous.overridePythonAttrs (old: {
            nativeBuildInputs = (old.nativeBuildInputs or [ ])
              ++ [ self.flit-core ];
          });
          jinja2 = super.jinja2.overridePythonAttrs (old: {
            nativeBuildInputs = (old.nativeBuildInputs or [ ])
              ++ [ self.flit-core ];
          });
          urllib3 = super.urllib3.overridePythonAttrs (old: {
            nativeBuildInputs = (old.nativeBuildInputs or [ ])
              ++ [ self.hatch-vcs ];
          });

        });

      in {
        packages = {
          uns-biobank = mkPoetryApplication ({
            projectDir = ./uns-biobank;
            overrides = overrides1;
          } // envVars);
          inherit mqtt-spb-wrapper;
          uns-biobank-env = mkPoetryEnv ({
            projectDir = ./uns-biobank;
            overrides = overrides1;
          });
          container = let uns-biobank = self.packages.x86_64-linux.uns-biobank;
          in pkgs.dockerTools.buildLayeredImage {
            name = "uns-biobank";
            tag = "latest";
            created = "now";
            contents = [ uns-biobank ];
            config = { Cmd = [ "/bin/runflask" ]; }; # Container runs behind reverse proxy in k8s
          };
          service = systemd.lib.${system}.mkSystemService "unsbiobank" {
            description =
              "REST-MQTT interface for connecting UNS to PMPD Biobank";
            # after = [ "network.target" ];
            # wantedBy = [ "default.target" ];
            path = [ self.packages.${system}.uns-biobank ];
            environment = {
              FLASK_ENV = "prod";
              TLS_CERTFILE = "/opt/PMPDApps/tarpmpdhpmq03p.crt";
              TLS_KEYFILE = "/opt/PMPDApps/tarpmpdhpmq03p.key";
            };
            serviceConfig = {
              Type = "simple";
              ExecStart = "${self.packages.${system}.uns-biobank}/bin/rungunicorn"; # Needs its own TLS
            };
          };
          test = pkgs.writeText "test" ''
            ${builtins.toJSON self.deploy}
          '';
          default = self.packages.${system}.uns-biobank.dependencyEnv;
        };
        devShells = {

          poetry = pkgs.mkShell {
            packages = [ pkgs.poetry ];
            CURL_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt";
          };
          default = pkgs.mkShell ({
            packages = [
              self.packages.${system}.uns-biobank-env
              pkgs.poetry
              pkgs.deploy-rs
            ];
            CURL_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt";
            shellHook = ''
              echo "Welcome to uns-biobank"
              alias pyt='python -m pytest'
            '';
            FLASK_ENV = "development";
          } // envVars);
        };
      }) // {
        checks = builtins.mapAttrs
          (system: deployLib: deployLib.deployChecks self.deploy) deploy-rs.lib;
        deploy = {
          sshUser = "svc.pmpd.data.eng";
          user = "svc.pmpd.data.eng";
          sshOpts = ["-i" "~/.ssh_keys/id_dataeng_ed25519"];
          nodes = {
            hpmq03p = {
              hostname = "tarpmpdhpmq03p";
              profiles = {
                unsbiobank = {
                  path = deploy-rs.lib.x86_64-linux.activate.custom
                    self.packages.x86_64-linux.service
                    "bin/unsbiobank-service-activate";
                };
              };
            };
          };
        };
      };
}
