"""The timeline of the field: data/timeline.yaml drawn at build time into static HTML, an overview figure and JSON.

data/timeline.yaml is JSON (valid YAML) written by tools/import_events.py, so it reads without a YAML library. The
page works without JavaScript: a month-by-month list under year and month headings, each event with its date,
headline, sentence, tags and numbered sources, and an overview figure whose months link to their place in the list.
timeline.js, when it runs, adds filtering, a text filter, folding, keyboard keys and the current month on the axis.
"""

from __future__ import annotations

import html
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING

from dated import newest_first

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
TEASER = 5


def esc(value: str) -> str:
    """Escape text for HTML content and attributes."""
    return html.escape(value, quote=True)


@dataclass
class Event:
    """One event on the timeline."""

    id: str
    date: date
    headline: str
    text: str
    tags: list[str]
    sources: list[dict[str, str]]
    posts: list[tuple[str, str]] = field(default_factory=list)  # (path, title) of the articles that cover it

    @property
    def month(self) -> str:
        """The event's month as 2026-07."""
        return self.date.strftime("%Y-%m")


@dataclass
class Timeline:
    """Every event, oldest first, and what the file says about itself."""

    events: list[Event]
    licence: str
    about: str

    def months(self) -> list[str]:
        """Every month from the first event's to the last's, empty months included."""
        if not self.events:
            return []
        y, m = self.events[0].date.year, self.events[0].date.month
        last = (self.events[-1].date.year, self.events[-1].date.month)
        out = []
        while (y, m) <= last:
            out.append(f"{y}-{m:02d}")
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)  # noqa: PLR2004
        return out

    def ids(self) -> set[str]:
        """Every event id."""
        return {e.id for e in self.events}


def load(path: Path, tags: set[str], fail: Callable[[str, str], None]) -> Timeline:
    """Read data/timeline.yaml, checking every event's tags against the vocabulary."""
    data = json.loads(path.read_text(encoding="utf-8"))
    events = []
    for raw in data["events"]:
        unknown = [t for t in raw["tags"] if t not in tags]
        if unknown or not raw["tags"]:
            fail("data/timeline.yaml", f"{raw['id']}: tags {raw['tags']} must come from tags.yaml")
        if not raw["sources"]:
            fail("data/timeline.yaml", f"{raw['id']}: no source")
        events.append(
            Event(
                id=raw["id"],
                date=date.fromisoformat(raw["date"]),
                headline=raw["headline"],
                text=raw["text"],
                tags=raw["tags"],
                sources=raw["sources"],
            )
        )
    events.sort(key=lambda e: (e.date, e.id))
    return Timeline(events=events, licence=data.get("licence", ""), about=data.get("about", ""))


def month_label(month: str, short: bool = False) -> str:
    """2026-07 as July 2026, or Jul."""
    y, m = month.split("-")
    name = MONTH_NAMES[int(m) - 1]
    return name[:3] if short else f"{name} {y}"


def day_label(d: date) -> str:
    """7 July."""
    return f"{d.day} {MONTH_NAMES[d.month - 1]}"


# --- The overview: months as ticks on a stitched line, one felt dot per event, the density strip below ----------

W, LEFT, RIGHT, DOT, GAP = 1000, 14, 14, 6.2, 1.5


def overview(tl: Timeline, label: str, count_label: Callable[[int], str]) -> str:
    """The overview figure as inline SVG; each month is a link to its place in the list."""
    months = tl.months()
    if not months:
        return ""
    by_month: dict[str, list[Event]] = {m: [] for m in months}
    for e in tl.events:
        by_month[e.month].append(e)
    step = (W - LEFT - RIGHT) / len(months)
    peak = max(len(v) for v in by_month.values())
    base = 16 + peak * (DOT * 2 + GAP)
    cols = []
    for i, month in enumerate(months):
        x = LEFT + step * (i + 0.5)
        evs = by_month[month]
        dots = "".join(
            f'<circle class="ov-dot{" ov-covered" if e.posts else ""}" data-id="{esc(e.id)}" cx="{x:.1f}" '
            f'cy="{base - 10 - j * (DOT * 2 + GAP) - DOT:.1f}" r="{DOT}">'
            f"<title>{day_label(e.date)}: {esc(e.headline)}</title></circle>"
            for j, e in enumerate(evs)
        )
        bar = 30 * len(evs) / peak
        y, m = month.split("-")
        year = (
            f'<text class="ov-year" x="{x - step / 2 + 3:.1f}" y="{base + 72}">{y}</text>'
            if m == "01" or i == 0
            else ""
        )
        cols.append(
            f'<a class="ov-month" href="#{month}" data-month="{month}" '
            f'aria-label="{esc(month_label(month))}: {esc(count_label(len(evs)))}">'
            f'<rect class="ov-hit" x="{x - step / 2:.1f}" y="0" width="{step:.1f}" height="{base + 78}"/>'
            f'<g class="ov-dots" filter="url(#felt-small)">{dots}</g>'
            f'<path class="ov-tick" d="M{x:.1f} {base - 4}v8"/>'
            f'<text class="ov-label" x="{x:.1f}" y="{base + 21}">{month_label(month, short=True)}</text>'
            f'<rect class="ov-bar" x="{x - step * 0.3:.1f}" y="{base + 58 - bar:.1f}" width="{step * 0.6:.1f}" '
            f'height="{bar:.1f}" rx="1.5"/>{year}</a>'
        )
    height = base + 80
    return (
        f'<svg class="ov" viewBox="0 0 {W} {height}" role="group" aria-label="{esc(label)}">'
        f'<path class="ov-line" d="M{LEFT} {base}H{W - RIGHT}"/>'
        f'<path class="ov-base" d="M{LEFT} {base + 58.5}H{W - RIGHT}"/>'
        f"{''.join(cols)}</svg>"
    )


