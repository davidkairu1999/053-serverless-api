#!/usr/bin/env python3
"""Manage only explicitly named, labeled Project 053 local Docker resources."""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABEL = "io.project100.instance"


class Runtime:
    def __init__(self):
        self.project = os.environ.get("P100_PROJECT", "p100-053-local")
        if not re.fullmatch(r"p100-053-[a-z0-9-]{1,40}", self.project):
            raise RuntimeError("P100_PROJECT must be a unique p100-053- name")
        raw_port = os.environ.get("P100_PORT", "18053")
        if not raw_port.isdigit() or not 1024 <= int(raw_port) <= 65535:
            raise RuntimeError("P100_PORT must be an unprivileged loopback port")
        self.port = int(raw_port)
        self.context = os.environ.get("P100_DOCKER_CONTEXT", "default")
        if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", self.context):
            raise RuntimeError("Invalid explicit Docker context")
        self.command = ["docker", "--context", self.context]
        self.image = self.project + "-app:1.0.0"
        self.network = self.project + "-network"
        self.container = self.project + "-lambda"
        self.host = None

    def docker(self, *arguments, timeout=30):
        process = subprocess.run(
            [*self.command, *arguments],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
        if process.returncode:
            diagnostics = ""
            if arguments[0] == "build":
                # Only fixed classifications leave this process. Package servers may
                # include environment-specific URLs in otherwise innocuous errors.
                output = (process.stdout + process.stderr)[-65536:]
                known = {
                    "No package matches": "requested package absent from selected repository",
                    "No match for argument": "requested package absent from selected repository",
                    "conflicting requests": "package dependency conflict",
                    "No module named pip": "base image pip unavailable",
                    "Unknown option": "unsupported package-manager option",
                    "Could not resolve host": "package server DNS failure",
                    "SSL peer certificate": "package server TLS failure",
                }
                matches = sorted({value for key, value in known.items() if key in output})
                diagnostics = "; build diagnostics: " + (", ".join(matches) or "unclassified")
            raise RuntimeError(
                f"Owned Docker operation failed: {arguments[0]} (exit {process.returncode})"
                + diagnostics
            )
        return process.stdout.strip()

    def verify_context(self):
        host = self.docker(
            "context", "inspect", self.context, "--format", "{{.Endpoints.docker.Host}}"
        )
        if not host.startswith("unix:///"):
            raise RuntimeError("Refusing nonlocal Docker endpoint")
        self.host = host
        return host

    def resources(self):
        self.verify_context()
        return {
            kind: self.docker(
                kind,
                "ls",
                *(["--all"] if kind == "container" else []),
                "--filter",
                f"label={LABEL}={self.project}",
                "--quiet",
            ).split()
            for kind in ["container", "network", "image"]
        }

    def architecture(self):
        self.verify_context()
        architecture = self.docker("version", "--format", "{{.Server.Arch}}")
        if architecture not in {"amd64", "arm64"}:
            raise RuntimeError("Only native amd64/arm64 Docker engines are supported")
        return "x86_64" if architecture == "amd64" else "arm64"

    def build(self):
        self.verify_context()
        self.docker(
            "build", "--label", f"{LABEL}={self.project}", "--tag", self.image, ".", timeout=600
        )
        self.assert_label("image", self.image)

    def assert_label(self, kind, identifier):
        data = json.loads(self.docker(kind, "inspect", identifier))[0]
        labels = data.get("Labels") if kind == "network" else data.get("Config", {}).get("Labels")
        if not labels or labels.get(LABEL) != self.project:
            raise RuntimeError("Refusing resource without this exact mission instance label")
        return data

    def create_network(self):
        self.verify_context()
        self.docker("network", "create", "--label", f"{LABEL}={self.project}", self.network)

    def start(self):
        self.verify_context()
        self.assert_label("network", self.network)
        self.assert_label("image", self.image)
        self.docker(
            "run",
            "--detach",
            "--name",
            self.container,
            "--label",
            f"{LABEL}={self.project}",
            "--network",
            self.network,
            "--publish",
            f"127.0.0.1:{self.port}:8080",
            "--memory",
            "256m",
            "--cpus",
            "1",
            "--pids-limit",
            "100",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=32m",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            self.image,
        )

    def remove_container(self, identifier):
        self.assert_label("container", identifier)
        self.docker("container", "rm", "--force", identifier)

    def cleanup(self, images=False):
        resources = self.resources()
        for identifier in resources["container"]:
            self.remove_container(identifier)
        for identifier in resources["network"]:
            self.assert_label("network", identifier)
            self.docker("network", "rm", identifier)
        if images:
            owned = [
                self.assert_label("image", identifier)
                for identifier in dict.fromkeys(resources["image"])
            ]
            # Derived SAM images have additional layers; remove children before their parent.
            for image in sorted(
                owned, key=lambda item: len(item["RootFS"]["Layers"]), reverse=True
            ):
                identifier = image["Id"]
                self.docker("image", "rm", identifier)
        return self.resources()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["start", "stop", "destroy", "resources"])
    args = parser.parse_args()
    runtime = Runtime()
    if args.command == "start":
        resources = runtime.resources()
        if resources["container"] or resources["network"]:
            raise SystemExit("Existing owned runtime detected; stop it explicitly first")
        runtime.build()
        runtime.create_network()
        runtime.start()
        print(f"Lambda RIE invocation endpoint: http://127.0.0.1:{runtime.port}")
    elif args.command in {"stop", "destroy"}:
        print(json.dumps(runtime.cleanup(images=args.command == "destroy"), sort_keys=True))
    else:
        print(json.dumps(runtime.resources(), sort_keys=True))
