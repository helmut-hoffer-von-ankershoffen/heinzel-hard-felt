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
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "series.json"
POSTERS = ROOT / "data" / "posters"  # each film's first frame, made once by the build and committed
VERSION = 1
KINDS = ("card", "comic", "postcard", "reel")
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
TITLE_WIDTH = 70  # the build's limit for <title>
ITEM_TITLE = 48  # the contract's limit for an item's title
HOUSE_LINE = "AI-made. Written at night, while you slept."

# The strings of the series pages, English for now: the pages are built in English only and stay `noindex` until
# they have translations (the sitemap lists every page in all four languages).
T = {
    "index_title": "Shorts",
    "index_intro": "The Heinzels' Shorts: one signed line, card, strip or postcard at a time, sent by Hard Felt.",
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
    "feed": "RSS of these Shorts",
    "all_feed": "RSS of all Shorts",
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
    "share": "Share",
    "share_copy": "Copy link",
    "share_copied": "Copied",
    "share_mail": "Email",
    "share_messages": "Messages",
    "share_failed": "Copy the address from the bar above",
    "back": "Back",
    "back_blog": "Back to Blog",
    "only": "Only this series",
    "unfilter": "Show all Shorts",
    "close": "Close",
    "filter": "Show",
    "all": "All Shorts",
    "like": "Like",
    "sound": "Sound on or off",
    "play": "Play with sound",
    "more": "Words and sources",
    "pages": "Pages",
    "end": "That is every Short for now.",
    "end_home": "Back to Hard Felt",
    "makers": "Who makes them",
    "watch": "Watch as Shorts",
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
    music: bool = False  # the sound is a real music theme, not the code-made sound the owner rejected

    @property
    def playable(self) -> bool:
        """Shown on the page: silent, or with real music; otherwise the still stands in until the music exists."""
        return not self.sound or self.music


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
        return f"/shorts/{self.series.slug}/{self.n}/"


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
        return f"/shorts/{self.slug}/"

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
        obj.get("music") is True,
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
            path = Path(Path(src).name if Path(src).is_absolute() else src.replace("/", "-"))
            target = f"/shorts/media/{path.stem}-{digest}{path.suffix}"
            self.media[src] = target
        return self.media[src]


def poster(o: Out, f: Film) -> str:
    """A film's poster: its first frame, in the film's own shape, so the player neither shows bars nor jumps.

    Named by the film's content and committed, so ffmpeg runs only for a new or changed film and the built files stay
    the same on any machine. A film from outside `data/` (the fixtures) gets its frame in a temporary folder.
    """
    source = o.data.base / f.src
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:8]
    folder = POSTERS if source.resolve().is_relative_to(ROOT / "data") else Path(tempfile.gettempdir())
    target = folder / f"{Path(f.src).stem}-poster-{digest}.jpg"
    if not target.is_file():
        folder.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-frames:v", "1", "-q:v", "3", str(target)]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError) as err:
            raise fail(f.src, f"no poster: ffmpeg could not read the first frame ({err})") from err
    return o.url(str(target))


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
    feed = f"{s.path}atom.xml" if s else "/shorts/atom.xml"
    links.append(f'<a href="{feed}">{o.esc(T["feed"] if s else T["all_feed"])}</a>')
    items = "".join(f"<li>{x}</li>" for x in links)
    return f"""<section class="series-follow" aria-label="{o.esc(T["follow"])}">
  <h2 class="frame-head">{o.esc(T["subscribe"])}</h2>
  {o.b.newsletter_line(o.ctx)}
  <ul class="series-links">{items}</ul>
</section>"""


