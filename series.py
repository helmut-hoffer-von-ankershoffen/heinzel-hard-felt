"""The Heinzels' series (rulings 134 to 139): an index of series, a page per series and per item, and Atom feeds.

The data contract is `data/series.json` (JSON, which is valid YAML), written by the private repository's renderer;
SERIES.md describes it. This module only reads it. With no `data/series.json` the build makes no series page at all.

Two guards are the build's, not the producer's:
- an item goes on the site only with `"approved": true` (the owner's yes), and a series only with an approved item;
- a series whose `reveal` is not `public` fails the build: sealed Universe material never reaches a page.

A preview of every item, approved or not, into the site's own tree, for a local look and never for a commit:

    uv run --with markdown python series.py --data tools/fixtures/series/series.json --drafts

`--drafts` marks the pages "Preview, not published" and `noindex`; `git status` then shows series/ as new: leave it
uncommitted and delete it (`rm -r series`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "series.json"
VERSION = 1
KINDS = ("card", "comic", "postcard", "reel")
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
TITLE_WIDTH = 70  # the build's limit for <title>
ITEM_TITLE = 48  # the contract's limit for an item's title
HOUSE_LINE = "AI-made. Written at night, while you slept."

# The strings of the series pages, English for now: the pages are built in English only and stay `noindex` until
# they have translations (the sitemap lists every page in all four languages).
T = {
    "index_title": "Series",
    "index_intro": "The Heinzels' series: one signed line, card, strip or postcard at a time, sent by Hard Felt.",
    "no": "No.",
    "signed": "Signed by",
    "sent_by": "Sent by Hard Felt",
    "items": "items",
    "item": "item",
    "film": "Film, with sound",
    "film_silent": "Film, silent",
    "slides": "Slides",
    "sources": "Sources",
    "elsewhere": "Also posted on",
    "follow": "Follow",
    "subscribe": "Subscribe",
    "feed": "Feed of this series",
    "all_feed": "Feed of all series",
    "back_series": "All items of",
    "back_index": "All series",
    "previous": "Previous",
    "next": "Next",
    "preview": "Preview, not published. The owner has not approved this item.",
    "preview_all": "Preview, not published: built with items the owner has not approved.",
    "label": HOUSE_LINE,
    "genre": "Genre",
    "cadence": "Cadence",
    "format": "Format",
}


class ContractError(SystemExit):
    """The data does not keep the contract."""


def fail(where: str, problem: str) -> ContractError:
    """A contract error, with where it is."""
    return ContractError(f"series: {where}: {problem}")


# --- The contract ---------------------------------------------------------------------------------------------------


@dataclass
class Media:
    """A picture or film file, its path relative to the data file, and what it shows."""

    src: str
    width: int
    height: int
    alt: str


@dataclass
class Film:
    """A short film: the file, its poster (the still) and whether it has sound."""

    src: str
    width: int
    height: int
    sound: bool
    seconds: float


@dataclass
class Line:
    """One block of the text: who says it (none for a narrator or a quote), the words, a citation for a quote."""

    text: str
    who: str = ""
    cite: str = ""


@dataclass
class Link:
    """A titled link."""

    title: str
    url: str


@dataclass
class Item:
    """One post of a series."""

    n: int
    date: date
    title: str
    kind: str
    still: Media
    slides: list[Media]
    film: Film | None
    lines: list[Line]
    caption: str
    sources: list[Link]
    instagram: str
    youtube: str
    approved: bool
    series: Series | None = None

    @property
    def path(self) -> str:
        """The item's address."""
        assert self.series
        return f"/series/{self.series.slug}/{self.n}/"


@dataclass
class Owner:
    """A signer: the name, and the team page's slug when the character has one."""

    name: str
    team: str = ""


@dataclass
class Series:
    """One series and its items, newest first."""

    slug: str
    title: str
    owners: list[Owner]
    genre: str
    format: str
    cadence: str
    description: str
    accent: str
    cta: Link
    caption_end: str
    instagram: str
    youtube: str
    items: list[Item] = field(default_factory=list)

    @property
    def path(self) -> str:
        """The series' address."""
        return f"/series/{self.slug}/"

    @property
    def signed(self) -> str:
        """The signers' names as one phrase."""
        names = [o.name for o in self.owners]
        return " and ".join(names) if len(names) < 3 else ", ".join(names[:-1]) + " and " + names[-1]