def scrubber(tl: Timeline, label: str, count_label: Callable[[int], str]) -> str:
    """The overview for a phone: one bar per month, the initial below, each a link; kept at the top while reading."""
    months = tl.months()
    counts = Counter(e.month for e in tl.events)
    peak = max(counts.values()) if counts else 1
    step = 1000 / max(len(months), 1)
    cols = []
    for i, month in enumerate(months):
        x, n = step * i, counts.get(month, 0)
        bar = 56 * n / peak
        y, m = month.split("-")
        year = f'<text class="sc-year" x="{x + 3:.1f}" y="26">{y}</text>' if m == "01" or i == 0 else ""
        cols.append(
            f'<a class="ov-month" href="#{month}" data-month="{month}" '
            f'aria-label="{esc(month_label(month))}: {esc(count_label(n))}">'
            f'<rect class="ov-hit" x="{x:.1f}" y="0" width="{step:.1f}" height="130"/>{year}'
            f'<rect class="ov-bar" x="{x + step * 0.18:.1f}" y="{92 - bar:.1f}" width="{step * 0.64:.1f}" '
            f'height="{bar:.1f}" rx="3"/>'
            f'<text class="sc-label" x="{x + step / 2:.1f}" y="124">{MONTH_NAMES[int(m) - 1][0]}</text></a>'
        )
    return (
        f'<svg class="sc" viewBox="0 0 1000 132" role="group" aria-label="{esc(label)}">'
        f'<path class="ov-line" d="M0 96H1000"/>{"".join(cols)}</svg>'
    )


# --- The list -------------------------------------------------------------------------------------------------


@dataclass
class Labels:
    """What the page needs from the site: strings, tag names and links."""

    t: dict[str, str]
    tag_name: Callable[[str], str]
    tag_href: Callable[[str], str]
    filter_href: Callable[[str], str] = lambda s: f"/timeline/tag/{s}/"


def event_html(e: Event, lab: Labels) -> str:
    """One event: date, headline, sentence, tags, numbered sources, and the articles that cover it."""
    t = lab.t
    tags = "".join(
        f'<li><a class="chip tl-chip" href="{lab.filter_href(s)}" data-tag="{s}">{esc(lab.tag_name(s))}</a></li>'
        for s in e.tags
    )
    sources = "".join(f'<li><a rel="noopener" href="{esc(s["url"])}">{esc(s["title"])}</a></li>' for s in e.sources)
    posts = ""
    if e.posts:
        links = "".join(f'<li><a href="{p}">{esc(title)}</a></li>' for p, title in e.posts)
        posts = f'<div class="tl-posts"><p class="tl-posts-head">{esc(t["tl_posts_on_this"])}</p><ul>{links}</ul></div>'
    covered = f' <span class="tl-covered">{esc(t["tl_covered"])}</span>' if e.posts else ""
    return f"""<li class="tl-event{" is-covered" if e.posts else ""}" id="e-{esc(e.id)}" data-tags="{" ".join(e.tags)}">
  <time class="tl-date" datetime="{e.date.isoformat()}">{day_label(e.date)}</time>
  <div class="tl-body">
    <h4 class="tl-headline"><a class="tl-anchor" href="#e-{esc(e.id)}">{esc(e.headline)}</a>{covered}</h4>
    <ul class="chips tl-row-chips" aria-label="{esc(t["filed_under"])}">{tags}</ul>
    <div class="tl-detail" id="d-{esc(e.id)}">
      <p class="tl-text">{esc(e.text)}</p>
      <ol class="tl-sources" aria-label="{esc(t["sources"])}">{sources}</ol>
      {posts}
    </div>
  </div>
</li>"""