def share_box(o: Out, url: str, title: str, text: str, image: str, label: str, mail: str, css: str = "") -> str:
    """A share button: the system share sheet where the browser has one (shorts.js), with the card as a file where
    it may be shared; otherwise copy link, email and messages. Without script the button is the mail link."""
    e = o.esc
    body = quote(f"{text} {url}", safe="")
    sms = f"sms:?&body={body}"
    return f"""<div class="share{" " + css if css else ""}" data-url="{e(url)}" data-title="{e(title)}" data-text="{e(text)}" data-image="{e(image)}">
  <a class="share-go" href="{e(mail)}">{e(label)}</a>
  <div class="share-fallback" hidden><button type="button" class="share-copy" data-done="{e(T["share_copied"])}" data-failed="{e(T["share_failed"])}">{e(T["share_copy"])}</button>
    <a href="{e(mail)}">{e(T["share_mail"])}</a><a href="{e(sms)}">{e(T["share_messages"])}</a></div>
</div>"""


def share_text(s: Series, i: Item | None) -> tuple[str, str]:
    """The title and short text a share carries."""
    if i:
        return f"{s.title}, {item_label(i)}: {i.title}", f"{s.title} by {s.signed}, sent by Hard Felt."
    return f"{s.title} · Hard Felt", s.description


def mail_link(o: Out, s: Series, url: str, title: str, text: str) -> str:
    """The series' own mail address with `{url}` filled in, or a plain mail with the title and the address."""
    if s.cta.url.startswith("mailto:") and "{url}" in s.cta.url:
        return s.cta.url.replace("{url}", quote(url, safe=""))
    return f"mailto:?subject={quote(title, safe='')}&body={quote(text + ' ' + url, safe='')}"


def cta_box(o: Out, s: Series, i: Item | None = None) -> str:
    """The series' own call to action. One whose address holds `{url}` sends the page on: it is a share button."""
    url = o.b.SITE + (i.path if i else s.path)
    if "{url}" in s.cta.url:
        title, text = share_text(s, i)
        still = (i or s.items[0]).still
        box = share_box(o, url, title, text, o.url(still.src), s.cta.title, mail_link(o, s, url, title, text))
        return f'<div class="series-cta">{box}</div>'
    href = s.cta.url
    rel = ' rel="noopener"' if href.startswith("https://") else ""
    return f'<p class="series-cta"><a href="{o.esc(href)}"{rel}>{o.esc(s.cta.title)}</a></p>'


def media_block(o: Out, i: Item) -> str:
    """The film with its still as poster, then the slides; without a film the slides, else the still."""
    gallery = ""
    if i.slides:
        slides = "".join(
            f'<li id="slide-{k}">{img(o, m, lazy=k > 1 or bool(i.film and i.film.playable))}<span class="meta">{k} / {len(i.slides)}</span></li>'
            for k, m in enumerate(i.slides, 1)
        )
        gallery = f"""<figure class="series-media">
  <ol class="series-slides" aria-label="{o.esc(T["slides"])}">{slides}</ol>
</figure>"""
    if i.film and i.film.playable:
        f = i.film
        note = T["film"] if f.sound else T["film_silent"]
        muted = "" if f.sound else " muted"
        return f"""<figure class="series-media series-film">
  <video controls playsinline preload="none"{muted} poster="{poster(o, f)}" width="{f.width}" height="{f.height}"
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


# item pages are the stream, opened at that Short (stream_page)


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
    <p class="kicker"><a class="meta" href="/shorts/">{e(T["index_title"])}</a></p>
    <h1 class="post-title">{e(s.title)}</h1>
    <p class="series-by">{e(T["signed"])} {owners_html(o, s)}. {e(T["sent_by"])}.</p>
    <p class="standfirst">{e(s.description)}</p>
    {preview_note(o)}
    <div class="stitch" aria-hidden="true"></div>
  </header>
  <div class="post-body">
<dl class="series-facts">{facts}</dl>
{cta_box(o, s)}
<p class="series-watch"><a href="/shorts/?series={s.slug}">{e(T["watch"])} →</a></p>
<ul class="series-grid">{tiles}</ul>
{follow(o, s)}
  </div>
</article>
</main>"""
    return finish_page(o, head, body, s)


