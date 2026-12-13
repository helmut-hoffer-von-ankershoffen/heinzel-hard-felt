"""The choice of what a change can affect (tools/layout_select.py): python3 -m unittest tools/test_layout_select.py"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import layout_select as s  # noqa: E402


class Select(unittest.TestCase):
    """What the diff says."""

    def test_versions_and_times_do_not_count(self) -> None:
        a = '<link href="/style.css?v=aaaa1111">\n<time datetime="x">one</time>'
        b = '<link href="/style.css?v=bbbb2222">\n<time datetime="x">two</time>'
        self.assertEqual(s.plain(a), s.plain(b))

    def test_page_types(self) -> None:
        posts = {"an-article"}
        self.assertEqual(s.split("/de/shop/mug-1/"), ("/de", "/shop/mug-1/"))
        self.assertEqual(s.type_of("/an-article/", posts), "article")
        self.assertEqual(s.type_of("/shop/mug-1/", posts), "/shop/*/")
        self.assertEqual(s.type_of("/shop/cart/", posts), "/shop/cart/")
        self.assertEqual(s.type_of("/shorts/pip/1/", posts), "/shorts/*/")

    def test_changed_rules(self) -> None:
        before = ".a { color: red } @media (min-width: 1px) { .b .c { margin: 0 } }"
        self.assertEqual(s.css_reach(before, before), (set(), False))
        self.assertEqual(s.css_reach(before, before.replace("margin: 0", "margin: 1px")), ({"b", "c"}, False))
        self.assertTrue(s.css_reach(before, before + " h2 { margin: 0 }")[1])
        self.assertTrue(s.css_reach(before, before + " :root { --x: 1 }")[1])

    def test_what_is_never_drawn(self) -> None:
        for path in ("infra/shop/seed.mjs", "tools/shop_import.py", "README.md", "data/updated.yaml", "feed.xml"):
            self.assertTrue(s.UNDRAWN.search(path), path)
        for path in ("style.css", "listen.js", "i18n.json"):
            self.assertFalse(s.UNDRAWN.search(path), path)


if __name__ == "__main__":
    unittest.main()
