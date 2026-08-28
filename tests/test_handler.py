"""Unit tests for the Lambda handler, run against the in-memory table."""

import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from local_server import TABLE, app, invoke  # noqa: E402


def body(result):
    return json.loads(result["body"])


class VanishHandlerTests(unittest.TestCase):
    def setUp(self):
        TABLE.items.clear()

    def create(self, ciphertext="iv.ct", ttl_hours=1):
        return invoke("POST", "/api/secrets", json.dumps({"ciphertext": ciphertext, "ttlHours": ttl_hours}))

    def test_index_is_served(self):
        res = invoke("GET", "/")
        self.assertEqual(res["statusCode"], 200)
        self.assertIn("text/html", res["headers"]["Content-Type"])
        self.assertIn("Vanish", res["body"])

    def test_security_headers_present(self):
        res = invoke("GET", "/")
        self.assertEqual(res["headers"]["X-Frame-Options"], "DENY")
        self.assertEqual(res["headers"]["Referrer-Policy"], "no-referrer")
        self.assertEqual(res["headers"]["Cache-Control"], "no-store")

    def test_create_returns_id_and_expiry(self):
        res = self.create()
        self.assertEqual(res["statusCode"], 201)
        data = body(res)
        self.assertEqual(len(data["id"]), 22)
        self.assertGreater(data["expiresAt"], time.time())

    def test_secret_reads_exactly_once(self):
        secret_id = body(self.create("iv.hello"))["id"]

        first = invoke("POST", f"/api/secrets/{secret_id}")
        self.assertEqual(first["statusCode"], 200)
        self.assertEqual(body(first)["ciphertext"], "iv.hello")

        second = invoke("POST", f"/api/secrets/{secret_id}")
        self.assertEqual(second["statusCode"], 404)

    def test_unknown_id_is_404_with_identical_message(self):
        burned = body(invoke("POST", "/api/secrets/doesnotexist1234567890"))
        secret_id = body(self.create())["id"]
        invoke("POST", f"/api/secrets/{secret_id}")
        reread = body(invoke("POST", f"/api/secrets/{secret_id}"))
        # Same wording for "never existed" and "already opened" so the endpoint
        # cannot be used to probe which ids are real.
        self.assertEqual(burned["error"], reread["error"])

    def test_expired_item_is_refused_even_before_ttl_sweep(self):
        secret_id = body(self.create())["id"]
        TABLE.items[secret_id]["expiresAt"] = int(time.time()) - 5
        res = invoke("POST", f"/api/secrets/{secret_id}")
        self.assertEqual(res["statusCode"], 404)
        self.assertNotIn(secret_id, TABLE.items)  # still burned on the way out

    def test_get_on_burn_endpoint_does_not_destroy(self):
        # Chat clients and crawlers prefetch links with GET. Burning is POST-only
        # so an unfurl preview can never consume someone's secret.
        secret_id = body(self.create())["id"]
        res = invoke("GET", f"/api/secrets/{secret_id}")
        self.assertEqual(res["statusCode"], 404)
        self.assertIn(secret_id, TABLE.items)
        self.assertEqual(invoke("POST", f"/api/secrets/{secret_id}")["statusCode"], 200)

    def test_share_page_is_served_for_pretty_links(self):
        res = invoke("GET", "/s/abc123")
        self.assertEqual(res["statusCode"], 200)
        self.assertIn("Reveal", res["body"])

    def test_rejects_missing_ciphertext(self):
        res = invoke("POST", "/api/secrets", json.dumps({"ttlHours": 1}))
        self.assertEqual(res["statusCode"], 400)

    def test_rejects_malformed_json(self):
        res = invoke("POST", "/api/secrets", "{not json")
        self.assertEqual(res["statusCode"], 400)

    def test_rejects_oversized_payload(self):
        res = self.create("x" * (app.MAX_CIPHERTEXT_BYTES + 1))
        self.assertEqual(res["statusCode"], 413)

    def test_rejects_ttl_outside_bounds(self):
        self.assertEqual(self.create(ttl_hours=0)["statusCode"], 400)
        self.assertEqual(self.create(ttl_hours=10_000)["statusCode"], 400)
        self.assertEqual(self.create(ttl_hours="soon")["statusCode"], 400)

    def test_ids_are_unique_and_url_safe(self):
        ids = {body(self.create())["id"] for _ in range(200)}
        self.assertEqual(len(ids), 200)
        for value in ids:
            self.assertRegex(value, r"^[A-Za-z0-9_-]{22}$")

    def test_healthz(self):
        self.assertEqual(invoke("GET", "/healthz")["statusCode"], 200)

    def test_unknown_route(self):
        self.assertEqual(invoke("GET", "/admin")["statusCode"], 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