ICON_SHARE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M7.5 7.5 12 3l4.5 4.5M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/></svg>'
ICON_HEART = '<svg viewBox="0 0.5 24 24" aria-hidden="true"><path d="M12 20.5s-7.5-4.6-9.2-9.4C1.6 7.6 4 4.5 7.3 4.5c2 0 3.6 1.1 4.7 2.7 1.1-1.6 2.7-2.7 4.7-2.7 3.3 0 5.7 3.1 4.5 6.6-1.7 4.8-9.2 9.4-9.2 9.4z"/></svg>'
ICON_SOUND = '<svg viewBox="0.8 0 24 24" aria-hidden="true"><path d="M4 9h4l5-4v14l-5-4H4z"/><path class="wave" d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/><path class="mute" d="M16 9l6 6M22 9l-6 6"/></svg>'
ICON_PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>'
ICON_MORE = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/></svg>'


def short(o: Out, s: Series, i: Item, eager: bool) -> str:
    """One Short in the stream: full screen, the picture or film, the words over it, like, share, sound, more."""
    e = o.esc
    url = o.b.SITE + i.path
    title, text = share_text(s, i)
    load = "eager" if eager else "lazy"
    backdrop = f'<img class="short-bg" src="{o.url(i.still.src)}" alt="" aria-hidden="true" width="{i.still.width}" height="{i.still.height}" loading="{load}" decoding="async">'
    sound = ""
    if i.film and i.film.playable:
        f = i.film
        media = (
            f'<video class="short-film"{"" if f.sound else " muted data-silent"} playsinline loop preload="none" poster="{poster(o, f)}"'
            f' width="{f.width}" height="{f.height}" aria-label="{e(i.still.alt)}" data-src="{o.url(f.src)}"></video>'
            f'<button type="button" class="short-play" aria-label="{e(T["play"])}" hidden>{ICON_PLAY}</button>'
        )
        sound = f'<button type="button" class="short-btn short-sound" aria-pressed="true" aria-label="{e(T["sound"])}">{ICON_SOUND}</button>'
    elif i.slides:
        pages = "".join(
            f'<li>{img(o, m, "short-pic", lazy=not (eager and k == 0))}</li>' for k, m in enumerate(i.slides)
        )
        dots = "".join(f'<span class="short-dot{" on" if k == 0 else ""}"></span>' for k in range(len(i.slides)))
        media = f"""<ol class="short-pages" aria-label="{e(T["pages"])}">{pages}</ol>
      <div class="short-dots" aria-hidden="true">{dots}</div>"""
    else:
        media = img(o, i.still, "short-pic", lazy=not eager)
    words = text_block(o, i)
    caption = " ".join(x for x in (i.caption, s.caption_end or HOUSE_LINE) if x)
    sources = ""
    if i.sources:
        rows = "".join(f'<li><a href="{x.url}" rel="noopener">{e(x.title)}</a></li>' for x in i.sources)
        sources = f'<h4>{e(T["sources"])}</h4><ol class="references">{rows}</ol>'
    elsewhere = " · ".join(
        f'<a href="{u}" rel="noopener">{n} ↗</a>' for n, u in (("Instagram", i.instagram), ("YouTube", i.youtube)) if u
    )
    elsewhere = f'<p class="meta">{e(T["elsewhere"])}: {elsewhere}</p>' if elsewhere else ""
    share = share_box(o, url, title, text, o.url(i.still.src), T["share"], mail_link(o, s, url, title, text), "short-share")
    kind = "is-film" if sound or (i.film and i.film.playable) else "is-card"
    return f"""<article class="short {kind} series-{s.slug}" id="{s.slug}-{i.n}" data-key="{s.slug}/{i.n}" data-series="{s.slug}"
  data-path="{i.path}" data-title="{e(doc_title(s, i))}" aria-label="{e(s.title)}, {e(item_label(i))}: {e(i.title)}">
  {backdrop}
  <div class="short-frame">
    <div class="short-media">{media}</div>
    <div class="short-band">
    <div class="short-info">
      <p class="short-kicker"><a class="short-series" href="/shorts/?series={s.slug}" data-series="{s.slug}" title="{e(T["only"])}">{e(s.title)}</a> · {e(item_label(i))}</p>
      <h2 class="short-title"><a href="{i.path}">{e(i.title)}</a></h2>
      <p class="short-by">{e(T["signed"])} {owners_html(o, s)} · <time class="short-date" datetime="{i.date.isoformat()}">{o.b.long_date(i.date, "en")}</time></p>
    </div>
    <div class="short-actions">
      <button type="button" class="short-btn short-like" aria-pressed="false" data-key="{s.slug}/{i.n}" aria-label="{e(T["like"])}">{ICON_HEART}<span class="short-count"></span></button>
      {share.replace('class="share-go"', f'class="share-go short-btn" aria-label="{e(T["share"])}"').replace(f">{e(T['share'])}</a>", f">{ICON_SHARE}</a>", 1)}
      {sound}
      <details class="short-more"><summary class="short-btn" aria-label="{e(T["more"])}">{ICON_MORE}</summary>
        <div class="short-sheet">
          <button type="button" class="short-sheet-close" aria-label="{e(T["close"])}"><span aria-hidden="true">×</span></button>
          <h3>{e(i.title)}</h3>
          {words}
          <p class="series-caption">{e(caption)}</p>
          {cta_box(o, s, i) if "{url}" not in s.cta.url else ""}
          {sources}
          {elsewhere}
          <p class="short-sheet-more"><a href="{s.path}">{e(T["back_series"])} {e(s.title)} →</a></p>
        </div>
      </details>
    </div>
    </div>
  </div>
</article>"""


