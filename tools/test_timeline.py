"""Prove that the timeline refuses one event told twice.  Run:  python3 -m unittest tools/test_timeline.py"""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import timeline


def event(slug: str, day: int, headline: str) -> timeline.Event:
    """An event of December 2026 with nothing but its headline."""
    return timeline.Event(id=slug, date=date(2026, 12, day), headline=headline, text="", tags=[], sources=[])


class Twice(unittest.TestCase):
    """Two headlines close in time that share most of their words tell one event."""

    def test_one_lawsuit_found_through_two_reports(self) -> None:
        """The pair of 16 December 2026."""
        a = event("a", 16, "Four state attorneys general sue OpenAI, Anthropic, Google and Meta over high-risk AI")
        b = event("b", 16, "Four state attorneys general sue OpenAI, Anthropic, Google and Meta to halt high-risk frontier AI")
        self.assertEqual([(x.id, y.id) for x, y in timeline.twice([a, b])], [("a", "b")])

    def test_two_steps_of_one_story_stay(self) -> None:
        """The agencies' warning of 2 December and the labs' own statement of 5 December are two events."""
        a = event("a", 2, "US agencies say AI companies' discoveries touch cryptography in use")
        b = event("b", 5, "Two labs confirm weaknesses in cryptography")
        self.assertEqual(timeline.twice([a, b]), [])

    def test_the_same_words_a_month_later_stay(self) -> None:
        """A yearly or monthly event may carry the same headline."""
        a = event("a", 1, "Hugging Face publishes its monthly report")
        b = event("b", 29, "Hugging Face publishes its monthly report")
        self.assertEqual(timeline.twice([a, b]), [])


if __name__ == "__main__":
    unittest.main()