def listing(tl: Timeline, lab: Labels) -> str:
    """The whole list: years, months, events, newest first; timeline.js can turn it round (?order=asc)."""
    t = lab.t
    by_month: dict[str, list[Event]] = {}
    for e in tl.events:
        by_month.setdefault(e.month, []).append(e)
    out, year = [], ""
    for month in newest_first(tl.months(), key=str):
        y = month[:4]
        if y != year:
            if year:
                out.append("</section>")
            out.append(
                f'<section class="tl-year" id="y{y}" aria-labelledby="h{y}"><h2 class="tl-year-head" id="h{y}">{y}</h2>'
            )
            year = y
        evs = by_month.get(month, [])
        count = t["tl_events_one"] if len(evs) == 1 else t["tl_events_many"].replace("{n}", str(len(evs)))
        items = "\n".join(event_html(e, lab) for e in newest_first(evs, key=lambda e: e.date))
        out.append(
            f'<section class="tl-month" id="{month}" data-month="{month}" aria-labelledby="h{month}">'
            f'<h3 class="tl-month-head" id="h{month}"><a href="#{month}">{month_label(month)}</a>'
            f' <span class="tl-count">{esc(count)}</span></h3>\n<ol class="tl-events">\n{items}\n</ol></section>'
        )
    if year:
        out.append("</section>")
    return "\n".join(out)


def tag_filter(tl: Timeline, lab: Labels) -> str:
    """The tag filter at the top: All first, then every tag with its count; links that work without JavaScript."""
    t = lab.t
    counts = Counter(s for e in tl.events for s in e.tags)
    order = [s for s, _ in counts.most_common()]
    toggles = "".join(
        f'<li><a class="chip tl-tag" href="{lab.filter_href(s)}" data-tag="{s}">'
        f'{esc(lab.tag_name(s))} <span class="tl-tag-n">{counts[s]}</span></a></li>'
        for s in order
    )
    return f"""<nav class="tl-row tl-row-tags" aria-label="{esc(t["tl_filter_label"])}">
  <ul class="chips tl-tags"><li><a class="chip tl-tag tl-all" href="{lab.filter_href("")}" data-tag="">
  {esc(t["tl_all"])} <span class="tl-tag-n">{len(tl.events)}</span></a></li>{toggles}</ul>
</nav>"""


def controls(tl: Timeline, lab: Labels) -> str:
    """The other filters, hidden until timeline.js shows them: a text filter, jump to month, order, status."""
    t = lab.t
    options = "".join(f'<option value="{m}">{esc(month_label(m))}</option>' for m in reversed(tl.months()))
    return (
        ""
         f"""<div class="tl-controls" hidden>
  <div class="tl-row">
    <label class="tl-search"><span class="tl-label">{esc(t["tl_search_label"])}</span>
      <input type="search" class="tl-q" placeholder="{esc(t["tl_search_placeholder"])}" autocomplete="off"
        spellcheck="false"></label>
    <label class="tl-jump"><span class="tl-label">{esc(t["tl_jump"])}</span>
      <select class="tl-month-select"><option value="">{esc(t["tl_jump_choose"])}</option>{options}</select></label>
  </div>
  <div class="tl-row">
    <button class="tl-covered-only" type="button" aria-pressed="false">{esc(t["tl_covered_only"])}</button>
  </div>
  <div class="tl-row tl-row-order" role="group" aria-label="{esc(t["tl_order_label"])}">
    <button class="tl-order" type="button" data-order="desc" aria-pressed="true">{esc(t["tl_newest"])}</button>
    <button class="tl-order" type="button" data-order="asc" aria-pressed="false">{esc(t["tl_oldest"])}</button>
  </div>
  <div class="tl-row tl-row-status">
    <p class="tl-status" aria-live="polite"></p>
    <button class="tl-clear" type="button" hidden>{esc(t["tl_clear"])}</button>
    <button class="tl-fold" type="button" aria-pressed="false">{esc(t["tl_expand_all"])}</button>
  </div>
  <p class="tl-keys">{t["tl_keys"]}</p>
</div>"""
    )


