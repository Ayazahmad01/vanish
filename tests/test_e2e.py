"""
End-to-end test: a real Chromium browser drives the real UI against the real
handler. Verifies that a secret round-trips through browser-side AES-GCM and
that the link genuinely dies after one use.

    pip install playwright && playwright install chromium
    python3 tests/test_e2e.py
"""

import os
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from local_server import Handler, TABLE  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

PORT = 8731
BASE = f"http://127.0.0.1:{PORT}"
SECRET = "AKIA-EXAMPLE-NOT-REAL / p@ssw0rd with ünicode ✓\nsecond line"

failures = []


def check(label, condition):
    print(("  PASS  " if condition else "  FAIL  ") + label)
    if not condition:
        failures.append(label)


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.3)

    with sync_playwright() as pw:
        chrome = os.environ.get("CHROME_PATH")
        browser = pw.chromium.launch(**({"executable_path": chrome} if chrome else {}))
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        print("\nCreate flow")
        page.goto(BASE + "/")
        page.fill("#secret", SECRET)
        page.select_option("#ttl", "1")
        page.click("#create-btn")
        page.wait_for_selector("#create-out.show", timeout=10000)
        link = page.inner_text("#link")
        check("link is generated", link.startswith(BASE + "/s/"))
        check("key is carried in the URL fragment", "#" in link and len(link.split("#")[1]) >= 40)
        check("textarea is cleared after send", page.input_value("#secret") == "")

        stored = list(TABLE.items.values())
        check("exactly one item stored", len(stored) == 1)
        blob = stored[0]["ciphertext"] if stored else ""
        check("server holds no plaintext", "p@ssw0rd" not in blob and "AKIA-EXAMPLE" not in blob)
        check("server holds no key", stored and link.split("#")[1] not in str(stored[0]))
        check("stored payload is iv.ciphertext", blob.count(".") == 1)

        print("\nRead flow")
        page.goto(link)
        page.wait_for_selector("#burn-btn", timeout=10000)
        check("gate shown before reveal", page.is_visible("#gate"))
        page.click("#burn-btn")
        page.wait_for_selector("#revealed:not(.hidden)", timeout=10000)
        check("decrypted plaintext matches original", page.inner_text("#plaintext") == SECRET)
        check("item removed from the table", len(TABLE.items) == 0)
        check("key scrubbed from the address bar", "#" not in page.url)

        print("\nSecond open")
        page2 = browser.new_page()
        page2.goto(link)
        page2.click("#burn-btn")
        page2.wait_for_selector("#read-err:not(.hidden)", timeout=10000)
        check("second open is refused", "already opened" in page2.inner_text("#read-err"))
        check("no secret rendered on refusal", not page2.is_visible("#revealed"))

        print("\nTampering")
        good_id = None
        page.goto(BASE + "/")
        page.fill("#secret", "another secret")
        page.click("#create-btn")
        page.wait_for_selector("#create-out.show", timeout=10000)
        tampered = page.inner_text("#link")
        good_id = tampered.split("/s/")[1].split("#")[0]
        wrong_key = "A" * 43
        page.goto(f"{BASE}/s/{good_id}#{wrong_key}")
        page.click("#burn-btn")
        page.wait_for_selector("#read-err:not(.hidden)", timeout=10000)
        check("wrong key fails to decrypt", "Decryption failed" in page.inner_text("#read-err"))
        check("secret is still consumed on a failed attempt", len(TABLE.items) == 0)

        print("\nMissing key")
        page.goto(BASE + "/")
        page.fill("#secret", "third secret")
        page.click("#create-btn")
        page.wait_for_selector("#create-out.show", timeout=10000)
        keyless = page.inner_text("#link").split("#")[0]
        page.goto(keyless)
        page.wait_for_selector("#read-err:not(.hidden)", timeout=10000)
        check("keyless link warns instead of burning", "missing its decryption key" in page.inner_text("#read-err"))
        check("keyless visit does not consume the secret", len(TABLE.items) == 1)

        check("no uncaught javascript errors", not errors)
        if errors:
            print("    " + "\n    ".join(errors))

        browser.close()
    server.shutdown()

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED: " + "; ".join(failures))
        sys.exit(1)
    print("All end-to-end checks passed.")


if __name__ == "__main__":
    main()
