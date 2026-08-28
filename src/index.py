"""
Vanish - one-time, zero-knowledge secret links.

A single AWS Lambda behind a Function URL serves both the static UI and the
JSON API. Ciphertext lives in DynamoDB; the decryption key never leaves the
browser (it rides in the URL fragment, which is not sent to the server).

Reads are destructive: a conditional DeleteItem with ReturnValues=ALL_OLD
returns the payload and removes it in one atomic operation, so two concurrent
readers can never both win.
"""

import base64
import json
import os
import secrets
import time

import boto3
from botocore.exceptions import ClientError

TABLE_NAME = os.environ.get("TABLE_NAME", "vanish-secrets")
MAX_CIPHERTEXT_BYTES = int(os.environ.get("MAX_CIPHERTEXT_BYTES", 96 * 1024))
MAX_TTL_HOURS = int(os.environ.get("MAX_TTL_HOURS", 168))  # 7 days
DEFAULT_TTL_HOURS = 24

_ddb = boto3.resource("dynamodb")
_table = _ddb.Table(TABLE_NAME)

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "index.html"), "r", encoding="utf-8") as fh:
    _INDEX_HTML = fh.read()

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
        "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'"
    ),
}


def _json(status, body, extra_headers=None):
    headers = {"Content-Type": "application/json", **SECURITY_HEADERS}
    if extra_headers:
        headers.update(extra_headers)
    return {
        "statusCode": status,
        "headers": headers,
        "body": json.dumps(body),
    }


def _new_id():
    """22 chars of URL-safe randomness (~128 bits)."""
    return base64.urlsafe_b64encode(secrets.token_bytes(16)).decode().rstrip("=")


def _route(event):
    ctx = event.get("requestContext", {}).get("http", {})
    method = ctx.get("method", "GET").upper()
    path = ctx.get("path") or event.get("rawPath") or "/"
    return method, path.rstrip("/") or "/"


def _body(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8", "replace")
    return json.loads(raw)


def create_secret(event):
    try:
        payload = _body(event)
    except (ValueError, UnicodeDecodeError):
        return _json(400, {"error": "Body must be valid JSON."})

    ciphertext = payload.get("ciphertext")
    if not isinstance(ciphertext, str) or not ciphertext:
        return _json(400, {"error": "Field 'ciphertext' is required."})
    if len(ciphertext.encode("utf-8")) > MAX_CIPHERTEXT_BYTES:
        return _json(413, {"error": f"Secret exceeds {MAX_CIPHERTEXT_BYTES // 1024} KB."})

    try:
        ttl_hours = float(payload.get("ttlHours", DEFAULT_TTL_HOURS))
    except (TypeError, ValueError):
        return _json(400, {"error": "Field 'ttlHours' must be a number."})
    if not 0 < ttl_hours <= MAX_TTL_HOURS:
        return _json(400, {"error": f"'ttlHours' must be between 0 and {MAX_TTL_HOURS}."})

    secret_id = _new_id()
    expires_at = int(time.time() + ttl_hours * 3600)

    # The server stores only opaque ciphertext. No key, no plaintext, no logging
    # of either -- there is nothing here to leak.
    _table.put_item(
        Item={"id": secret_id, "ciphertext": ciphertext, "expiresAt": expires_at},
        ConditionExpression="attribute_not_exists(id)",
    )
    return _json(201, {"id": secret_id, "expiresAt": expires_at})


def burn_secret(secret_id):
    if not secret_id or len(secret_id) > 64:
        return _json(404, {"error": "This link is invalid, already opened, or expired."})

    try:
        # Atomic read-and-destroy. Whoever wins the delete gets the payload;
        # everyone else gets a 404. No read-then-delete race window.
        result = _table.delete_item(
            Key={"id": secret_id},
            ConditionExpression="attribute_exists(id)",
            ReturnValues="ALL_OLD",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return _json(404, {"error": "This link is invalid, already opened, or expired."})
        raise

    item = result.get("Attributes") or {}

    # DynamoDB TTL deletes lazily (typically within 48h), so an item can outlive
    # its own expiry. Enforce the deadline here instead of trusting the sweeper.
    if int(item.get("expiresAt", 0)) < int(time.time()):
        return _json(404, {"error": "This link is invalid, already opened, or expired."})

    return _json(200, {"ciphertext": item.get("ciphertext", "")})


def handler(event, context):
    method, path = _route(event)

    if path == "/" and method == "GET":
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "text/html; charset=utf-8", **SECURITY_HEADERS},
            "body": _INDEX_HTML,
        }

    if path == "/healthz" and method == "GET":
        return _json(200, {"ok": True})

    if path == "/api/secrets" and method == "POST":
        return create_secret(event)

    if path.startswith("/api/secrets/") and method == "POST":
        return burn_secret(path.rsplit("/", 1)[-1])

    if path.startswith("/s/") and method == "GET":
        # Pretty link. The page is identical; the browser reads the id and key
        # from the URL itself and calls the burn endpoint on a click.
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "text/html; charset=utf-8", **SECURITY_HEADERS},
            "body": _INDEX_HTML,
        }

    return _json(404, {"error": "Not found."})
