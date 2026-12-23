"""No sign of ours turns into a small blue picture on an iPhone (signs.py).

Run:  python3 -m unittest tools/test_signs.py  (standard library only; the built pages are read as they stand)
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import signs  # noqa: E402


class AsText(unittest.TestCase):
    """Only the words of a page change, once."""

    def test_the_arrow_in_a_link(self) -> None:
        self.assertEqual(signs.as_text('<a href="/x">Etsy ↗</a>'), '<a href="/x">Etsy ↗\ufe0e</a>')

    def test_twice_is_once(self) -> None:
        once = signs.as_text("<p>↗ and ↩</p>")
        self.assertEqual(signs.as_text(once), once)

    def test_an_arrow_with_one_look_stays(self) -> None:
        self.assertEqual(signs.as_text("<p>More →</p>"), "<p>More →</p>")

    def test_not_in_attributes_scripts_or_the_title(self) -> None:
        page = '<title>Up ↗</title><script type="application/ld+json">{"name": "Up ↗"}</script><!-- ↗ --><img alt="Up ↗">'
        self.assertEqual(signs.as_text(page), page)

    def test_the_built_pages(self) -> None:
        """Every page the build wrote has it, and no feed."""
        for page in ("index.html", "de/index.html", "fr/shorts/index.html", "zh/about/index.html", "404.html"):
            text = (ROOT / page).read_text(encoding="utf-8")
            self.assertEqual(signs.as_text(text), text, page)
        self.assertIn("↗\ufe0e", (ROOT / "index.html").read_text(encoding="utf-8"))
        for feed in ("feed.xml", "shorts/atom.xml", "de/shorts/atom.xml"):
            self.assertNotIn("\ufe0e", (ROOT / feed).read_text(encoding="utf-8"), feed)


if __name__ == "__main__":
    unittest.main()