@dataclass
class Channels:
    """The accounts the series post on; empty where none exists yet."""

    instagram: str = ""
    instagram_handle: str = ""
    youtube: str = ""
    youtube_name: str = ""


@dataclass
class Data:
    """The whole file, after the checks."""

    base: Path
    channels: Channels
    series: list[Series]


def need(obj: dict[str, object], key: str, kind: type, where: str) -> object:
    """A required field of the given type."""
    if key not in obj:
        raise fail(where, f"missing `{key}`")
    value = obj[key]
    if kind is float and isinstance(value, int):
        value = float(value)
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        raise fail(where, f"`{key}` must be {kind.__name__}")
    return value


def opt(obj: dict[str, object], key: str, default: str = "") -> str:
    """An optional string field; null is the default."""
    value = obj.get(key)
    if value is None:
        return default
    if not isinstance(value, str):
        raise fail(str(obj.get("slug") or key), f"`{key}` must be a string or null")
    return value


def https(url: str, where: str) -> str:
    """An absolute https address, or empty."""
    if url and not url.startswith("https://"):
        raise fail(where, f"{url!r} is not an https address")
    return url


def media(obj: object, base: Path, where: str) -> Media:
    """A picture: an existing file beside the data, with its size and alt text."""
    if not isinstance(obj, dict):
        raise fail(where, "a picture must be an object")
    m = Media(
        str(need(obj, "src", str, where)),
        int(need(obj, "width", int, where)),  # type: ignore[call-overload]
        int(need(obj, "height", int, where)),  # type: ignore[call-overload]
        str(need(obj, "alt", str, where)),
    )
    if not m.alt.strip():
        raise fail(where, "a picture needs alt text")
    if not (base / m.src).is_file():
        raise fail(where, f"no file {m.src}")
    return m


def film(obj: object, base: Path, where: str) -> Film | None:
    """A film, if there is one."""
    if obj is None:
        return None
    if not isinstance(obj, dict):
        raise fail(where, "`film` must be an object or null")
    f = Film(
        str(need(obj, "src", str, where)),
        int(need(obj, "width", int, where)),  # type: ignore[call-overload]
        int(need(obj, "height", int, where)),  # type: ignore[call-overload]
        bool(need(obj, "sound", bool, where)),
        float(need(obj, "seconds", float, where)),  # type: ignore[arg-type]
    )
    if not f.src.endswith(".mp4"):
        raise fail(where, "a film is an .mp4 file")
    if not (base / f.src).is_file():
        raise fail(where, f"no file {f.src}")
    return f


def item(obj: dict[str, object], base: Path, where: str) -> Item:
    """One item, checked."""
    n = int(need(obj, "n", int, where))  # type: ignore[call-overload]
    where = f"{where} No. {n}"
    kind = str(need(obj, "kind", str, where))
    if kind not in KINDS:
        raise fail(where, f"`kind` is one of {', '.join(KINDS)}")
    lines = [
        Line(str(need(x, "text", str, where)), opt(x, "who"), opt(x, "cite"))
        for x in need(obj, "lines", list, where)  # type: ignore[union-attr]
    ]
    if not lines:
        raise fail(where, "an item needs its text (`lines`)")
    sources = [
        Link(str(need(x, "title", str, where)), https(str(need(x, "url", str, where)), where))
        for x in obj.get("sources") or []  # type: ignore[union-attr]
    ]
    for line in lines:
        if line.cite and not sources:
            raise fail(where, "a quoted line needs the source it was copied from")
    title = str(need(obj, "title", str, where))
    if not title.strip() or len(title) > ITEM_TITLE:
        raise fail(where, f"`title` is 1 to {ITEM_TITLE} characters")
    return Item(
        n=n,
        date=date.fromisoformat(str(need(obj, "date", str, where))),
        title=title,
        kind=kind,
        still=media(obj.get("still"), base, f"{where} still"),
        slides=[media(x, base, f"{where} slide") for x in obj.get("slides") or []],  # type: ignore[union-attr]
        film=film(obj.get("film"), base, f"{where} film"),
        lines=lines,
        caption=opt(obj, "caption"),
        sources=sources,
        instagram=https(opt(obj, "instagram"), where),
        youtube=https(opt(obj, "youtube"), where),
        approved=obj.get("approved") is True,
    )


