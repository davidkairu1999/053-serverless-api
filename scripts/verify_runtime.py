#!/usr/bin/env python3
"""Exercise real Lambda RIE invocation and SAM HTTP routing on an owned local engine."""

import hashlib
import json
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.runtime import Runtime  # noqa: E402
from scripts.sam_tool import owned_directory, start_api  # noqa: E402


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def event(path="/health", method="GET", body=None):
    return {
        "version": "2.0",
        "routeKey": f"{method} {path}",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"content-type": "application/json"},
        "requestContext": {"http": {"method": method, "path": path}},
        "body": body,
        "isBase64Encoded": False,
    }


def request(url, data=None):
    body = None if data is None else json.dumps(data).encode()
    call = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    try:
        result = urllib.request.urlopen(call, timeout=10)
    except urllib.error.HTTPError as error:
        result = error
    with result:
        content = result.read(65537)
        require(len(content) <= 65536, "Runtime response exceeded evidence bound")
        return result.status, json.loads(content)


def wait_ready(call, timeout, process=None):
    deadline = time.monotonic() + timeout
    last_status = None
    last_code = "none"
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError("SAM exited before readiness; inspect owned .scratch/sam.log")
        try:
            status, result = call()
            last_status = status
            code = result.get("error", {}).get("code", "none")
            if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,40}", code):
                last_code = code
            if status == 200:
                return result
        except (OSError, ValueError, urllib.error.URLError):
            pass
        time.sleep(0.5)
    raise RuntimeError(
        f"Runtime readiness deadline exceeded; last HTTP status {last_status}, code {last_code}"
    )


def stop_sam(process):
    if process is None or process.poll() is not None:
        return
    process.send_signal(signal.SIGINT)
    try:
        process.wait(timeout=20)
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def sam_diagnostics(path):
    """Export useful fixed classifications; never export raw logs or request values."""
    if not path.is_file() or path.is_symlink():
        return {"available": False}
    with path.open("rb") as stream:
        content = stream.read(1024 * 1024)
    text = content.decode("utf-8", errors="replace")
    patterns = {
        "Unable to import module": "Configured Lambda handler could not be imported.",
        "Permission denied": "A local runtime executable or filesystem permission was denied.",
        "Address already in use": "The selected loopback port was already in use.",
        "No such image": "The selected local image was not present.",
        "Invalid lambda response": "SAM rejected the Lambda response contract.",
        "Connection refused": "A required local runtime socket was not accepting connections.",
        "prohibits AWS SDK resource API calls": "The AWS API guard blocked a resource call.",
        "Docker is not reachable": "SAM could not connect to the selected local Docker socket.",
        "exec format error": "The image/runtime architecture did not match the Docker engine.",
        "Operation not permitted": "A build/runtime ownership operation was not permitted.",
        "returned a non-zero code": "SAM's generated Docker image build command failed.",
        "Error building container image": "SAM could not build its local RAPID image.",
        "requires a container runtime": "SAM could not reach a supported local container runtime.",
        "No such option": "The pinned SAM CLI rejected an option.",
        "Invalid value for": "The pinned SAM CLI rejected an option value.",
        "compatibility guard refused startup": "Pinned SAM compatibility checks refused startup.",
        "No APIs connected": "The local template did not expose an HTTP API route.",
    }
    exception_types = (
        "ImageBuildException",
        "ContainerNotStartableException",
        "InvalidSamDocumentException",
        "DockerDistributionAPIError",
        "DockerException",
        "APIError",
        "PermissionError",
        "FileNotFoundError",
        "RuntimeError",
        "ValueError",
        "KeyError",
        "TypeError",
        "NoCredentialsError",
        "EndpointConnectionError",
        "ConnectionError",
    )
    frames = re.findall(r"samcli/([a-zA-Z0-9_/]+\.py)[\"'], line ([0-9]{1,6})", text)
    return {
        "available": True,
        "inspected_bytes": len(content),
        "sha256_of_inspected_bytes": hashlib.sha256(content).hexdigest(),
        "classifications": [
            message for pattern, message in patterns.items() if pattern.lower() in text.lower()
        ],
        "exception_types": [
            name for name in exception_types if re.search(r"\b" + name + r"\b", text)
        ],
        "sam_frames": [{"module": module, "line": int(line)} for module, line in frames[-12:]],
        "raw_log_published": False,
    }


