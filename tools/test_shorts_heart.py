"""Prove that a heart on a Short is given, sent and thanked for, whatever stands among the ways to stay.

Run after the build:  uv run --with playwright==1.65.2 python -m unittest tools/test_shorts_heart.py  (HEART_ROOT for
another tree). On 25 December 2026 a line of text among the ways stopped the first heart of every visit: the script ended
before the heart was sent. The built stream is opened in Chromium and WebKit; what would go to /likes is caught here and
never leaves this machine. Without Playwright the tests are skipped.
"""

from __future__ import annotations

import functools
import http.server
import os
import threading
import unittest
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROOT = Path(os.environ.get("HEART_ROOT") or Path(__file__).resolve().parent.parent)


class Quiet(http.server.SimpleHTTPRequestHandler):
    """The built site, without a word in the log and without the upgrade to https, which WebKit applies here too."""

    def log_message(self, *_: object) -> None:
        """Say nothing."""

    def do_GET(self) -> None:
        """A page without `upgrade-insecure-requests`; everything else as it lies there."""
        page = ROOT / self.path.split("?")[0].strip("/") / "index.html"
        if not self.path.split("?")[0].endswith("/") or not page.is_file():
            super().do_GET()
            return
        body = page.read_bytes().replace(b"; upgrade-insecure-requests", b"")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@unittest.skipUnless(sync_playwright, "needs Playwright")
class TestHeart(unittest.TestCase):
    """The first heart of a visit, taken back, and the second Short's; then the other places with the ways."""

    @classmethod
    def setUpClass(cls) -> None:
        """Serve the built site."""
        handler = functools.partial(Quiet, directory=str(ROOT))
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls) -> None:
        """Stop serving."""
        cls.server.shutdown()
        cls.server.server_close()

    def visit(self, engine: str, path: str) -> None:
        """One visit from nowhere known and one from Instagram, whose order of the ways is another."""
        with sync_playwright() as play:
            browser = getattr(play, engine).launch()
            for origin in ("", "https://l.instagram.com/"):
                with self.subTest(engine=engine, path=path, origin=origin):
                    self.walk(browser, path, origin)
            browser.close()

    def walk(self, browser: object, path: str, origin: str) -> None:
        """Heart, back, a second heart, the sheet and the card: everything answers and nothing throws."""
        context = browser.new_context(viewport={"width": 390, "height": 664}, has_touch=True)
        context.add_init_script("localStorage.setItem('hardfelt-analytics', 'decline')")
        sent: list[tuple[str, str]] = []
        thrown: list[str] = []

        def answer(route: object) -> None:
            request = route.request
            if not request.url.startswith(self.base):
                route.abort()
            elif "/likes" not in request.url:
                route.continue_()
            elif request.method == "POST":
                key = request.url.split("/likes/")[1]
                sent.append((key, request.post_data))
                route.fulfill(json={"key": key, "likes": int(request.post_data == "on")})
            else:
                route.fulfill(json={"version": 1, "likes": {}})

        context.route("**/*", answer)
        page = context.new_page()
        page.on("pageerror", lambda error: thrown.append(str(error)))
        page.goto(self.base + path, **({"referer": origin} if origin else {}))
        page.wait_for_timeout(700)
        hearts = page.locator(".short:not([hidden]) .short-like")
        # the Short in view: on its own page it has a neighbour before it
        here = page.locator(".short:not([hidden])").evaluate_all("all => all.findIndex(s => Math.abs(s.getBoundingClientRect().top) < 5)")
        one, two = hearts.nth(here), hearts.nth(here + 1)
        first, second = one.get_attribute("data-key"), two.get_attribute("data-key")

        one.click()
        page.wait_for_timeout(300)
        self.assertEqual(thrown, [])
        self.assertEqual(sent, [(first, "on")])
        self.assertEqual(one.get_attribute("aria-pressed"), "true")
        self.assertEqual(page.locator(".stay-thanks").count(), 1)
        self.assertEqual(page.locator(".stay-thanks .fw > *").count(), page.locator(".stay-thanks [data-friend]").count())
        self.assertTrue(all(page.locator(".stay-thanks .fw > *").evaluate_all("all => all.map(e => e.getAttribute('aria-label'))")))

        one.click()
        page.wait_for_timeout(300)
        self.assertEqual(sent[1:], [(first, "off")])
        self.assertEqual(one.get_attribute("aria-pressed"), "false")
        two.evaluate("heart => heart.click()")
        page.wait_for_timeout(300)
        self.assertEqual(sent[2:], [(second, "on")])

        for place in (".stay-sheet", ".stream-end"):
            ways = page.locator(f"{place} .fw > [data-friend]").evaluate_all("all => all.map(e => e.dataset.friend)")
            self.assertEqual(ways[0], "instagram" if origin else "newsletter")
            self.assertEqual(sorted(ways), ["instagram", "newsletter", "share", "x", "youtube"])
        page.locator(".short-stay").first.evaluate("hat => hat.click()")
        self.assertTrue(page.locator(".stay-sheet").evaluate("sheet => sheet.open"))
        card = "document.querySelector('.stay-between').content.querySelector('.fw-letter').dataset.friend"
        self.assertEqual(page.evaluate(card), "instagram")
        self.assertEqual(thrown, [])
        context.close()

    def test_chromium(self) -> None:
        """Chromium, the whole stream and one Short's own page."""
        for path in ("/shorts/", "/de/shorts/defined/1/"):
            self.visit("chromium", path)

    def test_webkit(self) -> None:
        """WebKit, the same."""
        for path in ("/shorts/", "/de/shorts/defined/1/"):
            self.visit("webkit", path)


if __name__ == "__main__":
    unittest.main()