def one_series(obj: dict[str, object], base: Path) -> Series:
    """One series and its items, checked."""
    slug = str(need(obj, "slug", str, "a series"))
    if not SLUG.fullmatch(slug):
        raise fail(slug, "the slug is lower case words joined by hyphens")
    if obj.get("reveal") != "public":
        raise fail(slug, "`reveal` must be `public`: sealed or hinted material never reaches the site")
    cta = need(obj, "cta", dict, slug)
    accent = opt(obj, "accent", "#383733")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
        raise fail(slug, "`accent` is a colour like #3c6b3f")
    s = Series(
        slug=slug,
        title=str(need(obj, "title", str, slug)),
        owners=[
            Owner(str(need(o, "name", str, slug)), opt(o, "team"))
            for o in need(obj, "owners", list, slug)  # type: ignore[union-attr]
        ],
        genre=str(need(obj, "genre", str, slug)),
        format=str(need(obj, "format", str, slug)),
        cadence=str(need(obj, "cadence", str, slug)),
        description=str(need(obj, "description", str, slug)),
        accent=accent,
        cta=Link(str(need(cta, "text", str, slug)), str(need(cta, "url", str, slug))),  # type: ignore[arg-type]
        caption_end=opt(obj, "caption_end"),
        instagram=https(opt(obj, "instagram"), slug),
        youtube=https(opt(obj, "youtube"), slug),
    )
    if not s.owners:
        raise fail(slug, "a series is signed by at least one Heinzel")
    items = [item(x, base, slug) for x in need(obj, "items", list, slug)]  # type: ignore[union-attr]
    numbers = [i.n for i in items]
    if len(set(numbers)) != len(numbers):
        raise fail(slug, "two items share a number")
    for i in items:
        i.series = s
    s.items = sorted(items, key=lambda i: i.n, reverse=True)
    return s


def load(path: Path, *, drafts: bool) -> Data:
    """Read and check the data; without `drafts` keep only approved items and the series that have one."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("version") != VERSION:
        raise fail(path.name, f"`version` must be {VERSION}")
    base = path.parent / str(raw.get("media", "."))
    ch = raw.get("channels") or {}
    ig, yt = ch.get("instagram") or {}, ch.get("youtube") or {}
    channels = Channels(
        https(opt(ig, "url"), "channels"), opt(ig, "handle"), https(opt(yt, "url"), "channels"), opt(yt, "name")
    )
    series = [one_series(x, base) for x in raw.get("series") or []]
    slugs = [s.slug for s in series]
    if len(set(slugs)) != len(slugs):
        raise fail(path.name, "two series share a slug")
    if not drafts:
        for s in series:
            s.items = [i for i in s.items if i.approved]
        series = [s for s in series if s.items]
    return Data(base, channels, series)


# --- Pages ----------------------------------------------------------------------------------------------------------


@dataclass
class Out:
    """Where the pages go, and the build's shell and helpers (the build module)."""

    b: ModuleType
    ctx: object
    data: Data
    drafts: bool
    media: dict[str, str] = field(default_factory=dict)  # data-relative file -> site path
    accents_version: str = ""

    def esc(self, value: str) -> str:
        """Escape for HTML."""
        return self.b.esc(value)

    def url(self, src: str) -> str:
        """The site path of a media file; copied on first use."""
        if src not in self.media:
            # the content's hash in the name: a replaced file gets a new address, past every cache
            digest = hashlib.sha256((self.data.base / src).read_bytes()).hexdigest()[:8]
            path = Path(src.replace("/", "-"))
            target = f"/series/media/{path.stem}-{digest}{path.suffix}"
            self.media[src] = target
        return self.media[src]