def stream_page(o: Out, start: Item | None) -> str:
    """The Shorts as a full-screen vertical stream (shorts.js: snap, autoplay with sound, address follows the Short).
    /shorts/ starts at the newest; /shorts/<slug>/<n>/ is the same stream opened at that Short, with its own preview."""
    b, e = o.b, o.esc
    items = sorted(((s, i) for s in o.data.series for i in s.items), key=lambda x: (x[1].date, x[1].n), reverse=True)
    if start:
        s0 = start.series
        assert s0
        head = b.Head(
            f"{s0.title}, {item_label(start)}: {start.title}",
            f"{s0.title} by {s0.signed}, {item_label(start)}: {start.title}. A Short, sent by Hard Felt.",
            start.path,
            kind="article",
            doc_title=doc_title(s0, start),
            image=b.Image(o.url(start.still.src), start.still.width, start.still.height, start.still.alt),
            robots="noindex",
            localized=False,
            large=True,
        )
    else:
        n0 = items[0][1]
        head = b.Head(
            T["index_title"],
            T["index_intro"],
            "/shorts/",
            image=b.Image(o.url(n0.still.src), n0.still.width, n0.still.height, n0.still.alt),
            robots="noindex",
            localized=False,
            large=True,
        )
    shorts = "\n".join(
        short(o, s, i, eager=(i is start) or (start is None and k == 0)) for k, (s, i) in enumerate(items)
    )
    options = f'<option value="">{e(T["all"])}</option>' + "".join(
        f'<option value="{s.slug}">{e(s.title)}</option>' for s in o.data.series
    )
    tiles = "".join(
        tile(o, s.items[0], f"{s.signed} · {s.cadence}", s.title, s.path) for s in o.data.series
    )
    start_attr = f' data-start="{start.series.slug}-{start.n}"' if start and start.series else ""
    # the site's masthead stays in the page (every page has the navigation); the stream hides it while it runs
    body = f"""{b.masthead(o.ctx, start.path if start else "/shorts/", home=False)}
<div class="stream-app">
<header class="stream-head">
  <h1 class="visually-hidden">{e(head.title if hasattr(head, "title") else T["index_title"])}</h1>
  <a class="stream-back" href="/"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg><span>{e(T["back_blog"])}</span></a>
  <label class="stream-filter"><span class="visually-hidden">{e(T["filter"])}</span><select>{options}</select></label>
  <a class="stream-unfilter" href="/shorts/" aria-label="{e(T["unfilter"])}" hidden><span aria-hidden="true">×</span></a>
</header>
<main id="main" class="stream" tabindex="-1"{start_attr}>
{shorts}
<section class="stream-end" aria-label="{e(T["makers"])}">
  <p class="stream-end-lead">{e(T["end"])}</p>
  <h2 class="frame-head">{e(T["makers"])}</h2>
  <ul class="series-grid">{tiles}</ul>
  <p class="series-links stream-social">{b.social(handle=True)}</p>
  <p class="series-links"><a href="/">{e(T["end_home"])}</a> <a href="/shorts/atom.xml">{e(T["all_feed"])}</a></p>
</section>
</main>
</div>"""
    return finish_page(o, head, body, start.series if start else None)


