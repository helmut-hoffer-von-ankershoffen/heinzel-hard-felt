"""Prove that series.py keeps its guards: approved items only, nothing sealed, every file present.

Run:  python3 -m unittest tools/test_series.py  (standard library only; reads tools/fixtures/series/).
"""

from __future__ import annotations

import html
import json
import sys
import tempfile
import types
import unittest
from datetime import date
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


class TheSet(unittest.TestCase):
    """A Short of the band's DJ set leads back to its place there, in the reader's language; every other Short says nothing."""

    def link(self, lang: str, track: int | None) -> str:
        path = variant(lambda d: d["series"][0]["items"][0].update(set_track=track))
        found = next(i for i in series.load(path, drafts=True).series[0].items if i.n == 1)
        site = types.SimpleNamespace(BAND="https://band.example")
        out = types.SimpleNamespace(b=site, lang=lang, pre="" if lang == "en" else f"/{lang}", t=series.STRINGS[lang], esc=html.escape)
        return series.set_link(out, found)

    def test_nothing_without_the_field(self) -> None:
        self.assertEqual(self.link("en", None), "")

    def test_the_place_in_four_languages(self) -> None:
        for lang, address, words in (("en", "/stay-close-until-we-see-the-light/8/", "From track 8, Sisyphos, Berlin\u00a0→"), ("de", "/de/stay-close-until-we-see-the-light/8/", "Aus Track 8, Sisyphos, Berlin\u00a0→"),
                                     ("fr", "/fr/stay-close-until-we-see-the-light/8/", "Du morceau 8, Sisyphos, Berlin\u00a0→"), ("zh", "/zh/stay-close-until-we-see-the-light/8/", "来自第8首，Sisyphos，柏林\u00a0→")):
            self.assertEqual(self.link(lang, 8), f'<a href="https://band.example{address}">{words}</a>')

    def test_a_place_without_a_club(self) -> None:
        self.assertIn(">From track 1, Kiritimati\u00a0→<", self.link("en", 1))
        self.assertIn(">From track 14, Berlin\u00a0→<", self.link("en", 14))

    def test_an_unknown_track_fails(self) -> None:
        with self.assertRaises(series.ContractError):
            self.link("en", 15)

    def test_every_place_has_four_languages(self) -> None:
        places = series.set_places()
        self.assertEqual(sorted(places, key=int), [str(n) for n in range(1, 15)])
        self.assertTrue(all(set(x["place"]) == {"en", "de", "fr", "zh"} and all(x["place"].values()) for x in places.values()))


class FilmsInTheStore(unittest.TestCase):
    """A film too large for this repository lies in the band's media store, under its content's name, with a poster here."""

    NAME = series.STORE + "de-snapshot-5-film-0123abcd.mp4"

    def film(self, **more: object) -> object:
        def change(d: dict) -> None:
            d["series"][0]["items"][0]["film"] = {
                "src": self.NAME, "poster": "placeholder-a.jpg", "width": 1080, "height": 1920, "sound": True,
                "seconds": 13, "music": True, **more,
            }  # fmt: skip

        return next(i for i in series.load(variant(change), drafts=True).series[0].items if i.n == 1).film

    def test_it_is_taken_as_it_is(self) -> None:
        film = self.film()
        self.assertTrue(film.stored and film.playable)

    def test_another_address_or_no_poster_fails(self) -> None:
        for wrong in ({"src": "https://example.org/a-film-0123abcd.mp4"}, {"src": series.STORE + "a.mp4"}, {"poster": "none.jpg"}, {"poster": None}):
            with self.assertRaises(series.ContractError):
                self.film(**wrong)


class AFilmThatSpeaks(unittest.TestCase):
    """What somebody says in a film stands under it as text to read, then the button to stay and the one to share."""

    def item(self, **more: object) -> object:
        path = variant(lambda d: d["series"][0]["items"][0].update(transcript=["I am an AI.", "Call her & ask."], **more))
        return next(i for i in series.load(path, drafts=True).series[0].items if i.n == 1)

    def test_only_where_it_is_said_to_speak(self) -> None:
        self.assertFalse(self.item().spoken)
        self.assertTrue(self.item(spoken=True).spoken)

    def test_its_words_then_two_things_to_do(self) -> None:
        for lang in ("en", "de", "fr", "zh"):
            site = types.SimpleNamespace(SITE="https://site.example")
            out = types.SimpleNamespace(b=site, lang=lang, t=series.STRINGS[lang], esc=html.escape, url=lambda src: f"/{src}",
                                        ctx=types.SimpleNamespace(t={"friend": "Stay"}))
            item = self.item(spoken=True)
            page = series.said(out, item.series, item)
            order = [page.index(x) for x in ("<p>I am an AI.</p>", "<p>Call her &amp; ask.</p>", "said-friend", "share-go")]
            self.assertEqual(order, sorted(order))
            self.assertIn(html.escape(series.STRINGS[lang]["spoken"]), page)
            self.assertIn(f'data-url="https://site.example{item.path}"', page)


class TheOrderOfADay(unittest.TestCase):
    """The newest day first; within a day the day's own Shorts, then a set published together, in its own order."""

    def test_rank(self) -> None:
        day = [("2026-12-23", 2, 7), ("2026-12-23", 0, 5), ("2026-12-24", 0, 1), ("2026-12-23", 1, 9), ("2026-12-23", 0, 6)]
        items = [types.SimpleNamespace(date=date.fromisoformat(d), order=o, n=n) for d, o, n in day]
        ranked = sorted(items, key=series.Item.rank.fget, reverse=True)
        self.assertEqual([i.n for i in ranked], [1, 6, 5, 9, 7])


class CardsAreNeverCropped(unittest.TestCase):
    """A Short's card is text: wherever the site shows one, the whole card is shown (owner, 12 December 2026)."""

    CARD_CLASSES = ("shorts-tile-card", "short-pic", "series-tile img")

    def test_no_card_is_cropped(self) -> None:
        import re

        css = (ROOT / "style.css").read_text(encoding="utf-8")
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if any(c in selector for c in self.CARD_CLASSES):
                self.assertNotIn("object-fit: cover", body, f"a card is cropped by: {selector.strip()}")
                self.assertNotRegex(body, r"transform:\s*scale", f"a card is zoomed by: {selector.strip()}")


if __name__ == "__main__":
    unittest.main()