def owners_html(o: Out, s: Series) -> str:
    """The signers, linked to their team pages where they have one."""
    parts = []
    for owner in s.owners:
        name = o.esc(owner.name)
        parts.append(f'<a href="/team/{owner.team}/">{name}</a>' if owner.team else name)
    return " and ".join(parts)


def img(o: Out, m: Media, css: str = "", *, lazy: bool = True) -> str:
    """A picture at its own size."""
    loading = ' loading="lazy"' if lazy else ""
    cls = f' class="{css}"' if css else ""
    return (
        f'<img{cls} src="{o.url(m.src)}" width="{m.width}" height="{m.height}" alt="{o.esc(m.alt)}"'
        f'{loading} decoding="async">'
    )


def item_label(i: Item) -> str:
    """No. 3"""
    return f"{T['no']} {i.n}"


def preview_note(o: Out, i: Item | None = None) -> str:
    """The banner on an unapproved item, or on pages built with drafts."""
    if not o.drafts or (i and i.approved):
        return ""
    return f'<p class="series-preview" role="note">{o.esc(T["preview" if i else "preview_all"])}</p>'


def follow(o: Out, s: Series | None) -> str:
    """Where to follow: the series' or the house's Instagram and YouTube, the feed, the newsletter."""
    ch = o.data.channels
    links = []
    ig = (s.instagram if s else "") or ch.instagram
    yt = (s.youtube if s else "") or ch.youtube
    if ig:
        handle = f" @{ch.instagram_handle}" if ch.instagram_handle and ig == ch.instagram else ""
        links.append(f'<a href="{ig}" rel="noopener">Instagram{o.esc(handle)} ↗</a>')
    if yt:
        name = f" {ch.youtube_name}" if ch.youtube_name and yt == ch.youtube else ""
        links.append(f'<a href="{yt}" rel="noopener">YouTube{o.esc(name)} ↗</a>')
    feed = f"{s.path}atom.xml" if s else "/series/atom.xml"
    links.append(f'<a href="{feed}">{o.esc(T["feed"] if s else T["all_feed"])}</a>')
    items = "".join(f"<li>{x}</li>" for x in links)
    return f"""<section class="series-follow" aria-label="{o.esc(T["follow"])}">
  <h2 class="frame-head">{o.esc(T["subscribe"])}</h2>
  {o.b.newsletter_line(o.ctx)}
  <ul class="series-links">{items}</ul>
</section>"""


def cta_box(o: Out, s: Series, i: Item | None = None) -> str:
    """The series' own call to action; `{url}` in its address becomes the page's own address, escaped."""
    href = s.cta.url.replace("{url}", quote(o.b.SITE + (i.path if i else s.path), safe=""))
    rel = ' rel="noopener"' if href.startswith("https://") else ""
    return f'<p class="series-cta"><a href="{o.esc(href)}"{rel}>{o.esc(s.cta.title)}</a></p>'


def media_block(o: Out, i: Item) -> str:
    """The film with its still as poster, then the slides; without a film the slides, else the still."""
    gallery = ""
    if i.slides:
        slides = "".join(
            f'<li id="slide-{k}">{img(o, m, lazy=k > 1 or bool(i.film))}<span class="meta">{k} / {len(i.slides)}</span></li>'
            for k, m in enumerate(i.slides, 1)
        )
        gallery = f"""<figure class="series-media">
  <ol class="series-slides" aria-label="{o.esc(T["slides"])}">{slides}</ol>
</figure>"""
    if i.film:
        f = i.film
        note = T["film"] if f.sound else T["film_silent"]
        muted = "" if f.sound else " muted"
        return f"""<figure class="series-media series-film">
  <video controls playsinline preload="none"{muted} poster="{o.url(i.still.src)}" width="{f.width}" height="{f.height}"
    aria-label="{o.esc(i.still.alt)}"><source src="{o.url(f.src)}" type="video/mp4">{img(o, i.still, lazy=False)}</video>
  <figcaption class="meta">{o.esc(note)}, {f.seconds:g} s</figcaption>
</figure>
{gallery}"""
    if gallery:
        return gallery
    return f'<figure class="series-media">{img(o, i.still, lazy=False)}</figure>'


