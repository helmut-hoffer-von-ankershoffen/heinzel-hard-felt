"""Whoever closes "Become a friend" with the letter's form open finds all the ways there the next time, not the form, and what
was opened before comes back by a press on the letter; the same in the Shorts' sheet. In WebKit and Chromium; nothing is sent.

    uv run -q --with playwright==1.65.2 python -m unittest tools.test_friend_again
"""

import functools
import http.server
import threading
import unittest
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
FORM = "<!doctype html><input type=email>"
SEEN = """root => { const card = document.querySelector(root); const seen = e => !!e && e.getClientRects().length > 0;
  return { ways: [...card.querySelectorAll('.fw > [data-friend]')].filter(seen).length, form: seen(card.querySelector('.fw-form')),
           frames: card.querySelectorAll('.fw-form iframe').length }; }"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def do_GET(self) -> None:
        """A page without `upgrade-insecure-requests`: WebKit applies it to a local http server too."""
        file = Path(self.translate_path(self.path.split("?")[0]))
        page = file / "index.html" if file.is_dir() else file
        if page.suffix != ".html" or not page.is_file():
            super().do_GET()
            return
        body = page.read_bytes().replace(b"upgrade-insecure-requests", b"")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: object) -> None:
        """Say nothing."""


class FriendAgain(unittest.TestCase):
    def setUp(self) -> None:
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def twice(self, page: Page, card: str, opener: str, shut: str) -> None:
        ways = 0
        for turn in (1, 2, 3):
            page.locator(opener).first.click()
            page.wait_for_timeout(400)
            first = page.evaluate(SEEN, card)
            ways = ways or first["ways"]
            self.assertFalse(first["form"], f"{card}: the form stands there at opening {turn}")
            self.assertGreaterEqual(ways, 4, f"{card}: too few ways")
            self.assertEqual(ways, first["ways"], f"{card}: not all the ways at opening {turn}")
            page.locator(f"{card} a[data-friend='newsletter']").click()
            page.wait_for_timeout(700)
            then = page.evaluate(SEEN, card)
            self.assertTrue(then["form"], f"{card}: no form after the press, opening {turn}")
            self.assertEqual(then["frames"], 1, f"{card}: the form is made once")
            if shut == "Escape":
                page.evaluate("document.activeElement?.blur()")
                page.keyboard.press("Escape")
            else:
                page.locator(shut).first.click()
            page.wait_for_timeout(400)

    def test_all_ways_again(self) -> None:
        with sync_playwright() as pw:
            for engine in (pw.webkit, pw.chromium):
                browser = engine.launch()
                for width, height in ((390, 664), (744, 1000)):
                    context = browser.new_context(viewport={"width": width, "height": height}, has_touch=True)
                    page = context.new_page()
                    errors: list[str] = []
                    page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                    page.route("**/*substack.com/**", lambda r: r.fulfill(body=FORM, content_type="text/html"))
                    page.route("**/likes**", lambda r: r.abort())
                    page.add_init_script("try { localStorage.setItem('hardfelt-analytics', 'denied') } catch {}")
                    with self.subTest(engine=engine.name, width=width, where="article"):
                        page.goto(f"{self.base}/the-bystander-never-agreed/")
                        page.wait_for_timeout(700)
                        if page.locator(".consent-decline").is_visible():
                            page.locator(".consent-decline").click()
                        self.twice(page, "details.friend", "details.friend > summary", "details.friend > summary")
                    with self.subTest(engine=engine.name, width=width, where="shorts"):
                        page.goto(f"{self.base}/shorts/")
                        page.wait_for_timeout(2500)
                        if page.locator(".consent-decline").is_visible():
                            page.locator(".consent-decline").click()
                        self.twice(page, "dialog.stay-sheet", ".short-stay", ".stay-close")
                    self.assertEqual([], errors)
                    context.close()
                browser.close()


if __name__ == "__main__":
    unittest.main()
