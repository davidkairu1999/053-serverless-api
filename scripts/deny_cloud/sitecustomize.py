"""Deny AWS SDK resource calls in the isolated SAM process before CLI imports.

Registry image downloads use Docker, not AWS credentials. This process-only guard
does not modify boto libraries or global Python configuration.
"""

import os

import botocore.client
from nonroot_build import install


def deny_api_call(_client, _operation_name, _api_params):
    raise RuntimeError("Project 053 prohibits AWS SDK resource API calls during local validation.")


botocore.client.BaseClient._make_api_call = deny_api_call

# Both safeguards are process-local. Refuse startup if the pinned compatibility
# integration no longer matches; never silently continue with altered semantics.
try:
    install()
except Exception:
    os.write(2, b"Project 053 SAM compatibility guard refused startup.\n")
    os._exit(78)
