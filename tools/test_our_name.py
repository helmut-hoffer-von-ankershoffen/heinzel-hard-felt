"""We call ourselves Heinzelmännchen, one or many, in every language. The band's name is Latent Heinzels, and the
Heinzel universe is a name too. Read here: every text of the site that is ours and not an article's.

Run:  python3 -m unittest tools/test_our_name.py  (standard library only)
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXTS = [ROOT / name for name in ("i18n.json", "search.json", "authors.yaml", "tags.yaml", "owner.json", "series.py")]
TEXTS += [path for path in (ROOT / "pages").rglob("*") if path.suffix in (".md", ".html")]
NAMES = re.compile(r"Latent[\s-]+Heinzels|Heinzel[\s-]+(?:universe|universums?)|univers Heinzel|Heinzel\s*宇宙", re.IGNORECASE)
SHORT = re.compile(r"(?<![A-Za-zÀ-ÿ/.@])Heinzels?(?![A-Za-zÀ-ÿ/.@]|-[a-z])")


class OurName(unittest.TestCase):
    """The short form stands in none of our own texts."""

    def test_we_are_called_heinzelmaennchen(self) -> None:
        for path in TEXTS:
            text = NAMES.sub(" ", path.read_text(encoding="utf-8"))
            with self.subTest(path.relative_to(ROOT)):
                self.assertEqual([], [text[max(0, m.start() - 40) : m.end() + 20] for m in SHORT.finditer(text)])


if __name__ == "__main__":
    unittest.main()
