"""The front page's cards and lines are one line of time: the heading between them names the day the lines go on from."""

import json
import re
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import dated  # noqa: E402


class Before(unittest.TestCase):
    def test_the_oldest_day_shown(self) -> None:
        self.assertEqual(dated.before([date(2026, 12, 25), date(2026, 12, 19)], [date(2026, 12, 18), date(2026, 12, 1)]), date(2026, 12, 19))

    def test_a_day_later_when_the_cut_falls_within_one_day(self) -> None:
        self.assertEqual(dated.before([date(2026, 12, 31)], [date(2026, 12, 31), date(2026, 12, 30)]), date(2027, 1, 1))

    def test_a_later_line_stops_the_build(self) -> None:
        with self.assertRaises(ValueError):
            dated.before([date(2026, 12, 19)], [date(2026, 12, 20)])


class Built(unittest.TestCase):
    def test_the_heading_is_true_in_four_languages(self) -> None:
        words = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))
        for lang, folder in (("en", ""), ("de", "de"), ("fr", "fr"), ("zh", "zh")):
            page = (ROOT / folder / "index.html").read_text(encoding="utf-8")
            section = re.search(r'<section class="earlier".*?</section>', page, flags=re.DOTALL)[0]
            cards, heading, lines = re.split(r'(<h3 class="contents-head older-head"[^>]*>.*?</h3>)', section)
            days = [[date.fromisoformat(d) for d in re.findall(r'<time class="meta" datetime="([^"]+)"', part)] for part in (cards, lines)]
            until = dated.before(*days)
            self.assertTrue(all(d < until for d in days[1]))
            start, end = words[lang]["earlier_before"].split("{date}")
            said = re.sub(r"<[^>]+>", "", heading)
            self.assertTrue(said.startswith(start) and said.endswith(end), said)
            for number in (until.day, until.year):
                self.assertIn(str(number), said)


if __name__ == "__main__":
    unittest.main()
