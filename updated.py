"""When the blog last changed, and what: from data/updated.yaml and the dates the content data already carries.

data/updated.yaml (JSON, which is valid YAML) holds one moment per part of the blog, written by the run that changed
it: ISO 8601 with offset ("2026-11-29T20:33:16+01:00"), a day ("2026-11-29") when only the day is known, or null.

    articles          the morning press, when it publishes an article or corrects one
    timeline_scanned  the evening desk, every evening, also when nothing was added
    timeline_changed  the evening desk, when the scan added or changed events
    worry_or_sweep    the evening desk, with each new edition (it moves p(doom))
    letters           the run that answers a letter on the site or by mail
    corrections       the run that records a correction
    judging           the run that records a judging, a re-judging, the critics' take or the concept judgement

The stamp the site shows for a part is the later of the file's value and the newest date in that part's own data
(a post, an edition, a correction, an event scan, a judging), so a forgotten write never makes the blog look older
than it is, and nothing else moves it: not the build, not a change to design or code. The build fails on an unknown
key, a malformed value, or a moment more than a day in the future.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

KEYS = ("articles", "timeline_scanned", "timeline_changed", "worry_or_sweep", "letters", "corrections", "judging")
BERLIN = ZoneInfo("Europe/Berlin")
WHERE = "data/updated.yaml"
TOLERANCE = timedelta(days=1)


class Stamp:
    """A moment: a day, or a day and a time in Berlin."""

    def __init__(self, day: date, at: datetime | None = None) -> None:
        """A day, or the exact moment (then `day` is its day in Berlin)."""
        self.at = at.astimezone(BERLIN) if at else None
        self.day = self.at.date() if self.at else day

    @property
    def key(self) -> datetime:
        """For ordering: a day without a time counts as its first moment, so a timed change that day wins."""
        return self.at or datetime.combine(self.day, time(0), tzinfo=BERLIN)

    def iso(self) -> str:
        """For <time datetime> and JSON."""
        return self.at.isoformat() if self.at else self.day.isoformat()


def parse(value: str) -> Stamp:
    """A day or a moment with an offset.

    Raises:
        ValueError: neither, or a moment without an offset.
    """
    if len(value) == len("2026-11-29"):
        return Stamp(date.fromisoformat(value))
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        msg = "a moment needs its offset, like +01:00"
        raise ValueError(msg)
    return Stamp(moment.date(), moment)


def load(path: Path, derived: dict[str, str], fail: Callable[[str, str], None]) -> dict[str, Stamp]:
    """Every part's stamp: the later of data/updated.yaml and the part's own data (`derived`, days as YYYY-MM-DD)."""
    raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(raw, dict) or set(raw) - set(KEYS):
        fail(WHERE, f"keys must be among {', '.join(KEYS)}")
    now = datetime.now(UTC)
    stamps: dict[str, Stamp] = {}
    for key in KEYS:
        found = []
        value = raw.get(key)
        if value is not None:
            try:
                found.append(parse(str(value)))
            except ValueError as e:
                fail(WHERE, f"{key}: {value!r} is not a day or a moment with offset ({e})")
        if derived.get(key):
            found.append(Stamp(date.fromisoformat(derived[key])))
        for stamp in found:
            if stamp.key - TOLERANCE > now:
                fail(WHERE, f"{key}: {stamp.iso()} is in the future")
        if found:
            stamps[key] = max(found, key=lambda s: s.key)
    return stamps


def latest(stamps: dict[str, Stamp]) -> tuple[str, Stamp] | None:
    """The part that changed last, and when; the timeline's scan counts only when it changed something."""
    shown = {k: v for k, v in stamps.items() if k != "timeline_scanned"}
    if not shown:
        return None
    key = max(shown, key=lambda k: (shown[k].key, -KEYS.index(k)))
    return key, shown[key]


def as_json(stamps: dict[str, Stamp], site: str) -> str:
    """/updated.json: when each part of the blog last changed, and the part that changed last."""
    last = latest(stamps)
    data = {
        "url": f"{site}/",
        "updated": last[1].iso() if last else None,
        "what": last[0] if last else None,
        "parts": {k: (stamps[k].iso() if k in stamps else None) for k in KEYS},
        "about": "When each part of the blog last changed, from its content; never the build or a design change.",
    }
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"