def team_section(b: ModuleType, ctx: object, head: str, note: str, signs: str) -> str:
    """The Team page's Shorts: every Heinzel who signs a published Short, from the data, so a new one appears by
    itself. The picture is the newest card of their Shorts; the name links to their page where they have one."""
    if not DATA.is_file():
        return ""
    data = load(DATA, drafts=False)
    o = Out(b, ctx, data, False)
    e = o.esc
    seen: dict[str, tuple[Owner, list[Series]]] = {}
    for s in data.series:
        for owner in s.owners:
            seen.setdefault(owner.name, (owner, []))[1].append(s)
    if not seen:
        return ""
    cards = []
    for name, (owner, mine) in seen.items():
        side = ""  # two who sign one series share its picture: each gets their half
        if len(mine[0].owners) == 2:
            side = " is-left" if mine[0].owners[0].name == name else " is-right"
        newest = max((i for s in mine for i in s.items), key=lambda i: (i.date, i.n))
        first = mine[0]
        line = ", ".join(signs.format(title=s.title) for s in mine[:1]) + ("" if len(mine) == 1 else f" +{len(mine) - 1}")
        href = f"/shorts/?series={first.slug}"
        page = f'<a class="team-shorts-page" href="{b.team_href(ctx, owner.team)}">{e(name)}</a>' if owner.team else e(name)
        author = b.AUTHORS.get(owner.team) if owner.team else None
        face = newest.slides[0] if newest.slides else newest.still  # a gallery's still is all its pages at once
        pic = b.portrait(author) if author and author.get("portrait") else img(o, face, "team-shorts-img")
        cards.append(f"""<li class="team-card team-shorts-card series-{first.slug}">
  <a class="team-shorts-pic{side}{" is-portrait" if author and author.get("portrait") else ""}" href="{href}" hreflang="en">{pic}</a>
  <span class="team-name">{page}</span>
  <p class="team-role"><a href="{href}" hreflang="en">{e(line)} →</a></p></li>""")
    copy_media(b, o)
    return f"""<section class="team-group team-shorts" aria-labelledby="team-shorts"><h2 id="team-shorts">{e(head)}</h2>
<p class="team-note">{e(note)}</p>
<ul class="team-cards">{"".join(cards)}</ul></section>"""


