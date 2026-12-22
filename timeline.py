"""The timeline of the field: data/timeline.yaml drawn at build time into static HTML, an overview figure and JSON.

data/timeline.yaml is JSON (valid YAML) written by tools/import_events.py, so it reads without a YAML library. The
page works without JavaScript: a month-by-month list under year and month headings, each event with its date,
headline, sentence, tags and numbered sources, and an overview figure whose months link to their place in the list.
timeline.js, when it runs, adds filtering, a text filter, folding, keyboard keys and the current month on the axis.
"""

from __future__ import annotations

import html
import json
import re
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
# Month names per language: the full name, the short one under the overview's ticks, the initial on the scrubber.
MONTHS = {
    "en": MONTH_NAMES,
    "de": [
        "Januar",
        "Februar",
        "März",
        "April",
        "Mai",
        "Juni",
        "Juli",
        "August",
        "September",
        "Oktober",
        "November",
        "Dezember",
    ],
    "fr": [
        "janvier",
        "février",
        "mars",
        "avril",
        "mai",
        "juin",
        "juillet",
        "août",
        "septembre",
        "octobre",
        "novembre",
        "décembre",
    ],
    "zh": [f"{m}月" for m in range(1, 13)],
}
SHORT = {
    "en": [m[:3] for m in MONTH_NAMES],
    "de": ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"],
    "fr": ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."],
    "zh": [f"{m}月" for m in range(1, 13)],
}
INITIAL = {
    "en": list("JFMAMJJASOND"),
    "de": list("JFMAMJJASOND"),
    "fr": list("JFMAMJJASOND"),
    "zh": [str(m) for m in range(1, 13)],
}
HTML_LANG = {"en": "en", "de": "de", "fr": "fr", "zh": "zh-Hans"}
TRANSLATED = ("de", "fr", "zh")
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
    tr: dict[str, dict[str, str]] = field(default_factory=dict)  # lang -> {headline, text}: our translations

    def headline_in(self, lang: str) -> str:
        """The headline in a language: the original in English, our translation in the others."""
        return self.headline if lang == "en" else self.tr[lang]["headline"]

    def text_in(self, lang: str) -> str:
        """The sentence or two in a language, as above."""
        return self.text if lang == "en" else self.tr[lang]["text"]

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


SAME_DAYS, SAME_WORDS = 3, 0.7  # two headlines this close in time and words tell one event
SMALL_WORDS = frozenset(
    "a an and the of to in on for with by from over at as its it is are that says say said new after before into "
    "their his her than more".split()
)
KNOWN_TWICE = {"four-states-sue-ai-labs-over-high-risk-ai", "four-states-sue-frontier-ai-developers"}


def twice(events: list[Event]) -> list[tuple[Event, Event]]:
    """Events within three days of each other whose headlines share most of their words.

    Two runs found the same lawsuit on 16 December 2026 through two reports; their addresses had nothing in common.
    """

    def words(e: Event) -> set[str]:
        return {w for w in re.findall(r"[a-z0-9.$-]{2,}", e.headline.lower().replace("'s", "")) if w not in SMALL_WORDS}

    pairs = []
    for i, b in enumerate(events):
        for a in events[max(0, i - 40) : i]:
            x, y = words(a), words(b)
            near = (b.date - a.date).days <= SAME_DAYS
            if near and x and y and len(x & y) / min(len(x), len(y)) >= SAME_WORDS:
                pairs.append((a, b))
    return pairs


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
    for a, b in twice(events):
        if {a.id, b.id} != KNOWN_TWICE:
            fail("data/timeline.yaml", f"{b.id} tells the event of {a.id} again: skip one in data/timeline-edits.json")
    return Timeline(events=events, licence=data.get("licence", ""), about=data.get("about", ""))