def text_block(o: Out, i: Item) -> str:
    """The words: quotes with their citation, spoken lines with their speaker."""
    out = []
    for line in i.lines:
        if line.cite:
            out.append(
                f'<blockquote class="series-quote"><p>{o.esc(line.text)}</p>'
                f"<footer><cite>{o.esc(line.cite)}</cite></footer></blockquote>"
            )
        elif line.who:
            out.append(f'<p class="series-line"><b>{o.esc(line.who)}:</b> {o.esc(line.text)}</p>')
        else:
            out.append(f'<p class="series-line">{o.esc(line.text)}</p>')
    return f'<div class="series-text">{"".join(out)}</div>'


def doc_title(s: Series, i: Item) -> str:
    """The <title>: the longest form that keeps within the build's 70 characters."""
    for title in (f"{s.title}, {item_label(i)}: {i.title} · Hard Felt", f"{i.title} · {s.title} · Hard Felt"):
        if len(title) <= TITLE_WIDTH:
            return title
    return f"{i.title} · Hard Felt"


def item_page(o: Out, s: Series, i: Item, older: Item | None, newer: Item | None) -> str:
    """One item: preview, film or slides, text, caption, the call to action, links, sources, subscribe."""
    b, e = o.b, o.esc
    head = b.Head(
        f"{s.title}, {item_label(i)}: {i.title}",
        f"{s.title} by {s.signed}, {item_label(i)}: {i.title}. Sent by Hard Felt.",
        i.path,
        kind="article",
        doc_title=doc_title(s, i),
        image=b.Image(o.url(i.still.src), i.still.width, i.still.height, i.still.alt),
        robots="noindex",
        localized=False,
        large=True,
    )
    caption = " ".join(x for x in (i.caption, s.caption_end or HOUSE_LINE) if x)
    elsewhere = [(n, u) for n, u in (("Instagram", i.instagram), ("YouTube", i.youtube)) if u]
    elsewhere_html = ""
    if elsewhere:
        links = "".join(f'<li><a href="{u}" rel="noopener">{n} ↗</a></li>' for n, u in elsewhere)
        elsewhere_html = f"""<section class="frame" aria-label="{e(T["elsewhere"])}">
  <h2 class="frame-head">{e(T["elsewhere"])}</h2><ul class="series-links">{links}</ul></section>"""
    sources_html = ""
    if i.sources:
        rows = "".join(f'<li><a href="{x.url}" rel="noopener">{e(x.title)}</a></li>' for x in i.sources)
        sources_html = f"""<section class="frame" aria-label="{e(T["sources"])}">
  <h2 class="frame-head">{e(T["sources"])}</h2><ol class="references">{rows}</ol></section>"""
    steps = []
    if newer:
        steps.append(f'<a rel="next" href="{newer.path}">{e(T["next"])}: {e(item_label(newer))}</a>')
    if older:
        steps.append(f'<a rel="prev" href="{older.path}">{e(T["previous"])}: {e(item_label(older))}</a>')
    body = f"""{b.masthead(o.ctx, i.path, home=False)}
<main id="main">
<article class="post page series-item series-{s.slug}">
  <header class="post-head">
    <p class="kicker"><a class="meta" href="{s.path}">{e(s.title)}</a><span class="meta">{e(item_label(i))}</span>
      <time class="meta" datetime="{i.date.isoformat()}">{b.long_date(i.date, "en")}</time></p>
    <h1 class="post-title">{e(i.title)}</h1>
    <p class="series-by">{e(T["signed"])} {owners_html(o, s)}. {e(T["sent_by"])}.</p>
    {preview_note(o, i)}
    <div class="stitch" aria-hidden="true"></div>
  </header>
  <div class="post-body">
{media_block(o, i)}
{text_block(o, i)}
<p class="series-caption">{e(caption)}</p>
{cta_box(o, s, i)}
{elsewhere_html}
{sources_html}
{follow(o, s)}
<nav class="series-steps" aria-label="{e(s.title)}">{"".join(steps)}
  <a href="{s.path}">{e(T["back_series"])} {e(s.title)}</a></nav>
  </div>
</article>
</main>"""
    return finish_page(o, head, body, s)


