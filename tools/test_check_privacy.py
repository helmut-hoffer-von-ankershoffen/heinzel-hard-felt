"""Prove that tools/check_privacy.py fails when the privacy notice falls behind the site.

Run:  python3 -m unittest tools/test_check_privacy.py  (after the build; standard library only). Each test breaks a
small copy of the site the way it breaks in real life and asserts that the check says so.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_privacy as cp


class TestPrivacy(unittest.TestCase):
    """The notice in four languages, the home page, the scripts, the Workers and the list, in a folder of their own."""

    def setUp(self) -> None:
        """Copy what the check reads."""
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name)
        files = [f"{folder}/index.html" for folder in cp.PAGES.values()]
        files += ["index.html", "data/shop.json", str(cp.LIST), *(p.name for p in cp.ROOT.glob("*.js"))]
        files += [str(p.relative_to(cp.ROOT)) for p in (cp.ROOT / "infra").glob("*/*.mjs")]
        files += [str(p.relative_to(cp.ROOT)) for p in (cp.ROOT / "infra").glob("*/*/*.mjs")]
        for name in files:
            if "node_modules" not in name:
                (self.root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(cp.ROOT / name, self.root / name)

    def change(self, name: str, old: str, new: str) -> None:
        """Replace a text that must be there."""
        path = self.root / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), encoding="utf-8")

    def found(self) -> str:
        """The problems of the copy, as one text."""
        return "\n".join(cp.problems(self.root))

    def test_the_site_as_it_is(self) -> None:
        """The real tree passes, and so does the copy."""
        self.assertEqual(cp.problems(), [])
        self.assertEqual(self.found(), "")

    def test_the_provider_of_the_ai_is_not_named(self) -> None:
        """The case of 22 December 2026: an AI answered the letters and the notice did not say whose."""
        self.change("de/privacy/index.html", "Anthropic", "ein Anbieter")
        self.assertIn("de/privacy/index.html: does not name Anthropic", self.found())
        self.assertNotIn("fr/privacy", self.found())

    def test_a_name_in_the_footer_does_not_count(self) -> None:
        """The footer links Etsy on every page; the notice must say it itself."""
        path = self.root / "privacy/index.html"
        head, footer = path.read_text(encoding="utf-8").split("<footer", 1)
        path.write_text(head.replace("Etsy", "another shop") + "<footer" + footer, encoding="utf-8")
        self.assertIn("Etsy", footer)
        self.assertIn("privacy/index.html: does not name Etsy", self.found())

    def test_a_new_service_in_the_list(self) -> None:
        """A service is listed and nobody wrote it into the notice."""
        path = self.root / cp.LIST
        known = json.loads(path.read_text(encoding="utf-8"))
        known["services"].append({"name": "Postbote GmbH", "does": "carries the mail"})
        path.write_text(json.dumps(known), encoding="utf-8")
        self.assertEqual(self.found().count("does not name Postbote GmbH"), 4)

    def test_a_page_loads_from_a_new_host(self) -> None:
        """An embedded player, a picture or a style sheet from elsewhere."""
        for tag in (
            '<iframe src="https://player.example.org/1"></iframe>',
            '<img srcset="/a.png 1x, https://player.example.org/b.png 2x">',
            '<link rel="stylesheet" href="https://player.example.org/s.css">',
        ):
            with self.subTest(tag=tag):
                self.change("index.html", "</main>", f"{tag}</main>")
                self.assertIn("player.example.org belongs to no service", self.found())
                self.change("index.html", tag, "")

    def test_a_plain_link_in_the_text_is_no_service(self) -> None:
        """An article may link any source."""
        self.change("index.html", "</main>", '<a href="https://source.example.org/">a source</a></main>')
        self.assertEqual(self.found(), "")

    def test_a_script_or_a_worker_calls_a_new_host(self) -> None:
        """Code that talks to somebody new; a comment that only mentions an address is none."""
        for name in ("stats.js", "infra/letters/send/send.mjs"):
            with self.subTest(name=name):
                path = self.root / name
                path.write_text(path.read_text(encoding="utf-8") + "\n// see https://docs.example.org/\n", encoding="utf-8")
                self.assertEqual(self.found(), "")
                path.write_text(path.read_text(encoding="utf-8") + '\nfetch("https://api.example.org/v1");\n', encoding="utf-8")
                self.assertIn(f"{name}: api.example.org belongs to no service", self.found())
                self.change(name, '\nfetch("https://api.example.org/v1");\n', "")

    def test_a_new_entry_in_the_browser(self) -> None:
        """A script keeps something more; a longer name does not stand for a shorter one."""
        path = self.root / "theme.js"
        path.write_text(path.read_text(encoding="utf-8") + '\nlocalStorage.setItem("hardfelt-lis", "1");\n', encoding="utf-8")
        self.assertEqual(self.found().count("does not name hardfelt-lis,"), 4)

    def test_the_shop_is_shut(self) -> None:
        """With the shop shut its section is gone, and Fourthwall need not be named."""
        self.change("data/shop.json", '"open": true', '"open": false')
        for folder in cp.PAGES.values():
            self.change(f"{folder}/index.html", "Fourthwall", "")
        self.assertNotIn("does not name Fourthwall", self.found())


if __name__ == "__main__":
    unittest.main()