def translations(tl: Timeline, path: Path, fail: Callable[[str, str], None]) -> None:
    """Attach our translations from data/timeline-i18n.yaml to every event; the build fails when one is missing.

    Each entry is keyed by the event's id and holds `en` (the headline and text it translates, copied) and `de`,
    `fr`, `zh`, each {headline, text}. An entry whose `en` no longer matches the event is stale and fails too, as
    does an entry for an event that is not on the timeline.
    """
    where = "data/timeline-i18n.yaml"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for e in tl.events:
        entry = data.get(e.id)
        if not entry:
            fail(where, f"{e.id}: no translation; add headline and text in {', '.join(TRANSLATED)}")
        if entry.get("en") != {"headline": e.headline, "text": e.text}:
            fail(where, f"{e.id}: the English changed since it was translated; translate it again and copy the new en")
        for lang in TRANSLATED:
            tr = entry.get(lang) or {}
            if not (tr.get("headline", "").strip() and tr.get("text", "").strip()) or set(tr) != {"headline", "text"}:
                fail(where, f"{e.id}: {lang} needs exactly a headline and a text")
            e.tr[lang] = tr
    orphans = sorted(set(data) - tl.ids())
    if orphans:
        fail(where, f"translations for events not on the timeline: {', '.join(orphans)}")


def month_label(month: str, short: bool = False, lang: str = "en") -> str:
    """2026-07 as July 2026 (Juli 2026, juillet 2026, 2026年7月), or Jul."""
    y, m = month.split("-")
    if short:
        return SHORT[lang][int(m) - 1]
    if lang == "zh":
        return f"{y}年{int(m)}月"
    return f"{MONTHS[lang][int(m) - 1]} {y}"


def day_label(d: date, lang: str = "en") -> str:
    """7 July, 7. Juli, 7 juillet, 7月7日."""
    if lang == "zh":
        return f"{d.month}月{d.day}日"
    dot = "." if lang == "de" else ""
    return f"{d.day}{dot} {MONTHS[lang][d.month - 1]}"


def full_date(d: date, lang: str = "en") -> str:
    """7 July 2025, 7. Juli 2025, 7 juillet 2025, 2025年7月7日."""
    return f"{d.year}年{day_label(d, lang)}" if lang == "zh" else f"{day_label(d, lang)} {d.year}"


def original(text: str, lang: str, mark: str, css: str = "tr-orig") -> str:
    """The English original under our translation, marked so nobody takes the translation for the source's words."""
    if lang == "en":
        return ""
    return (
        f'<span class="{css}" lang="en"><span class="tr-mark" lang="{HTML_LANG[lang]}">{esc(mark)}</span> '
        f"{esc(text)}</span>"
    )


# --- The overview: months as ticks on a stitched line, one felt dot per event, the density strip below ----------

W, LEFT, RIGHT, DOT, GAP = 1000, 14, 14, 6.2, 1.5


def overview(tl: Timeline, label: str, count_label: Callable[[int], str], lang: str = "en") -> str:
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
            f"<title>{day_label(e.date, lang)}: {esc(e.headline_in(lang))}</title></circle>"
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
            f'aria-label="{esc(month_label(month, lang=lang))}: {esc(count_label(len(evs)))}">'
            f'<rect class="ov-hit" x="{x - step / 2:.1f}" y="0" width="{step:.1f}" height="{base + 78}"/>'
            f'<g class="ov-dots" filter="url(#felt-small)">{dots}</g>'
            f'<path class="ov-tick" d="M{x:.1f} {base - 4}v8"/>'
            f'<text class="ov-label" x="{x:.1f}" y="{base + 21}">'
            f"{esc(month_label(month, short=True, lang=lang))}</text>"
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


