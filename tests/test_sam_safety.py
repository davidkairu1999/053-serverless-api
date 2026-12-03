"""Verify isolated SAM cannot inherit AWS authentication or invoke resource APIs."""

import subprocess
from pathlib import Path

import pytest

from scripts.runtime import Runtime
from scripts.sam_tool import ROOT, sam_environment


def test_sam_removes_ambient_aws_authentication(monkeypatch):
    for key in [
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_PROFILE",
        "AWS_WEB_IDENTITY_TOKEN_FILE",
        "AWS_CONTAINER_CREDENTIALS_FULL_URI",
        "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
        "AWS_ROLE_ARN",
        "DOCKER_CONTEXT",
        "DOCKER_HOST",
        "DOCKER_TLS_VERIFY",
        "DOCKER_CERT_PATH",
    ]:
        monkeypatch.setenv(key, "SYNTHETIC_REMOVE_ME")
    environment = sam_environment("unix:///var/run/docker.sock")
    assert "SYNTHETIC_REMOVE_ME" not in environment.values()
    assert environment["AWS_EC2_METADATA_DISABLED"] == "true"
    assert environment["SAM_CLI_TELEMETRY"] == "0"
    assert environment["DOCKER_HOST"] == "unix:///var/run/docker.sock"
    for key in ["AWS_CONFIG_FILE", "AWS_SHARED_CREDENTIALS_FILE", "BOTO_CONFIG"]:
        path = Path(environment[key])
        assert path.is_relative_to(ROOT / ".scratch")
        assert path.read_bytes() == b""
    assert Path(environment["DOCKER_CONFIG"]).is_relative_to(ROOT / ".scratch")


def test_sam_aws_resource_calls_are_denied_before_transport():
    code = """
import boto3
from botocore.client import BaseClient
assert BaseClient._make_api_call.__module__ == 'sitecustomize'
try:
    boto3.client('s3', region_name='us-east-1').list_buckets()
except RuntimeError as error:
    assert 'prohibits AWS SDK resource API calls' in str(error)
    print('AWS resource API denied before transport')
else:
    raise SystemExit('AWS API guard failed')
"""
    result = subprocess.run(
        [str(ROOT / ".sam-venv/bin/python"), "-c", code],
        cwd=ROOT,
        env=sam_environment(),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, "SAM process-only cloud API guard did not execute"
    assert result.stdout.strip() == "AWS resource API denied before transport"


@pytest.mark.parametrize("host", ["tcp://127.0.0.1:2375", "ssh://remote", "unix://relative"])
def test_nonlocal_sam_endpoints_rejected(host):
    with pytest.raises(RuntimeError, match="local Unix"):
        sam_environment(host)


@pytest.mark.parametrize(
    "name", ["other", "p100-052-ci", "p100-053-../escape", "p100-053-" + "x" * 41]
)
def test_runtime_rejects_nonowned_names_without_docker(monkeypatch, name):
    monkeypatch.setenv("P100_PROJECT", name)
    with pytest.raises(RuntimeError, match="unique p100-053"):
        Runtime()


@pytest.mark.parametrize("port", ["80", "0", "65536", "18053;echo x", "-1"])
def test_runtime_rejects_invalid_ports_without_docker(monkeypatch, port):
    monkeypatch.setenv("P100_PORT", port)
    with pytest.raises(RuntimeError, match="unprivileged loopback"):
        Runtime()


def test_runtime_rejects_invalid_context_without_docker(monkeypatch):
    monkeypatch.setenv("P100_DOCKER_CONTEXT", "../unsafe")
    with pytest.raises(RuntimeError, match="explicit Docker context"):
        Runtime()
