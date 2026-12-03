"""Deny AWS SDK resource calls in the isolated SAM process before CLI imports.

Registry image downloads use Docker, not AWS credentials. This process-only guard
does not modify boto libraries or global Python configuration.
"""

import botocore.client


def deny_api_call(_client, _operation_name, _api_params):
    raise RuntimeError("Project 053 prohibits AWS SDK resource API calls during local validation.")


botocore.client.BaseClient._make_api_call = deny_api_call