def scrubber(tl: Timeline, label: str, count_label: Callable[[int], str], lang: str = "en") -> str:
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
            f'aria-label="{esc(month_label(month, lang=lang))}: {esc(count_label(n))}">'
            f'<rect class="ov-hit" x="{x:.1f}" y="0" width="{step:.1f}" height="130"/>{year}'
            f'<rect class="ov-bar" x="{x + step * 0.18:.1f}" y="{92 - bar:.1f}" width="{step * 0.64:.1f}" '
            f'height="{bar:.1f}" rx="3"/>'
            f'<text class="sc-label" x="{x + step / 2:.1f}" y="124">{INITIAL[lang][int(m) - 1]}</text></a>'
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
    lang: str = "en"
    keeper: str = ""  # the small Checkpoint, linked to the bio, at the head of the line
    site: str = ""  # the site's address: a source that is one of our own pages is linked in the page's language

    def source_href(self, url: str) -> str:
        """A source's address: our own page in this page's language, anything else as it is."""
        if self.lang != "en" and self.site and url.startswith(f"{self.site}/"):
            return f"{self.site}/{self.lang}{url[len(self.site) :]}"
        return url

    def keeper_item(self, css: str) -> str:
        """Checkpoint at the head of a list of events, with the line that says who keeps it."""
        if not self.keeper:
            return ""
        return f'<li class="{css}">{self.keeper}<span class="cp-note">{esc(self.t["cp_kept_by"])}</span></li>'

    @property
    def mark(self) -> str:
        """The marker in front of an English original: our translation, and the original's language."""
        return self.t.get("tr_original", "")


def event_html(e: Event, lab: Labels) -> str:
    """One event: date, headline, sentence, tags, numbered sources, and the articles that cover it."""
    t = lab.t
    tags = "".join(
        f'<li><a class="chip tl-chip" href="{lab.filter_href(s)}" data-tag="{s}">{esc(lab.tag_name(s))}</a></li>'
        for s in e.tags
    )
    sources = "".join(
        f'<li><a rel="noopener" href="{esc(lab.source_href(s["url"]))}">{esc(s["title"])}</a></li>' for s in e.sources
    )
    posts = ""
    if e.posts:
        links = "".join(f'<li><a href="{p}">{esc(title)}</a></li>' for p, title in e.posts)
        posts = f'<div class="tl-posts"><p class="tl-posts-head">{esc(t["tl_posts_on_this"])}</p><ul>{links}</ul></div>'
    covered = f' <span class="tl-covered">{esc(t["tl_covered"])}</span>' if e.posts else ""
    orig_head = original(e.headline, lab.lang, lab.mark, "tr-orig tl-orig")
    orig_head = f"<p>{orig_head}</p>\n    " if orig_head else ""
    orig_text = original(e.text, lab.lang, lab.mark, "tr-orig tl-orig")
    orig_text = f"\n      <p>{orig_text}</p>" if orig_text else ""
    return f"""<li class="tl-event{" is-covered" if e.posts else ""}" id="e-{esc(e.id)}" data-tags="{" ".join(e.tags)}">
  <time class="tl-date" datetime="{e.date.isoformat()}">{day_label(e.date, lab.lang)}</time>
  <div class="tl-body">
    <h4 class="tl-headline"><a class="tl-anchor" href="#e-{esc(e.id)}">{esc(e.headline_in(lab.lang))}</a>{covered}</h4>
    {orig_head}<ul class="chips tl-row-chips" aria-label="{esc(t["filed_under"])}">{tags}</ul>
    <div class="tl-detail" id="d-{esc(e.id)}">
      <p class="tl-text">{esc(e.text_in(lab.lang))}</p>{orig_text}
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
    out, year, first = [], "", True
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
        if first and evs:
            items = lab.keeper_item("tl-keeper") + "\n" + items
            first = False
        out.append(
            f'<section class="tl-month" id="{month}" data-month="{month}" aria-labelledby="h{month}">'
            f'<h3 class="tl-month-head" id="h{month}"><a href="#{month}">{month_label(month, lang=lab.lang)}</a>'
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
    options = "".join(
        f'<option value="{m}">{esc(month_label(m, lang=lab.lang))}</option>' for m in reversed(tl.months())
    )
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
    note = f'<p class="tl-lang-note">{esc(t["tl_translated_note"])}</p>' if english_note else ""
    pre = "" if lang == "en" else f"/{lang}"  # the corrections page in the reader's language
    method = "".join(
        f"<p>{t[k].replace('href="/corrections/"', f'href="{pre}/corrections/"')}</p>"
        for k in ("tl_method_1", "tl_method_2", "tl_method_3")
    )
    first, last = tl.events[0].date, tl.events[-1].date
    span = t["tl_span"].format(
        n=len(tl.events),
        first=month_label(first.strftime("%Y-%m"), lang=lang),
        last=month_label(last.strftime("%Y-%m"), lang=lang),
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
    scrub = scrubber(tl, t["tl_overview_label"], count, lang)
    return f"""<div class="tl" data-lang="{lang}" {data}>
{status}
{tag_filter(tl, lab)}
<details class="tl-method" id="method" open>
  <summary>{esc(t["tl_method"])}</summary>
  {method}
