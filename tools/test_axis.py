"""The chart date labels: first and last always, never two that touch, in every language."""

import sys
import unittest
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import axis  # noqa: E402


class AxisDates(unittest.TestCase):
    def test_no_two_labels_touch_and_the_ends_stay(self) -> None:
        for count in range(1, 200):
            days = [(date(2026, 11, 1) + timedelta(i)).isoformat() for i in range(count)]
            for plot, end in ((228, None), (464, None), (576, 628)):
                xs = [50 + plot * i / max(count - 1, 1) for i in range(count)]
                kept = sorted(axis.shown(xs, days, end=end if count > 1 else None))
                self.assertEqual({kept[0], kept[-1]}, {0, count - 1})
                for lang in ("en", "de", "fr", "zh"):
                    spans = [
                        (xs[i] - w / 2, xs[i] + w / 2)
                        for i in kept
                        for w in [axis.width(axis.short_day(date.fromisoformat(days[i]), lang))]
                    ]
                    if end and count > 1:
                        spans[-1] = (end - (spans[-1][1] - spans[-1][0]), end)
                    for one, two in pairwise(spans):
                        self.assertGreater(two[0], one[1], (count, plot, lang))


if __name__ == "__main__":
    unittest.main()