def teaser(b: ModuleType, ctx: object, title: str, more: str, count: int = 6) -> str:
    """The front page's Shorts: the newest few as 9:16 tiles, each opening the stream at that Short."""
    if not DATA.is_file():
        return ""
    data = load(DATA, drafts=False)
    o = Out(b, ctx, data, False)
    items = sorted((i for s in data.series for i in s.items), key=lambda i: (i.date, i.n), reverse=True)[:count]
    if not items:
        return ""
    e = o.esc
    tiles = "".join(
        f"""<li class="shorts-tile series-{i.series.slug}"><a href="{i.path}" hreflang="en"><span class="shorts-tile-frame">
      {img(o, i.still, "shorts-tile-card")}{'<span class="shorts-tile-play" aria-hidden="true"></span>' if i.film and i.film.playable else ""}</span>
      <span class="shorts-tile-label">{e(i.series.title)}</span><span class="shorts-tile-title">{e(i.title)}</span></a></li>"""
        for i in items
        if i.series
    )
    copy_media(b, o)
    return f"""<section class="shorts-teaser" aria-labelledby="shorts-head">
  <div class="head-row"><h2 class="frame-head" id="shorts-head">{e(title)}</h2>
    <span class="shorts-social">{b.social("social-icon")}</span><a class="shorts-all" href="/shorts/" hreflang="en">{e(more)} →</a></div>
  <ol class="shorts-row">{tiles}</ol>
</section>"""


def finish_page(o: Out, head: object, body: str, s: Series | None) -> str:
    """The build's shell, English only, with the series' feed in the head."""
    text = o.b.page(o.ctx, head, body)
    # English only: the language switch stays (every page has one) and sends the other languages to their front page
    text = re.sub(r'href="/(de|fr|zh)/shorts/[^"]*"', r'href="/\1/"', text)
    feeds = f'<link rel="stylesheet" href="/shorts/accents.css?v={o.accents_version}">\n'
    feeds += f'<script src="/shorts.js?v={o.b.file_version("shorts.js")}" defer></script>\n'
    feeds += '<link rel="alternate" type="application/atom+xml" title="Hard Felt: Shorts" href="/shorts/atom.xml">'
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
    b.write("/shorts/accents.css", accents)
    pages = ["/shorts/index.html"]
    b.write("/shorts/index.html", stream_page(o, None))
    everything: list[Item] = []
    for s in data.series:
        b.write(f"{s.path}index.html", series_page(o, s))
        pages.append(f"{s.path}index.html")
        for i in s.items:
            b.write(f"{i.path}index.html", stream_page(o, i))
            pages.append(f"{i.path}index.html")
        b.write(f"{s.path}atom.xml", feed(o, s.items, f"Hard Felt: {s.title}", s.path))
        everything += s.items
    b.write("/shorts/atom.xml", feed(o, everything, "Hard Felt: Shorts", "/shorts/"))
    for rel in ["/shorts/atom.xml", *(f"{s.path}atom.xml" for s in data.series)]:
        b.seo.check_feed(rel, (b.ROOT / rel.lstrip("/")).read_text(encoding="utf-8"), b.SITE, b.fail)
    keys = [f"{s.slug}/{i.n}" for s in data.series for i in s.items]
    b.write("/shorts/keys.json", json.dumps(keys) + "\n")
    # the old addresses (until 12 December 2026 the Shorts were "series"): a stub each, besides the Worker's 301
    b.redirect("/series/index.html", "/shorts/", o.ctx)
    for s in data.series:
        b.redirect(f"/series/{s.slug}/index.html", s.path, o.ctx)
        for i in s.items:
            b.redirect(f"/series/{s.slug}/{i.n}/index.html", i.path, o.ctx)
    copy_media(b, o)
    return pages


def copy_media(b: ModuleType, o: Out) -> None:
    """Copy every media file the pages named to its address."""
    for src, target in o.media.items():
        out = b.ROOT / target.lstrip("/")
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(o.data.base / src, out)


def build(b: ModuleType, ctx: object) -> list[str]:
    """Called by build.py: the series pages from data/series.json, approved items only; nothing without the file."""
    if not DATA.is_file():
        return []
    data = load(DATA, drafts=False)
    pages = write_all(b, ctx, data)
    # posters of films that are gone or changed
    films = [data.base / i.film.src for s in data.series for i in s.items if i.film and i.film.playable]
    kept = {f"{f.stem}-poster-{hashlib.sha256(f.read_bytes()).hexdigest()[:8]}.jpg" for f in films}
    for old in POSTERS.glob("*.jpg"):
        if old.name not in kept:
            old.unlink()
    return pages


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