</details>
{note}
{controls(tl, lab)}
<figure class="tl-figure">
  {overview(tl, t["tl_overview_label"], count, lang)}
  <figcaption>{esc(span)} {esc(t["tl_overview_caption"])}</figcaption>
</figure>
<nav class="tl-scrub" aria-label="{esc(t["tl_overview_label"])}">{scrub}</nav>
<p class="tl-empty" hidden>{esc(t["tl_none"])}</p>
<div class="tl-list">
{listing(tl, lab)}
</div>
</div>"""


def teaser(tl: Timeline, lab: Labels, pre: str, listen: str = "") -> str:
    """The front page's strip: the last few events on a stitched line, Checkpoint at its head, the way on.

    listen is the reader's speech tag for the timeline update, on the heading row.
    """
    t, lang, tag_name = lab.t, lab.lang, lab.tag_name
    head = f'<li class="tt-keeper">{lab.keeper}</li>' if lab.keeper else ""
    last = newest_first(tl.events, key=lambda e: (e.date, e.id))[:TEASER]
    items = "".join(
        f'<li class="tt-item"><a href="{pre}/timeline/#e-{esc(e.id)}"><time datetime="{e.date.isoformat()}">'
        f'{full_date(e.date, lang)}</time><span class="tt-head">{esc(e.headline_in(lang))}</span>'
        f"{original(e.headline, lang, t.get('tr_original', ''), 'tr-orig tt-orig')}</a>"
        + (
            f'<a class="chip tt-tag" href="{pre}/timeline/tag/{e.tags[0]}/">{esc(tag_name(e.tags[0]))}</a>'
            if e.tags
            else ""
        )
        + "</li>"
        for e in last
    )
    return f"""<section class="tt" aria-labelledby="tt-head">
  <div class="head-row"><h2 class="frame-head tt-title" id="tt-head"><a href="{pre}/timeline/">{esc(t["tl_teaser_head"])}</a></h2>
  {listen}</div>
  <p class="tt-sub">{esc(t["tl_teaser_sub"])}</p>
  <ol class="tt-list{" has-keeper" if lab.keeper else ""}">{head}{items}</ol>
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
        "translations_note": (
            "headline and text are the originals; translations are Hard Felt's own (machine translation, checked by "
            "sample), not the sources' words."
        ),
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
                "translations": e.tr,
            }
            for e in tl.events
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def tag_listing(tl: Timeline, lab: Labels, slug: str, pre: str, *, every: bool = False) -> str:
    """The events with one tag, newest first, each linked to its place on the whole timeline (works without JS)."""
    evs = newest_first((e for e in tl.events if every or slug in e.tags), key=lambda e: (e.date, e.id))
    items = "".join(
        f'<li class="tl-tag-item"><time class="meta" datetime="{e.date.isoformat()}">{full_date(e.date, lab.lang)}'
        f'</time> <a href="{pre}/timeline/#e-{esc(e.id)}">{esc(e.headline_in(lab.lang))}</a>'
        f"{original(e.headline, lab.lang, lab.mark, 'tr-orig tl-orig')}"
        f' <ul class="chips tl-row-chips">'
        + "".join(
            f'<li><a class="chip tl-chip" href="{lab.filter_href(s)}">{esc(lab.tag_name(s))}</a></li>' for s in e.tags
        )
        + "</ul></li>"
        for e in evs
    )
    return f'<ol class="tl-tag-list">{lab.keeper_item("tl-tag-keeper")}{items}</ol>'


def tag_count(tl: Timeline, slug: str) -> int:
    """How many events carry the tag."""
    return sum(slug in e.tags for e in tl.events)
