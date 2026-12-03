#!/usr/bin/env python3
"""Actual pure-handler demonstration; explicitly not container/runtime evidence."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.handler import lambda_handler  # noqa: E402


def event(path, method="GET", body=None):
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


def main():
    print("Project 053 — actual Python handler demonstration with fictional data")
    print("Scope: direct handler calls; this is not Lambda runtime emulation or AWS deployment.")
    cases = [
        ("GET /health", event("/health")),
        ("GET /items", event("/items")),
        (
            "POST /quote: 2 notebooks + 3 pencils",
            event(
                "/quote",
                "POST",
                '{"items":[{"sku":"notebook","quantity":2},{"sku":"pencil","quantity":3}]}',
            ),
        ),
        (
            "POST /quote: boolean quantity",
            event("/quote", "POST", '{"items":[{"sku":"pencil","quantity":true}]}'),
        ),
        ("POST /quote: 4097-byte body", event("/quote", "POST", "x" * 4097)),
        ("Invalid v1 event", {"version": "1.0"}),
    ]
    for label, payload in cases:
        result = lambda_handler(payload, None)
        print(f"\n{label} -> {result['statusCode']}")
        print(json.dumps(json.loads(result["body"]), sort_keys=True))
    print(
        "\nRuntime emulation and SAM HTTP routing evidence: pending separate Docker verification."
    )
    print("Reserved local DynamoDB-compatible adapter: unimplemented; personal learning pending.")


if __name__ == "__main__":
    main()
