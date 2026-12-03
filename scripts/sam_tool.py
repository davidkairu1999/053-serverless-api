#!/usr/bin/env python3
"""Run only fixed SAM validation/local-routing commands with isolated empty AWS config."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.174.1"


def owned_directory(name):
    target = ROOT / name
    if target.is_symlink():
        raise RuntimeError("Refusing symlink scratch directory")
    target.mkdir(parents=True, mode=0o700, exist_ok=True)
    if target.resolve() != target or not target.is_dir():
        raise RuntimeError("Scratch directory must stay inside this repository")
    return target


def empty_file(directory, name):
    target = directory / name
    if target.is_symlink():
        raise RuntimeError("Refusing symlink configuration file")
    if not target.exists():
        with target.open("x"):
            pass
        target.chmod(0o600)
    if target.read_bytes():
        raise RuntimeError("Local AWS configuration must be empty")
    return target


def sam_environment(docker_host=None):
    scratch = owned_directory(".scratch")
    config = owned_directory(".scratch/sam-config")
    docker_config = owned_directory(".scratch/docker-config")
    tmp = owned_directory(".scratch/tmp")
    credential_file = empty_file(scratch, "aws-credentials")
    config_file = empty_file(scratch, "aws-config")
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("AWS_", "SAM_", "DOCKER_"))
        and key not in {"BOTO_CONFIG", "PYTHONPATH", "__SAM_CLI_APP_DIR"}
    }
    # Pinned SAM exposes this test hook in cli/global_config.py. Keep its state owned.
    metadata = config / "metadata.json"
    if metadata.is_symlink():
        raise RuntimeError("Refusing symlink SAM state file")
    metadata.write_text(json.dumps({"telemetryEnabled": False, "lastVersionCheck": time.time()}))
    clean_docker = docker_config / "config.json"
    if clean_docker.is_symlink():
        raise RuntimeError("Refusing symlink Docker client file")
    clean_docker.write_text('{"auths":{}}\n')
    environment.update(
        {
            "AWS_CONFIG_FILE": str(config_file),
            "AWS_SHARED_CREDENTIALS_FILE": str(credential_file),
            "BOTO_CONFIG": str(config_file),
            "AWS_EC2_METADATA_DISABLED": "true",
            "AWS_REGION": "us-east-1",
            "AWS_DEFAULT_REGION": "us-east-1",
            "SAM_CLI_TELEMETRY": "0",
            "__SAM_CLI_APP_DIR": str(config),
            "DOCKER_CONFIG": str(docker_config),
            "PYTHONPATH": str(ROOT / "scripts/deny_cloud"),
            "TMPDIR": str(tmp),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    if docker_host:
        if not docker_host.startswith("unix:///"):
            raise RuntimeError("SAM requires an explicit local Unix Docker endpoint")
        environment["DOCKER_HOST"] = docker_host
    return environment


def sam_command():
    binary = ROOT / ".sam-venv/bin/sam"
    if not binary.is_file() or binary.is_symlink():
        raise RuntimeError("Install the locked SAM tools in .sam-venv first")
    return str(binary)


def validate():
    environment = sam_environment()
    version = subprocess.run(
        [sam_command(), "--version"],
        env=environment,
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout.strip()
    if version != f"SAM CLI, version {VERSION}":
        raise RuntimeError("SAM version differs from the reproducible tool lock")
    subprocess.run(
        [
            sam_command(),
            "validate",
            "--lint",
            "--region",
            "us-east-1",
            "--template",
            "template.yaml",
        ],
        env=environment,
        cwd=ROOT,
        check=True,
        timeout=120,
    )
    print(f"SAM {VERSION} validate --lint passed; AWS SDK resource calls denied.")


def start_api(image, architecture, network, port, docker_host, log):
    layers = owned_directory(".scratch/sam-layers")
    return subprocess.Popen(
        [
            sam_command(),
            "--debug",
            "local",
            "start-api",
            "--template",
            "template.yaml",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--container-host-interface",
            "127.0.0.1",
            "--docker-network",
            network,
            "--warm-containers",
            "EAGER",
            "--no-watch",
            "--layer-cache-basedir",
            str(layers),
            "--skip-pull-image",
            "--region",
            "us-east-1",
            "--parameter-overrides",
            f"FunctionImage={image} FunctionArchitecture={architecture}",
        ],
        env=sam_environment(docker_host),
        cwd=ROOT,
        stdout=log,
        stderr=subprocess.STDOUT,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["validate"])
    parser.parse_args()
    validate()
