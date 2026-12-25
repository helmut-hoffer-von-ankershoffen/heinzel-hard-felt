"""Dated lists, newest first, everywhere: one helper to sort them and one check that fails the build otherwise.

The owner's rule: latest first. Every dated list on the site (posts, cards, the timeline and its teaser, Worry or
Sweep editions, letters, corrections, judgings) is sorted with `newest_first`, and `ascending` reads every page:
in each <ol> or <ul>, the first <time datetime> of each item must not be later than the one before it.
"""

from __future__ import annotations

from datetime import date, timedelta
from html.parser import HTMLParser
from itertools import pairwise
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable


def newest_first[T](items: Iterable[T], key: Callable[[T], object]) -> list[T]:
    """The items sorted by date, the newest first."""
    return sorted(items, key=key, reverse=True)


def before(shown: Iterable[date], rest: Iterable[date]) -> date:
    """The day before which everything in `rest` lies, for its heading below what is `shown`: the oldest day shown, or
    the day after it when the cut falls between two of the same day."""
    oldest, latest = min(shown), max(rest)
    if latest > oldest:
        raise ValueError(f"{latest} stands below {oldest}")
    return oldest + timedelta(days=latest == oldest)


class _Lists(HTMLParser):
    """Collects, for every list on a page, the first datetime in each of its items."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[dict[str, object]] = []
        self.done: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"ol", "ul"}:
            self.stack.append({"dates": [], "waiting": False})
        elif tag == "li" and self.stack:
            self.stack[-1]["waiting"] = True
        elif tag == "time" and self.stack and self.stack[-1]["waiting"]:
            value = dict(attrs).get("datetime")
            if value:
                self.stack[-1]["dates"].append(value)
                self.stack[-1]["waiting"] = False

    def handle_endtag(self, tag: str) -> None:
        if tag in {"ol", "ul"} and self.stack:
            self.done.append(self.stack.pop()["dates"])


def ascending(html_text: str) -> list[str] | None:
    """The first pair of dates in a list that is in the wrong order, or None when every list is newest first."""
    parser = _Lists()
    parser.feed(html_text)
    for dates in parser.done:
        for earlier, later in pairwise(dates):
            if later > earlier:
                return [earlier, later]
    return None
