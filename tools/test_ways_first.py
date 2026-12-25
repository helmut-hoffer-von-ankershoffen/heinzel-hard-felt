"""Prove which way to stay is the large button of an article, and when "The facts, briefly" stands open.

Run after the build:  uv run --with playwright==1.65.2 python -m unittest tools/test_ways_first.py  Chromium and WebKit;
nothing leaves this machine. Without Playwright the tests are skipped.
"""

from __future__ import annotations

import functools
import http.server
import threading
import unittest

from tools.test_shorts_heart import ROOT, Quiet, sync_playwright

ARTICLE = "/the-usual-delay/"
INSTAGRAM, YOUTUBE, X = "https://l.instagram.com/", "https://www.youtube.com/", "https://t.co/a"
# (path, the page before, the large way, what it says or "" for the letter's own words, the facts open)
CASES = [
    (ARTICLE, INSTAGRAM, "instagram", "Follow us on Instagram", True),
    (ARTICLE, YOUTUBE, "youtube", "Follow us on YouTube", True),
    (ARTICLE, X, "newsletter", "", True),
    (ARTICLE, "", "newsletter", "", True),
    (f"{ARTICLE}?utm_source=newsletter", "", "newsletter", "", True),
    (ARTICLE, "own", "newsletter", "", False),
    (f"/de{ARTICLE}", "", "newsletter", "", True),
    (f"/de{ARTICLE}", INSTAGRAM, "instagram", "Folg uns auf Instagram", True),
    (f"/fr{ARTICLE}", "https://www.google.fr/", "newsletter", "", True),
    (f"/fr{ARTICLE}?utm_source=instagram", "", "instagram", "Suivez-nous sur Instagram", True),
    (f"/zh{ARTICLE}", YOUTUBE, "youtube", "在 YouTube 关注我们", True),
    (f"/de{ARTICLE}?utm_source=newsletter", "", "newsletter", "", True),
    (f"/de{ARTICLE}", X, "newsletter", "", True),
]
LOOK = """() => {
  const seen = ways => ({first: ways.firstElementChild.dataset.friend, large: [...ways.querySelectorAll('.fw-letter')].map(w => w.dataset.friend),
    says: ways.firstElementChild.querySelector('b').textContent, ways: [...ways.querySelectorAll('[data-friend]')].map(w => w.dataset.friend), or: !!ways.querySelector('.fw-or'),
    lines: Math.round(ways.firstElementChild.querySelector('b').getBoundingClientRect().height / parseFloat(getComputedStyle(ways.firstElementChild.querySelector('b')).lineHeight))});
  const words = [...document.querySelectorAll('.friend-end :is(h2, p, [data-friend])')].filter(e => e.getClientRects().length).map(e => e.dataset.friend || e.className || e.localName);
  // what stands between the last line above the large button and that button, by where it is on the screen
  const top = e => e.getBoundingClientRect().top, big = document.querySelector('.friend-end .fw > .fw-letter');
  const line = Math.max(...[...document.querySelectorAll('.friend-end > :is(h2, p)')].map(e => e.getBoundingClientRect().bottom));
  const between = [...document.querySelectorAll('.friend-end :is(h2, p, [data-friend])')].filter(e => e !== big && e.getClientRects().length && top(e) < top(big) && top(e) >= line - 1).map(e => e.dataset.friend || e.className);
  return {words, between, end: seen(document.querySelector('.friend-end .fw')), menu: seen(document.querySelector('.friend-in .fw')), facts: document.querySelector('details.brief').open,
    atPaint: window.__atPaint, moved: window.__moved};
}"""
# What the facts were when the first frame with them was drawn, and every move of the layout before anybody pressed.
WATCH = """localStorage.setItem('hardfelt-analytics', 'decline'); window.__moved = 0;
(function frame() { requestAnimationFrame(() => { const b = document.querySelector('details.brief'); if (b) window.__atPaint = b.open; else frame(); }); })();
try { new PerformanceObserver(list => { for (const e of list.getEntries()) window.__moved += e.value; }).observe({type: 'layout-shift', buffered: true}); } catch { window.__moved = 0; }"""


@unittest.skipUnless(sync_playwright, "needs Playwright")
class TestFirst(unittest.TestCase):
    """The large button at the end and in the menu, and the facts, by where a visitor comes from."""

    def run_in(self, engine: str) -> None:
        """Every case on a phone."""
        handler = functools.partial(Quiet, directory=str(ROOT))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        with sync_playwright() as play:
            browser = getattr(play, engine).launch()
            for path, before, large, says, facts in CASES:
                with self.subTest(engine=engine, path=path, before=before):
                    context = browser.new_context(viewport={"width": 390, "height": 664}, has_touch=True)
                    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base) and "/likes" not in route.request.url else route.abort())
                    context.add_init_script(WATCH)
                    page, thrown = context.new_page(), []
                    page.on("pageerror", lambda error, thrown=thrown: thrown.append(str(error)))
                    referer = f"{base}/" if before == "own" else before
                    page.goto(base + path, **({"referer": referer} if referer else {}))
                    page.wait_for_timeout(400)
                    page.evaluate("document.querySelector('details.friend').open = true")
                    seen = page.evaluate(LOOK)
                    self.assertEqual(thrown, [])
                    for place in ("end", "menu"):
                        self.assertEqual((seen[place]["first"], seen[place]["large"]), (large, [large]), place)
                        self.assertEqual(sorted(seen[place]["ways"]), ["instagram", "newsletter", "share", "x", "youtube"])
                        self.assertEqual(seen[place]["lines"], 1, place)
                        if says:
                            self.assertEqual(seen[place]["says"], says)
                            self.assertEqual(seen[place]["ways"][-1], "newsletter")
                    self.assertEqual(seen["end"]["or"], not says)
                    follow = ["h2", "fw-why", large, "x", *({"instagram", "youtube"} - {large}), "share", "h2", "p", "newsletter", "fw-note"]
                    letter = ["h2", "p", "newsletter", "fw-note", "fw-or", "fw-why", "x", "instagram", "youtube", "share"]
                    self.assertEqual(seen["words"], follow if says else letter)
                    self.assertEqual(seen["between"], [])
                    self.assertEqual((seen["facts"], seen["atPaint"]), (facts, facts))
                    self.assertLess(seen["moved"], 0.02)
                    context.close()
            browser.close()
        server.shutdown()
        server.server_close()

    def test_chromium(self) -> None:
        """In Chromium, which also measures what moves."""
        self.run_in("chromium")

    def test_webkit(self) -> None:
        """In WebKit."""
        self.run_in("webkit")


if __name__ == "__main__":
    unittest.main()
