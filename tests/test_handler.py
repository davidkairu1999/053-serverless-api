"""Behavioral tests for the public event boundary and exact fictional quote arithmetic."""

import base64
import json
from copy import deepcopy

import pytest

from app.handler import MAX_BODY_BYTES, decode_body, lambda_handler


def event(path="/health", method="GET", body=None, encoded=False, headers=None):
    return {
        "version": "2.0",
        "routeKey": f"{method} {path}",
        "rawPath": path,
        "rawQueryString": "",
        "headers": headers or {"content-type": "application/json"},
        "requestContext": {"http": {"method": method, "path": path}},
        "body": body,
        "isBase64Encoded": encoded,
    }


def invoke(value):
    result = lambda_handler(value, None)
    assert set(result) == {"statusCode", "headers", "body", "isBase64Encoded"}
    assert type(result["statusCode"]) is int
    assert result["isBase64Encoded"] is False
    assert result["headers"]["content-type"] == "application/json; charset=utf-8"
    assert result["headers"]["cache-control"] == "no-store"
    assert result["headers"]["x-content-type-options"] == "nosniff"
    payload = json.loads(result["body"])
    assert set(payload) == ({"data"} if result["statusCode"] < 400 else {"error"})
    if "error" in payload:
        assert set(payload["error"]) == {"code", "message"}
    return result["statusCode"], payload


def test_health_and_fictional_catalog():
    status, payload = invoke(event())
    assert status == 200
    assert payload["data"]["status"] == "ok"
    status, payload = invoke(event("/items"))
    assert status == 200
    assert payload["data"]["currency"] == "USD"
    assert [(item["sku"], item["price_cents"]) for item in payload["data"]["items"]] == [
        ("notebook", 1299),
        ("pencil", 199),
        ("stickers", 349),
    ]


@pytest.mark.parametrize("encoded", [False, True])
def test_exact_quote_from_text_or_base64(encoded):
    body = json.dumps(
        {"items": [{"sku": "notebook", "quantity": 2}, {"sku": "pencil", "quantity": 3}]}
    )
    if encoded:
        body = base64.b64encode(body.encode()).decode()
    status, payload = invoke(event("/quote", "POST", body, encoded))
    assert status == 200
    assert payload["data"]["total_cents"] == 3195
    assert payload["data"]["lines"][0]["line_total_cents"] == 2598
    assert payload["data"]["lines"][1]["line_total_cents"] == 597


@pytest.mark.parametrize("quantity", [1, 100])
def test_quantity_inclusive_boundaries(quantity):
    status, payload = invoke(
        event("/quote", "POST", json.dumps({"items": [{"sku": "notebook", "quantity": quantity}]}))
    )
    assert status == 200
    assert payload["data"]["total_cents"] == quantity * 1299


@pytest.mark.parametrize("value", [None, [], "event", 1, True, {}, {"version": "1.0"}])
def test_non_v2_events(value):
    assert invoke(value)[0] == 400


@pytest.mark.parametrize(
    "key",
    [
        "version",
        "routeKey",
        "rawPath",
        "rawQueryString",
        "headers",
        "requestContext",
        "isBase64Encoded",
    ],
)
def test_required_envelope_fields(key):
    value = event()
    del value[key]
    assert invoke(value)[0] == 400


@pytest.mark.parametrize("context", [None, [], {}, {"http": None}, {"http": []}, {"http": {}}])
def test_malformed_request_context(context):
    value = event()
    value["requestContext"] = context
    assert invoke(value)[0] == 400


@pytest.mark.parametrize("method", [None, [], "get", "CONNECT", 12])
def test_invalid_http_method(method):
    value = event()
    value["requestContext"]["http"]["method"] = method
    assert invoke(value)[0] == 400


@pytest.mark.parametrize(
    "path",
    [None, [], "health", "/health?x=1", "/health#x", "/a%2fb", "/hello\x00", "/" + "x" * 200],
)
def test_invalid_path(path):
    value = event()
    value["rawPath"] = path
    assert invoke(value)[0] == 400


def test_context_path_cannot_disagree_with_raw_path():
    value = event()
    value["requestContext"]["http"]["path"] = "/quote"
    assert invoke(value)[0] == 400


@pytest.mark.parametrize("route", [None, [], {}, "GET /different", 3])
def test_invalid_route_key(route):
    value = event()
    value["routeKey"] = route
    assert invoke(value)[0] == 400


def test_default_route_key_and_additional_aws_context_are_supported():
    value = event()
    value["routeKey"] = "$default"
    value["requestContext"]["accountId"] = "000000000000"
    value["cookies"] = ["fictional=value"]
    original = deepcopy(value)
    assert invoke(value)[0] == 200
    assert value == original


@pytest.mark.parametrize("query", [None, [], "x=1", "x" * 1025])
def test_query_parameters_rejected(query):
    value = event()
    value["rawQueryString"] = query
    assert invoke(value)[0] == 400


@pytest.mark.parametrize(
    "headers",
    [
        None,
        [],
        {"x": 3},
        {3: "value"},
        {"bad key": "value"},
        {"x": "bad\rheader"},
        {"x": "bad\nheader"},
        {"x": "x" * 1025},
        {"x": "a", "X": "b"},
        {str(i): "x" for i in range(33)},
    ],
)
def test_malformed_headers(headers):
    value = event()
    value["headers"] = headers
    assert invoke(value)[0] == 400