def tile(o: Out, i: Item, label: str, title: str, href: str) -> str:
    """A card in a grid: the still, a label, a title."""
    e = o.esc
    return f"""<li class="series-tile">
  <a href="{href}">{img(o, i.still)}<span class="meta">{e(label)}</span><span class="series-tile-title">{e(title)}</span></a>
</li>"""


def series_page(o: Out, s: Series) -> str:
    """A series: who signs it, what it is, its call to action and follow links, its items newest first."""
    b, e = o.b, o.esc
    newest = s.items[0]
    head = b.Head(
        s.title,
        f"{s.title}, a series by {s.signed}: {s.description}",
        s.path,
        image=b.Image(o.url(newest.still.src), newest.still.width, newest.still.height, newest.still.alt),
        robots="noindex",
        localized=False,
        large=True,
    )
    tiles = "".join(
        tile(o, i, f"{item_label(i)} · {b.long_date(i.date, 'en')}", i.title, i.path) for i in s.items
    )
    facts = "".join(
        f"<div><dt>{e(T[k])}</dt><dd>{e(v)}</dd></div>"
        for k, v in (("genre", s.genre), ("format", s.format), ("cadence", s.cadence))
    )
    body = f"""{b.masthead(o.ctx, s.path, home=False)}
<main id="main">
<article class="post page series-page series-{s.slug}">
  <header class="post-head">
    <p class="kicker"><a class="meta" href="/series/">{e(T["index_title"])}</a></p>
    <h1 class="post-title">{e(s.title)}</h1>
    <p class="series-by">{e(T["signed"])} {owners_html(o, s)}. {e(T["sent_by"])}.</p>
    <p class="standfirst">{e(s.description)}</p>
    {preview_note(o)}
    <div class="stitch" aria-hidden="true"></div>
  </header>
  <div class="post-body">
<dl class="series-facts">{facts}</dl>
{cta_box(o, s)}
<ul class="series-grid">{tiles}</ul>
{follow(o, s)}
  </div>
</article>
</main>"""
    return finish_page(o, head, body, s)


def index_page(o: Out) -> str:
    """Every series, with its newest still, its signers and how often it comes."""
    b, e = o.b, o.esc
    head = b.Head(T["index_title"], T["index_intro"], "/series/", robots="noindex", localized=False)
    tiles = "".join(
        tile(
            o,
            s.items[0],
            f"{s.signed} · {s.cadence} · {len(s.items)} {T['item'] if len(s.items) == 1 else T['items']}",
            s.title,
            s.path,
        )
        for s in o.data.series
    )
    body = f"""{b.masthead(o.ctx, "/series/", home=False)}
<main id="main">
<article class="post page series-index">
  <header class="post-head">
    <h1 class="post-title">{e(T["index_title"])}</h1>
    <p class="standfirst">{e(T["index_intro"])}</p>
    {preview_note(o)}
    <div class="stitch" aria-hidden="true"></div>
  </header>
  <div class="post-body">
<ul class="series-grid">{tiles}</ul>
{follow(o, None)}
  </div>
</article>
</main>"""
    return finish_page(o, head, body, None)


def finish_page(o: Out, head: object, body: str, s: Series | None) -> str:
    """The build's shell, English only, with the series' feed in the head."""
    text = o.b.page(o.ctx, head, body)
    # English only: the language switch stays (every page has one) and sends the other languages to their front page
    text = re.sub(r'href="/(de|fr|zh)/series/[^"]*"', r'href="/\1/"', text)
    feeds = f'<link rel="stylesheet" href="/series/accents.css?v={o.accents_version}">\n'
    feeds += '<link rel="alternate" type="application/atom+xml" title="Hard Felt: Series" href="/series/atom.xml">'
    if s:
        feeds += (
            f'\n<link rel="alternate" type="application/atom+xml" title="Hard Felt: {o.esc(s.title)}"'
            f' href="{s.path}atom.xml">'
        )
    return text.replace("</head>", f"{feeds}\n</head>", 1)


def stamp(i: Item) -> str:
    """A stable timestamp for the feed: the item's day, ordered by number."""
    return datetime(i.date.year, i.date.month, i.date.day, 12, min(i.n, 59), tzinfo=UTC).isoformat()


