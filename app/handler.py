"""AWS Lambda entry point for bounded API Gateway HTTP API payload v2 events."""

import base64
import binascii
import json
import re
from dataclasses import dataclass
from typing import Any

MAX_BODY_BYTES = 4096
MAX_BASE64_CHARS = ((MAX_BODY_BYTES + 2) // 3) * 4
MAX_ITEMS = 20
MAX_QUANTITY = 100
CATALOG = (
    {"sku": "notebook", "name": "Fictional pocket notebook", "price_cents": 1299},
    {"sku": "pencil", "name": "Fictional graphite pencil", "price_cents": 199},
    {"sku": "stickers", "name": "Fictional sticker pack", "price_cents": 349},
)
ROUTES = {"/health": "GET", "/items": "GET", "/quote": "POST"}


class RequestError(Exception):
    """Expected client error with a fixed, non-reflective public explanation."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    headers: dict[str, str]
    body: bytes


def invalid_event() -> RequestError:
    return RequestError(
        400, "invalid_event", "Expected a valid HTTP API payload version 2.0 event."
    )


def decode_body(body: Any, encoded: bool) -> bytes:
    if body is None:
        if encoded:
            raise invalid_event()
        return b""
    if not isinstance(body, str):
        raise invalid_event()
    if len(body) > (MAX_BASE64_CHARS if encoded else MAX_BODY_BYTES):
        raise RequestError(413, "payload_too_large", "Request body exceeds 4096 bytes.")
    try:
        data = base64.b64decode(body, validate=True) if encoded else body.encode("utf-8")
    except (ValueError, UnicodeError, binascii.Error) as error:
        raise RequestError(400, "invalid_body", "Body encoding is invalid.") from error
    if len(data) > MAX_BODY_BYTES:
        raise RequestError(413, "payload_too_large", "Request body exceeds 4096 bytes.")
    return data


def parse_event(event: Any) -> Request:
    """Validate used v2 fields while allowing AWS's additional context metadata."""
    if not isinstance(event, dict) or event.get("version") != "2.0":
        raise invalid_event()
    context = event.get("requestContext")
    if not isinstance(context, dict) or not isinstance(context.get("http"), dict):
        raise invalid_event()
    http = context["http"]
    method = http.get("method")
    path = event.get("rawPath")
    if not isinstance(method, str) or method not in {
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "HEAD",
        "OPTIONS",
    }:
        raise invalid_event()
    if not isinstance(path, str) or not re.fullmatch(r"/[a-zA-Z0-9/_-]{0,199}", path):
        raise invalid_event()
    if http.get("path") != path:
        raise invalid_event()
    route_key = event.get("routeKey")
    if not isinstance(route_key, str) or route_key not in {"$default", f"{method} {path}"}:
        raise invalid_event()
    query = event.get("rawQueryString")
    if not isinstance(query, str) or len(query) > 1024:
        raise invalid_event()
    if query:
        raise RequestError(
            400, "unsupported_query", "These endpoints do not accept query parameters."
        )
    raw_headers = event.get("headers")
    if not isinstance(raw_headers, dict) or len(raw_headers) > 32:
        raise invalid_event()
    headers = {}
    for key, value in raw_headers.items():
        if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,64}", key):
            raise invalid_event()
        if not isinstance(value, str) or len(value) > 1024 or "\r" in value or "\n" in value:
            raise invalid_event()
        lowered = key.lower()
        if lowered in headers:
            raise invalid_event()
        headers[lowered] = value
    encoded = event.get("isBase64Encoded")
    if not isinstance(encoded, bool):
        raise invalid_event()
    return Request(method, path, headers, decode_body(event.get("body"), encoded))


def response(status: int, payload: dict, extra_headers: dict | None = None) -> dict:
    return {
        "statusCode": status,
        "headers": {
            "content-type": "application/json; charset=utf-8",
            "cache-control": "no-store",
            "x-content-type-options": "nosniff",
            **(extra_headers or {}),
        },
        "isBase64Encoded": False,
        "body": json.dumps(payload, ensure_ascii=True, separators=(",", ":"), allow_nan=False),
    }


def unique_object(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def reject_constant(_value: str):
    raise ValueError("nonfinite JSON number")


def quote(request: Request) -> dict:
    content_type = request.headers.get("content-type", "").lower().replace(" ", "")
    if content_type not in {"application/json", "application/json;charset=utf-8"}:
        raise RequestError(
            415, "unsupported_media_type", "Use application/json with UTF-8 encoding."
        )
    try:
        document = json.loads(
            request.body.decode("utf-8"),
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except (UnicodeError, ValueError, RecursionError) as error:
        raise RequestError(
            400, "invalid_json", "Body must contain one valid UTF-8 JSON document."
        ) from error
    if not isinstance(document, dict) or set(document) != {"items"}:
        raise RequestError(422, "invalid_quote", "Quote requires only an items array.")
    items = document["items"]
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_ITEMS:
        raise RequestError(422, "invalid_quote", "Provide between 1 and 20 item lines.")
    seen = set()
    catalog = {item["sku"]: item for item in CATALOG}
    lines = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"sku", "quantity"}:
            raise RequestError(422, "invalid_item", "Each line requires only sku and quantity.")
        sku = item["sku"]
        quantity = item["quantity"]
        if not isinstance(sku, str) or sku not in catalog:
            raise RequestError(422, "unknown_sku", "Every SKU must exist in the fictional catalog.")
        if sku in seen:
            raise RequestError(422, "duplicate_sku", "Combine each SKU into a single line.")
        if type(quantity) is not int or not 1 <= quantity <= MAX_QUANTITY:
            raise RequestError(
                422, "invalid_quantity", "Quantity must be an integer from 1 to 100."
            )
        seen.add(sku)
        product = catalog[sku]
        lines.append(
            {
                "sku": sku,
                "name": product["name"],
                "quantity": quantity,
                "unit_price_cents": product["price_cents"],
                "line_total_cents": quantity * product["price_cents"],
            }
        )
    return {
        "currency": "USD",
        "lines": lines,
        "total_cents": sum(line["line_total_cents"] for line in lines),
    }


def lambda_handler(event: Any, _context: Any) -> dict:
    """Return an explicit API Gateway proxy response for every expected client error."""
    try:
        request = parse_event(event)
        if request.path not in ROUTES:
            return response(404, {"error": {"code": "not_found", "message": "Route not found."}})
        expected_method = ROUTES[request.path]
        if request.method != expected_method:
            return response(
                405,
                {"error": {"code": "method_not_allowed", "message": "Method not allowed."}},
                {"allow": expected_method},
            )
        if request.method == "GET" and request.body:
            raise RequestError(
                400, "unexpected_body", "GET endpoints do not accept a request body."
            )
        if request.path == "/health":
            data = {"status": "ok", "service": "p100-053-serverless-api", "version": "1.0.0"}
        elif request.path == "/items":
            data = {"currency": "USD", "items": list(CATALOG)}
        else:
            data = quote(request)
        return response(200, {"data": data})
    except RequestError as error:
        return response(error.status, {"error": {"code": error.code, "message": error.message}})
