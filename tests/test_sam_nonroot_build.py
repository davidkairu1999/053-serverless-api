"""Compatibility checks preserve genuine SAM/RAPID execution and nonroot runtime."""

import subprocess

import pytest

from scripts.deny_cloud.nonroot_build import adapt_generated_dockerfile
from scripts.sam_tool import ROOT, sam_environment


def generated(image="p100-053-test-app:1.0.0", architecture="x86_64"):
    rapid = f"aws-lambda-rie-{architecture}"
    return (
        f"FROM {image}\nADD {rapid} /var/rapid/\n"
        f"RUN mv /var/rapid/{rapid} /var/rapid/aws-lambda-rie "
        "&& chmod +x /var/rapid/aws-lambda-rie\n"
    )


@pytest.mark.parametrize("architecture", ["x86_64", "arm64"])
def test_build_only_root_and_final_runtime_nonroot(architecture):
    image = "p100-053-test-app:1.0.0"
    original = generated(image, architecture)
    output = adapt_generated_dockerfile(image, [], architecture, original)
    assert output.splitlines()[1] == "USER 0:0"
    assert output.splitlines()[-1] == "USER 10001:10001"
    assert output.count("USER ") == 2
    assert "\n".join(output.splitlines()[2:-1]) + "\n" == original.split("\n", 1)[1]


@pytest.mark.parametrize(
    "image", ["unrelated:1.0.0", "p100-052-test-app:1.0.0", "p100-053-test-app:latest"]
)
def test_other_images_are_rejected(image):
    with pytest.raises(RuntimeError, match="only to owned"):
        adapt_generated_dockerfile(image, [], "x86_64", generated(image))


@pytest.mark.parametrize("alteration", ["RUN echo unexpected\n", "USER 0\n", "# changed\n"])
def test_unexpected_generated_shape_is_rejected(alteration):
    with pytest.raises(RuntimeError, match="shape changed"):
        adapt_generated_dockerfile(
            "p100-053-test-app:1.0.0", [], "x86_64", generated() + alteration
        )


def test_layers_are_not_supported_by_the_compatibility_adapter():
    with pytest.raises(RuntimeError, match="no layers"):
        adapt_generated_dockerfile("p100-053-test-app:1.0.0", ["unexpected"], "x86_64", generated())


def test_real_pinned_sam_generator_and_cloud_denial_remain_installed():
    code = """
from samcli.local.docker.lambda_image import LambdaImage
from botocore.client import BaseClient
assert BaseClient._make_api_call.__module__ == 'sitecustomize'
output = LambdaImage._generate_dockerfile('p100-053-test-app:1.0.0', [], 'x86_64')
assert output.endswith('USER 10001:10001\\n')
assert output.count('USER 0:0') == 1
print('Pinned SAM build compatibility and AWS transport denial active')
"""
    result = subprocess.run(
        [str(ROOT / ".sam-venv/bin/python"), "-c", code],
        cwd=ROOT,
        env=sam_environment(),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "Pinned SAM build compatibility and AWS transport denial active"