def feed(o: Out, items: list[Item], title: str, rest: str) -> str:
    """An Atom feed of items, each with its still, text and caption."""
    e, site = o.esc, o.b.SITE
    items = sorted(items, key=lambda i: (i.date, i.n), reverse=True)
    updated = stamp(items[0]) if items else datetime.now(UTC).isoformat()
    entries = []
    for i in items:
        s = i.series
        assert s
        words = "".join(f"<p>{e(x.who + ': ') if x.who else ''}{e(x.text)}</p>" for x in i.lines)
        content = f'<p><img src="{site}{o.url(i.still.src)}" alt="{e(i.still.alt)}"></p>{words}'
        entries.append(f"""  <entry>
    <title>{e(f"{s.title}, {item_label(i)}: {i.title}")}</title>
    <link href="{site}{i.path}"/>
    <id>{site}{i.path}</id>
    <published>{stamp(i)}</published>
    <updated>{stamp(i)}</updated>
    <author><name>{e(s.signed)}</name></author>
    <category term="{s.slug}" label="{e(s.title)}"/>
    <content type="html">{e(content)}</content>
  </entry>
""")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="en">
  <title>{e(title)}</title>
  <link href="{site}{rest}"/>
  <link rel="self" href="{site}{rest}atom.xml"/>
  <id>{site}{rest}</id>
  <updated>{updated}</updated>
  <author><name>Hard Felt</name></author>
{"".join(entries)}</feed>
"""


def write_all(b: ModuleType, ctx: object, data: Data, *, drafts: bool = False) -> list[str]:
    """Write the index, each series and item page, the feeds and the media; return the pages written."""
    o = Out(b, ctx, data, drafts)
    # The series' colours as a stylesheet: the CSP allows no inline style.
    accents = "".join(f".series-{s.slug} {{ --accent: {s.accent}; }}\n" for s in data.series)
    o.accents_version = hashlib.sha256(accents.encode()).hexdigest()[:8]
    b.write("/series/accents.css", accents)
    pages = ["/series/index.html"]
    b.write("/series/index.html", index_page(o))
    everything: list[Item] = []
    for s in data.series:
        b.write(f"{s.path}index.html", series_page(o, s))
        pages.append(f"{s.path}index.html")
        for k, i in enumerate(s.items):
            newer = s.items[k - 1] if k else None
            older = s.items[k + 1] if k + 1 < len(s.items) else None
            b.write(f"{i.path}index.html", item_page(o, s, i, older, newer))
            pages.append(f"{i.path}index.html")
        b.write(f"{s.path}atom.xml", feed(o, s.items, f"Hard Felt: {s.title}", s.path))
        everything += s.items
    b.write("/series/atom.xml", feed(o, everything, "Hard Felt: Series", "/series/"))
    for rel in ["/series/atom.xml", *(f"{s.path}atom.xml" for s in data.series)]:
        b.seo.check_feed(rel, (b.ROOT / rel.lstrip("/")).read_text(encoding="utf-8"), b.SITE, b.fail)
    for src, target in o.media.items():
        out = b.ROOT / target.lstrip("/")
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(data.base / src, out)
    return pages


def build(b: ModuleType, ctx: object) -> list[str]:
    """Called by build.py: the series pages from data/series.json, approved items only; nothing without the file."""
    if not DATA.is_file():
        return []
    return write_all(b, ctx, load(DATA, drafts=False))


def main() -> int:
    """Preview: render the given data into the site's tree, with drafts if asked."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--drafts", action="store_true", help="include unapproved items, marked as a preview")
    args = parser.parse_args()
    import build as b

    data = load(args.data.resolve(), drafts=args.drafts)
    if (b.ROOT / "series").exists():
        shutil.rmtree(b.ROOT / "series")
    ctx = b.Ctx(lang="en", t=b.load_chrome()["en"], tags=b.load_tags())
    pages = write_all(b, ctx, data, drafts=args.drafts)
    sys.stdout.write(f"series: {len(data.series)} series, {len(pages)} pages into {b.ROOT / 'series'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