def finalize(report, runtime, sam, created, checks_passed, evidence):
    """Attempt both teardown stages and always record their observed outcomes."""
    try:
        try:
            stop_sam(sam)
        except Exception as error:
            report["errors"].append({"stage": "stop_sam", "type": type(error).__name__})
        try:
            if created:
                remaining = runtime.cleanup(images=False)
                require(
                    not remaining["container"] and not remaining["network"],
                    "Owned runtime cleanup incomplete",
                )
                report["cleanup"] = {
                    "result": "PASS",
                    "containers": 0,
                    "networks": 0,
                    "image_note": "Owned images retained for the next scan/destroy steps.",
                }
                print("Cleanup: zero owned containers and networks; image retained for scan.")
            else:
                report["cleanup"] = {"result": "NOT STARTED", "note": "No stack was created."}
        except Exception as error:
            report["cleanup"] = {"result": "FAIL", "type": type(error).__name__}
            report["errors"].append({"stage": "cleanup", "type": type(error).__name__})
        report["result"] = "PASS" if checks_passed and not report["errors"] else "FAIL"
    finally:
        output = evidence / "runtime.json"
        require(not output.is_symlink(), "Refusing symlink runtime evidence")
        output.write_text(json.dumps(report, indent=2) + "\n")


def main():
    runtime = Runtime()
    evidence = owned_directory("evidence")
    scratch = owned_directory(".scratch")
    report = {
        "project": "053",
        "result": "PENDING",
        "location": "local Docker engine",
        "cloud_deployed": False,
        "rie_checks": [],
        "sam_http_checks": [],
        "cleanup": "PENDING",
        "errors": [],
    }
    sam = None
    created = False
    checks_passed = False
    log_path = scratch / "sam.log"
    try:
        existing = runtime.resources()
        require(
            not existing["container"] and not existing["network"],
            "Existing owned stack requires explicit stop first",
        )
        report["architecture"] = runtime.architecture()
        print(
            f"Real Docker runtime verification: native {report['architecture']}, "
            f"loopback port {runtime.port}"
        )
        runtime.build()
        runtime.create_network()
        created = True
        runtime.start()
        state = runtime.assert_label("container", runtime.container)
        require(state["Config"]["User"] == "10001:10001", "Lambda image must run nonroot")
        require(not state["HostConfig"]["Privileged"], "Privileged runtime forbidden")
        require(state["HostConfig"]["ReadonlyRootfs"], "RIE root filesystem must be read-only")
        require(not state["HostConfig"].get("Binds"), "RIE must not mount host directories")
        require(
            state["NetworkSettings"]["Ports"]["8080/tcp"]
            == [{"HostIp": "127.0.0.1", "HostPort": str(runtime.port)}],
            "RIE publication must remain loopback only",
        )
        report["container"] = {
            "state": state["State"]["Status"],
            "user": state["Config"]["User"],
            "read_only": True,
            "privileged": False,
            "host_directory_mounts": 0,
            "published_address": f"127.0.0.1:{runtime.port}",
        }
        invocation_url = (
            f"http://127.0.0.1:{runtime.port}/2015-03-31/functions/function/invocations"
        )
        ready = wait_ready(lambda: request(invocation_url, event()), 90)
        require(ready["statusCode"] == 200, "RIE function readiness failed")
        cases = [
            ("health", event(), 200),
            ("catalog", event("/items"), 200),
            (
                "exact quote",
                event(
                    "/quote",
                    "POST",
                    '{"items":[{"sku":"notebook","quantity":2},{"sku":"pencil","quantity":3}]}',
                ),
                200,
            ),
            (
                "invalid quantity",
                event("/quote", "POST", '{"items":[{"sku":"pencil","quantity":true}]}'),
                422,
            ),
            ("oversized body", event("/quote", "POST", "x" * 4097), 413),
            ("malformed event", {"version": "1.0"}, 400),
        ]
        for label, payload, expected in cases:
            transport, result = request(invocation_url, payload)
            require(
                transport == 200 and result.get("statusCode") == expected,
                "Unexpected RIE invocation response",
            )
            require(result.get("isBase64Encoded") is False, "Invalid RIE response contract")
            decoded = json.loads(result["body"])
            if label == "exact quote":
                require(
                    decoded["data"]["total_cents"] == 3195, "RIE quote lost integer-cent precision"
                )
            report["rie_checks"].append({"case": label, "status": expected})
            print(f"RIE invocation: {label}: application HTTP {expected}")
        runtime.remove_container(runtime.container)
        print("RIE container removed before SAM HTTP routing starts.")

        require(not log_path.is_symlink(), "Refusing symlink SAM diagnostic file")
        with log_path.open("w") as log:
            sam = start_api(
                runtime.image,
                report["architecture"],
                runtime.network,
                runtime.port,
                runtime.host,
                log,
            )
            health_url = f"http://127.0.0.1:{runtime.port}/health"
            ready = wait_ready(lambda: request(health_url), 180, sam)
            require(ready["data"]["status"] == "ok", "SAM health response mismatch")
            sam_containers = runtime.resources()["container"]
            require(bool(sam_containers), "SAM must preserve the owned image instance label")
            for identifier in sam_containers:
                current = runtime.assert_label("container", identifier)
                runtime.assert_label("image", current["Image"])
                require(current["Config"]["User"] == "10001:10001", "SAM image must stay nonroot")
                require(not current["HostConfig"]["Privileged"], "SAM must not run privileged")
                require(
                    runtime.network in current["NetworkSettings"]["Networks"],
                    "SAM must join the owned network",
                )
                published = current["NetworkSettings"]["Ports"].values()
                require(
                    all(
                        port["HostIp"] == "127.0.0.1"
                        for ports in published
                        for port in (ports or [])
                    ),
                    "SAM ports must stay on loopback",
                )
            report["sam_ownership"] = {
                "containers": len(sam_containers),
                "image_and_container_labels_verified": True,
                "nonroot": True,
                "privileged": False,
                "published_ports_loopback": True,
            }
            for label, path, payload, expected in [
                ("health", "/health", None, 200),
                ("catalog", "/items", None, 200),
                ("quote", "/quote", {"items": [{"sku": "pencil", "quantity": 3}]}, 200),
                ("invalid quantity", "/quote", {"items": [{"sku": "pencil", "quantity": 0}]}, 422),
            ]:
                status, result = request(f"http://127.0.0.1:{runtime.port}{path}", payload)
                require(status == expected, "Unexpected SAM local HTTP result")
                if label == "quote":
                    require(result["data"]["total_cents"] == 597, "SAM quote mismatch")
                report["sam_http_checks"].append({"case": label, "status": status})
                print(f"SAM local HTTP: {label}: HTTP {status}")
        checks_passed = True
    except (Exception, KeyboardInterrupt) as error:
        report["errors"].append({"stage": "runtime", "type": type(error).__name__})
        if isinstance(error, RuntimeError):
            report["errors"][-1]["message"] = str(error)
        report["sam_diagnostics"] = sam_diagnostics(log_path)
    finally:
        finalize(report, runtime, sam, created, checks_passed, evidence)
    if report["result"] != "PASS":
        print(json.dumps(report, sort_keys=True))
        raise RuntimeError("Runtime verification failed; see sanitized evidence/runtime.json")
    print("PASS: real Lambda RIE and SAM local HTTP emulation; no AWS deployment.")


if __name__ == "__main__":
    main()