def body(tl: Timeline, lab: Labels, lang: str, english_note: bool, status: str = "") -> str:
    """Everything inside the page's article: the scan status, method note, overview, controls, list."""
    t = lab.t
    count = lambda n: t["tl_events_one"] if n == 1 else t["tl_events_many"].replace("{n}", str(n))  # noqa: E731
    note = f'<p class="tl-lang-note">{esc(t["tl_english_only"])}</p>' if english_note else ""
    method = "".join(f"<p>{t[k]}</p>" for k in ("tl_method_1", "tl_method_2", "tl_method_3"))
    first, last = tl.events[0].date, tl.events[-1].date
    span = t["tl_span"].format(
        n=len(tl.events), first=month_label(first.strftime("%Y-%m")), last=month_label(last.strftime("%Y-%m"))
    )
    data = " ".join(
        f'data-{k}="{esc(t[v])}"'
        for k, v in (
            ("showing", "tl_showing"),
            ("showing-all", "tl_showing_all"),
            ("expand", "tl_expand_all"),
            ("collapse", "tl_collapse_all"),
            ("perma", "tl_perma"),
        )
    )
    return f"""<div class="tl" data-lang="{lang}" {data}>
{status}
{tag_filter(tl, lab)}
<details class="tl-method" open>
  <summary>{esc(t["tl_method"])}</summary>
  {method}
</details>
{note}
{controls(tl, lab)}
<figure class="tl-figure">
  {overview(tl, t["tl_overview_label"], count)}
  <figcaption>{esc(span)} {esc(t["tl_overview_caption"])}</figcaption>
</figure>
<nav class="tl-scrub" aria-label="{esc(t["tl_overview_label"])}">{scrubber(tl, t["tl_overview_label"], count)}</nav>
<p class="tl-empty" hidden>{esc(t["tl_none"])}</p>
<div class="tl-list">
{listing(tl, lab)}
</div>
</div>"""


def teaser(tl: Timeline, t: dict[str, str], pre: str, tag_name: Callable[[str], str] = str) -> str:
    """The front page's strip: the last few events on a stitched line, and the way to the whole timeline."""
    last = newest_first(tl.events, key=lambda e: (e.date, e.id))[:TEASER]
    items = "".join(
        f'<li class="tt-item"><a href="{pre}/timeline/#e-{esc(e.id)}"><time datetime="{e.date.isoformat()}">'
        f'{day_label(e.date)} {e.date.year}</time><span class="tt-head">{esc(e.headline)}</span></a>'
        + (
            f'<a class="chip tt-tag" href="{pre}/timeline/tag/{e.tags[0]}/">{esc(tag_name(e.tags[0]))}</a>'
            if e.tags
            else ""
        )
        + "</li>"
        for e in last
    )
    return f"""<section class="tt" aria-labelledby="tt-head">
  <h2 class="frame-head tt-title" id="tt-head"><a href="{pre}/timeline/">{esc(t["tl_teaser_head"])}</a></h2>
  <p class="tt-sub">{esc(t["tl_teaser_sub"])}</p>
  <ol class="tt-list">{items}</ol>
  <p class="read-on tt-all"><a href="{pre}/timeline/">{esc(t["tl_teaser_all"].format(n=len(tl.events)))}</a></p>
</section>"""


def as_json(tl: Timeline, site: str) -> str:
    """The machine-readable copy, /timeline.json, under CC BY 4.0."""
    data = {
        "title": "Hard Felt: a timeline of humanity's journey to the singularity",
        "url": f"{site}/timeline/",
        "licence": "CC BY 4.0",
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": f"Hard Felt, {site}/timeline/",
        "about": tl.about,
        "events": [
            {
                "id": e.id,
                "date": e.date.isoformat(),
                "headline": e.headline,
                "text": e.text,
                "tags": e.tags,
                "sources": e.sources,
                "url": f"{site}/timeline/#e-{e.id}",
                "posts": [f"{site}{p}" for p, _ in e.posts],
            }
            for e in tl.events
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def tag_listing(tl: Timeline, lab: Labels, slug: str, pre: str) -> str:
    """The events with one tag, newest first, each linked to its place on the whole timeline (works without JS)."""
    evs = newest_first((e for e in tl.events if slug in e.tags), key=lambda e: (e.date, e.id))
    items = "".join(
        f'<li class="tl-tag-item"><time class="meta" datetime="{e.date.isoformat()}">{day_label(e.date)} {e.date.year}'
        f'</time> <a href="{pre}/timeline/#e-{esc(e.id)}">{esc(e.headline)}</a> <ul class="chips tl-row-chips">'
        + "".join(
            f'<li><a class="chip tl-chip" href="{lab.filter_href(s)}">{esc(lab.tag_name(s))}</a></li>' for s in e.tags
        )
        + "</ul></li>"
        for e in evs
    )
    return f'<ol class="tl-tag-list">{items}</ol>'


def tag_count(tl: Timeline, slug: str) -> int:
    """How many events carry the tag."""
    return sum(slug in e.tags for e in tl.events)
