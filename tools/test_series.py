"""Prove that series.py keeps its guards: approved items only, nothing sealed, every file present.

Run:  python3 -m unittest tools/test_series.py  (standard library only; reads tools/fixtures/series/).
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import series

FIXTURE = ROOT / "tools" / "fixtures" / "series" / "series.json"


def variant(change: callable) -> Path:  # type: ignore[valid-type]
    """The fixture with one change, written beside a copy that points at the fixture's media."""
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["media"] = str(FIXTURE.parent / "media")
    change(data)
    path = Path(tempfile.mkdtemp()) / "series.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


class Guards(unittest.TestCase):
    """Each test breaks one rule and expects the load to refuse it."""

    def test_fixture_loads_with_drafts(self) -> None:
        data = series.load(FIXTURE, drafts=True)
        self.assertEqual([s.slug for s in data.series], ["placeholder-quotes", "placeholder-strip"])
        self.assertEqual([i.n for i in data.series[0].items], [2, 1])

    def test_only_approved_items_without_drafts(self) -> None:
        data = series.load(FIXTURE, drafts=False)
        self.assertEqual([s.slug for s in data.series], ["placeholder-strip"])
        self.assertTrue(all(i.approved for s in data.series for i in s.items))

    def test_sealed_series_fails(self) -> None:
        path = variant(lambda d: d["series"][0].update(reveal="sealed"))
        with self.assertRaises(series.ContractError):
            series.load(path, drafts=True)

    def test_missing_reveal_fails(self) -> None:
        path = variant(lambda d: d["series"][0].pop("reveal"))
        with self.assertRaises(series.ContractError):
            series.load(path, drafts=True)

    def test_missing_picture_fails(self) -> None:
        path = variant(lambda d: d["series"][0]["items"][0]["still"].update(src="nowhere.jpg"))
        with self.assertRaises(series.ContractError):
            series.load(path, drafts=True)

    def test_quote_without_source_fails(self) -> None:
        path = variant(lambda d: d["series"][0]["items"][0].update(sources=[]))
        with self.assertRaises(series.ContractError):
            series.load(path, drafts=True)

    def test_plain_http_link_fails(self) -> None:
        path = variant(lambda d: d["series"][0]["items"][0].update(instagram="http://example.com/x"))
        with self.assertRaises(series.ContractError):
            series.load(path, drafts=True)


if __name__ == "__main__":
    unittest.main()
