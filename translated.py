"""Our translations of content that exists only in English: the judges' reasons, outside headlines, source notes.

data/translations.yaml (JSON, which is valid YAML) is a list of entries {kind, en, de, fr, zh}: `en` is the English
text exactly as the page shows it, the others are our translations. A localized page shows the translation first and
the English original under it, marked as the original (`original` in timeline.py), so a translation is never taken
for the source's or the judge's own words. The originals are the record and are never changed here.

The build fails when a page needs a text that has no entry (say which file to add it to), when an entry lacks a
language, and when an entry translates a text no longer in the data (it changed or was removed): translate again.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from timeline import original

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

LANGS = ("de", "fr", "zh")
KINDS = frozenset({"judging", "worry-or-sweep", "source-note", "letter", "correction"})
WHERE = "data/translations.yaml"


class Store:
    """Every translation, found by its English text."""

    def __init__(self, path: Path, fail: Callable[[str, str], None]) -> None:
        """Read and check the file."""
        self.fail = fail
        self.entries: dict[str, dict[str, str]] = {}
        self.used: set[str] = set()
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        for n, entry in enumerate(data, 1):
            en = entry.get("en", "")
            if entry.get("kind") not in KINDS:
                fail(WHERE, f"entry {n}: kind must be one of {', '.join(sorted(KINDS))}")
            if set(entry) != {"kind", "en", *LANGS} or not all(str(entry[k]).strip() for k in ("en", *LANGS)):
                fail(WHERE, f"entry {n}: needs exactly kind, en, {', '.join(LANGS)}, none empty")
            if en in self.entries:
                fail(WHERE, f"entry {n}: the same English text twice: {en[:60]!r}")
            self.entries[en] = entry

    def get(self, en: str, lang: str) -> str:
        """The text in a language: the English itself, or our translation (the build fails without one)."""
        if lang == "en" or not en:
            return en
        entry = self.entries.get(en)
        if entry is None:
            self.fail(WHERE, f"no translation of {en[:70]!r}; add an entry with en, {', '.join(LANGS)}")
        self.used.add(en)
        return entry[lang]

    def both(self, en: str, lang: str, mark: str, esc: Callable[[str], str]) -> str:
        """HTML: the translation, then the marked English original (just the English on English pages)."""
        if lang == "en":
            return esc(en)
        return f"{esc(self.get(en, lang))}{original(en, lang, mark)}"

    def check(self, english: set[str]) -> None:
        """Every English-only text in the data has an entry, and every entry translates a text still in the data.

        `english` is every such text the data holds, shown on a page or not (earlier judgings are kept too).
        """
        missing = sorted(english - self.entries.keys())
        if missing:
            self.fail(WHERE, f"{len(missing)} texts have no translation, first: {missing[0][:70]!r}")
        stale = sorted(self.entries.keys() - english)
        if stale:
            self.fail(WHERE, f"{len(stale)} entries translate a text no longer in the data, first: {stale[0][:70]!r}")


STORE: Store  # set by build.py before any page is made
