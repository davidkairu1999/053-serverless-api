"""Failure injection verifies that teardown cannot turn incomplete runs into PASS."""

import json
import subprocess

import pytest

from scripts import verify_runtime
from scripts.runtime import Runtime


def test_build_diagnostics_export_only_fixed_classification(monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args, 1, "", "No package matches secret-package from https://private.invalid/token"
        ),
    )
    with pytest.raises(RuntimeError) as error:
        Runtime().docker("build", ".")
    assert "requested package absent" in str(error.value)
    assert "secret-package" not in str(error.value)
    assert "private.invalid" not in str(error.value)


class FakeRuntime:
    def __init__(self, failure=False, remaining=False):
        self.failure = failure
        self.remaining = remaining
        self.called = False

    def cleanup(self, images):
        assert images is False
        self.called = True
        if self.failure:
            raise RuntimeError("injected cleanup failure")
        return {"container": ["owned"] if self.remaining else [], "network": [], "image": []}


@pytest.mark.parametrize("failure,remaining", [(True, False), (False, True)])
def test_cleanup_failure_always_writes_failed_evidence(tmp_path, failure, remaining):
    report = {"errors": [], "result": "PENDING"}
    runtime = FakeRuntime(failure, remaining)
    verify_runtime.finalize(report, runtime, None, True, True, tmp_path)
    persisted = json.loads((tmp_path / "runtime.json").read_text())
    assert runtime.called
    assert persisted["result"] == "FAIL"
    assert persisted["cleanup"]["result"] == "FAIL"
    assert persisted["errors"][0]["stage"] == "cleanup"


def test_failed_sam_stop_still_attempts_cleanup_and_writes_evidence(monkeypatch, tmp_path):
    def failing_stop(_process):
        raise RuntimeError("injected SAM shutdown failure")

    monkeypatch.setattr(verify_runtime, "stop_sam", failing_stop)
    runtime = FakeRuntime()
    report = {"errors": [], "result": "PENDING"}
    verify_runtime.finalize(report, runtime, None, True, True, tmp_path)
    persisted = json.loads((tmp_path / "runtime.json").read_text())
    assert runtime.called
    assert persisted["result"] == "FAIL"
    assert persisted["cleanup"]["result"] == "PASS"
    assert persisted["errors"][0]["stage"] == "stop_sam"


def test_success_requires_checks_and_cleanup(tmp_path):
    report = {"errors": [], "result": "PENDING"}
    verify_runtime.finalize(report, FakeRuntime(), None, True, True, tmp_path)
    assert json.loads((tmp_path / "runtime.json").read_text())["result"] == "PASS"


def test_no_stack_created_does_not_cleanup_preexisting_resources(tmp_path):
    runtime = FakeRuntime()
    report = {"errors": [{"stage": "runtime", "type": "RuntimeError"}], "result": "PENDING"}
    verify_runtime.finalize(report, runtime, None, False, False, tmp_path)
    assert not runtime.called
    assert json.loads((tmp_path / "runtime.json").read_text())["result"] == "FAIL"


def test_sam_diagnostics_only_publish_fixed_classifications(tmp_path):
    path = tmp_path / "sam.log"
    path.write_text("Permission denied: SYNTHETIC_PRIVATE_VALUE\nNo such image: secret-name")
    result = verify_runtime.sam_diagnostics(path)
    rendered = json.dumps(result)
    assert "SYNTHETIC_PRIVATE_VALUE" not in rendered
    assert "secret-name" not in rendered
    assert len(result["classifications"]) == 2
    assert result["raw_log_published"] is False


def test_absent_sam_log_does_not_invent_diagnostics(tmp_path):
    assert verify_runtime.sam_diagnostics(tmp_path / "missing") == {"available": False}


def test_sam_diagnostics_export_only_known_exception_and_module_fields(tmp_path):
    path = tmp_path / "sam.log"
    path.write_text(
        '  File "/private/SYNTHETIC_PRIVATE_VALUE/samcli/local/docker/lambda_image.py", line 520\n'
        "ImageBuildException: Operation not permitted: SYNTHETIC_PRIVATE_VALUE\n"
        "Authorization: Bearer SYNTHETIC_PRIVATE_VALUE\n"
    )
    result = verify_runtime.sam_diagnostics(path)
    assert "SYNTHETIC_PRIVATE_VALUE" not in json.dumps(result)
    assert result["exception_types"] == ["ImageBuildException"]
    assert result["sam_frames"] == [{"module": "local/docker/lambda_image.py", "line": 520}]
    assert result["classifications"] == ["A build/runtime ownership operation was not permitted."]
