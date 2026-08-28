"""
Run Vanish locally with an in-memory stand-in for DynamoDB.

    python3 local_server.py        # http://127.0.0.1:8000

Used for development and for the end-to-end browser test in tests/. It calls
the exact same handler that runs in Lambda, wrapped in a Function URL-shaped
event, so routing and status codes are exercised for real.
"""

import base64
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).parent / "src"
sys.path.insert(0, str(SRC))


class FakeClientError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class FakeTable:
    """Just enough DynamoDB: conditional put, conditional delete with ALL_OLD."""

    def __init__(self):
        self.items = {}

    def put_item(self, Item, ConditionExpression=None):
        if ConditionExpression and "attribute_not_exists" in ConditionExpression:
            if Item["id"] in self.items:
                raise FakeClientError("ConditionalCheckFailedException")
        self.items[Item["id"]] = dict(Item)
        return {}

    def delete_item(self, Key, ConditionExpression=None, ReturnValues=None):
        item = self.items.pop(Key["id"], None)
        if item is None and ConditionExpression:
            raise FakeClientError("ConditionalCheckFailedException")
        return {"Attributes": item} if ReturnValues == "ALL_OLD" and item else {}

    def sweep(self):
        now = time.time()
        for k in [k for k, v in self.items.items() if v.get("expiresAt", 0) < now]:
            del self.items[k]


def load_app():
    """Import the Lambda handler with boto3 and its errors stubbed out."""
    import types

    fake_boto3 = types.ModuleType("boto3")
    table = FakeTable()
    fake_boto3.resource = lambda *a, **k: types.SimpleNamespace(Table=lambda name: table)

    fake_exc = types.ModuleType("botocore.exceptions")
    fake_exc.ClientError = FakeClientError
    fake_botocore = types.ModuleType("botocore")
    fake_botocore.exceptions = fake_exc

    sys.modules.setdefault("boto3", fake_boto3)
    sys.modules.setdefault("botocore", fake_botocore)
    sys.modules.setdefault("botocore.exceptions", fake_exc)

    import index

    return index, table


app, TABLE = load_app()


def invoke(method, path, body=None):
    event = {
        "requestContext": {"http": {"method": method, "path": path}},
        "rawPath": path,
        "body": body,
        "isBase64Encoded": False,
    }
    return app.handler(event, None)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _respond(self, result):
        body = result["body"]
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(result["statusCode"])
        for key, value in result.get("headers", {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._respond(invoke("GET", self.path.split("?")[0]))

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        self._respond(invoke("POST", self.path.split("?")[0], raw))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f"Vanish dev server on http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
