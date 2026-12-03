"""Narrow SAM 1.174.1 build compatibility for this lab's nonroot image only.

SAM adds its genuine RAPID executable using a generated Dockerfile. Its ADD creates
root-owned files, so its subsequent mv/chmod cannot run as our image's UID 10001.
Only those image-build instructions run as root; the produced runtime remains
10001:10001. No installed SAM source or runtime emulator is edited.
"""

import hashlib
import inspect
import re
from importlib.metadata import version

SAM_VERSION = "1.174.1"
SOURCE_SHA256 = "e2d3c061101125e129739cbc518313dbe29de83d97766591775cae36c97858a8"


def adapt_generated_dockerfile(base_image, layers, architecture, generated):
    if not re.fullmatch(r"p100-053-[a-z0-9-]{1,40}-app:1\.0\.0", base_image):
        raise RuntimeError("Nonroot compatibility applies only to owned Project 053 images")
    if layers or architecture not in {"x86_64", "arm64"}:
        raise RuntimeError("Nonroot compatibility requires no layers and a supported architecture")
    rapid = f"aws-lambda-rie-{architecture}"
    expected = (
        f"FROM {base_image}\n"
        f"ADD {rapid} /var/rapid/\n"
        f"RUN mv /var/rapid/{rapid} /var/rapid/aws-lambda-rie "
        "&& chmod +x /var/rapid/aws-lambda-rie\n"
    )
    if generated != expected:
        raise RuntimeError(
            "Pinned SAM generated Dockerfile shape changed; explicit review required"
        )
    first, instructions = generated.split("\n", 1)
    return first + "\nUSER 0:0\n" + instructions + "USER 10001:10001\n"


def install():
    from samcli.local.docker.lambda_image import LambdaImage

    if version("aws-sam-cli") != SAM_VERSION:
        raise RuntimeError("Unsupported SAM version for nonroot compatibility")
    original = LambdaImage._generate_dockerfile
    source = inspect.getsource(original).encode()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("Pinned SAM Dockerfile generator source changed")

    def generate(base_image, layers, architecture):
        return adapt_generated_dockerfile(
            base_image, layers, architecture, original(base_image, layers, architecture)
        )

    LambdaImage._generate_dockerfile = staticmethod(generate)