@pytest.mark.parametrize("encoded", [None, 0, 1, "false", [], {}])
def test_base64_flag_is_strict_boolean(encoded):
    value = event()
    value["isBase64Encoded"] = encoded
    assert invoke(value)[0] == 400


@pytest.mark.parametrize(
    "body,encoded",
    [
        (None, True),
        ({}, False),
        ([], False),
        (3, False),
        ("!bad", True),
        ("é", True),
        ("\ud800", False),
    ],
)
def test_malformed_body_encoding(body, encoded):
    assert invoke(event("/quote", "POST", body, encoded))[0] == 400


@pytest.mark.parametrize(
    "body,encoded",
    [
        ("x" * 4097, False),
        ("é" * 2049, False),
        (base64.b64encode(b"x" * 4097).decode(), True),
        ("A" * 5465, True),
    ],
)
def test_body_size_limit_before_json_parsing(body, encoded):
    status, payload = invoke(event("/quote", "POST", body, encoded))
    assert status == 413
    assert payload["error"]["code"] == "payload_too_large"


def test_exact_byte_limit_and_missing_body():
    assert len(decode_body("é" * 2048, False)) == MAX_BODY_BYTES
    assert len(decode_body(base64.b64encode(b"x" * 4096).decode(), True)) == MAX_BODY_BYTES
    value = event()
    del value["body"]
    assert invoke(value)[0] == 200


@pytest.mark.parametrize(
    "body",
    [
        "",
        "{",
        "{}{}",
        '{"items":NaN}',
        '{"items":Infinity}',
        '{"items":[],"items":[]}',
        '{"items":[{"sku":"pencil","quantity":1,"quantity":2}]}',
    ],
)
def test_invalid_json_is_rejected(body):
    status, payload = invoke(event("/quote", "POST", body))
    assert status == 400
    assert payload["error"]["code"] == "invalid_json"


def test_invalid_utf8_in_base64_body():
    status, _ = invoke(event("/quote", "POST", base64.b64encode(b"\xff").decode(), True))
    assert status == 400


@pytest.mark.parametrize(
    "content_type",
    [None, "text/plain", "application/json;charset=latin1", "application/json;evil=1"],
)
def test_quote_media_type(content_type):
    value = event("/quote", "POST", "{}")
    value["headers"] = {} if content_type is None else {"content-type": content_type}
    assert invoke(value)[0] == 415


def test_utf8_content_type_and_mixed_case_header_name():
    body = '{"items":[{"sku":"pencil","quantity":1}]}'
    assert (
        invoke(
            event(
                "/quote", "POST", body, headers={"Content-Type": "Application/JSON; charset=UTF-8"}
            )
        )[0]
        == 200
    )


@pytest.mark.parametrize(
    "document",
    [
        None,
        [],
        True,
        {},
        {"items": [], "currency": "USD"},
        {"items": None},
        {"items": []},
        {"items": [{}] * 21},
    ],
)
def test_quote_document_shape(document):
    assert invoke(event("/quote", "POST", json.dumps(document)))[0] == 422


@pytest.mark.parametrize(
    "item",
    [
        None,
        [],
        {},
        {"sku": "pencil"},
        {"sku": "pencil", "quantity": 1, "price_cents": 1},
        {"sku": [], "quantity": 1},
        {"sku": "missing", "quantity": 1},
    ],
)
def test_quote_item_shape_and_catalog_allowlist(item):
    assert invoke(event("/quote", "POST", json.dumps({"items": [item]})))[0] == 422


@pytest.mark.parametrize("quantity", [None, True, False, 0, -1, 101, 1.0, "1", [], {}])
def test_quantity_rejects_nonintegers_and_out_of_bounds(quantity):
    assert (
        invoke(
            event(
                "/quote", "POST", json.dumps({"items": [{"sku": "pencil", "quantity": quantity}]})
            )
        )[0]
        == 422
    )


def test_duplicate_skus_are_not_silently_double_counted():
    body = json.dumps({"items": [{"sku": "pencil", "quantity": 1}] * 2})
    status, payload = invoke(event("/quote", "POST", body))
    assert status == 422
    assert payload["error"]["code"] == "duplicate_sku"


def test_unknown_route_and_disallowed_method_are_distinct():
    assert invoke(event("/missing"))[0] == 404
    assert invoke(event("/health", "POST"))[0] == 405
    assert lambda_handler(event("/quote", "GET"), None)["headers"]["allow"] == "POST"


def test_get_body_is_rejected_and_error_does_not_reflect_contents():
    result = lambda_handler(event(body="synthetic-do-not-reflect"), None)
    assert result["statusCode"] == 400
    assert "synthetic-do-not-reflect" not in result["body"]


def test_maximum_catalog_quote_uses_exact_cents():
    body = json.dumps(
        {"items": [{"sku": sku, "quantity": 100} for sku in ["notebook", "pencil", "stickers"]]}
    )
    status, payload = invoke(event("/quote", "POST", body))
    assert status == 200
    assert payload["data"]["total_cents"] == 184700


def test_deep_json_is_rejected_without_an_uncaught_recursion_error():
    body = "[" * 1500 + "]" * 1500
    assert invoke(event("/quote", "POST", body))[0] in {400, 422}
