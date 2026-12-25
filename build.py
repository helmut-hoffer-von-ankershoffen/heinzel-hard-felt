"""Build Hard Felt: posts/*.md (English) and posts/<lang>/*.md into static pages in four languages.

Run: uv run --with markdown python build.py

English lives at the root, German at /de/, French at /fr/, Chinese at /zh/. Every post exists in all four languages,
carries one to three tags from tags.yaml, and the build fails with a clear message when it does not.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import quote
from typing import NoReturn

import axis
import checkpoint
import clip
import dated
import doom
import essay
import judges
import markdown
import meter
import scores
import seo
import series
import shop
import signs
import timeline
import translated
import updated
from axis import short_day
from tools import check_privacy

ROOT = Path(__file__).resolve().parent
POSTS = ROOT / "posts"
FRONT_CARDS = 6  # earlier articles with a picture on the front page; older ones are one line each
READ_NEXT = 3  # articles offered at the end of an article
SITE = "https://hard-felt.com"
TITLE = "Hard Felt"
BAND = "https://latent-heinzels.com"
SOFTWARE = "https://heinzel.team"
ETSY = "https://www.etsy.com/shop/HardFeltAI"
LANGS = ("en", "de", "fr", "zh")
HTML_LANG = {"en": "en", "de": "de", "fr": "fr", "zh": "zh-Hans"}
OG_LOCALE = {"en": "en_US", "de": "de_DE", "fr": "fr_FR", "zh": "zh_CN"}
SWITCH = {"en": "EN", "de": "DE", "fr": "FR", "zh": "中文"}
# The languages built and published now; the others are built once their texts are final.
LIVE = ("en", "de", "fr", "zh")
SWITCH_ORDER = ("en", "zh", "fr", "de")  # the switch's order, the owner's choice; every language in LIVE
assert sorted(SWITCH_ORDER) == sorted(LIVE)
REQUIRED = frozenset({"title", "description", "date", "author", "byline", "tags"})
RESERVED = frozenset(
    {*LANGS, "tags", "posts", "pages", "parts", "images", "about", "rubric", "scorecard", "feed.xml"}
    | {"letters", "corrections", "worry-or-sweep", "privacy", "imprint", "timeline", "data", "tools"}
    | {"the-box", "sources", "authors", "p-broom", "p-doom", "team", "precision-and-recall", "the-meter", "shop", "essays"}
)
MAX_TAGS = 3
# The threshold to print: each judge's total, "grounded" from both, and every criterion.
MIN_TOTAL = scores.MIN_TOTAL
SCALE_TOP = 5
MIN_CRITERION = 3
QUOTED_MIN = 2
SEP = "\N{MIDDLE DOT}"  # between a page's name and the site's in <title>
# The paper of style.css (--paper), light and dark: the browser bar and the installed site's colours.
PAPER = {"light": "#f6f2e8", "dark": "#1d1c1a"}
LICENCE = "https://creativecommons.org/licenses/by/4.0/"
# Hard Felt's own accounts, where the Shorts are posted (owner, 12 December 2026); the logos are the platforms' own marks
INSTAGRAM = "https://www.instagram.com/hard_felt_ai/"
YOUTUBE = "https://www.youtube.com/@hard_felt_ai"
X = "https://x.com/hard_felt_ai"
X_FOLLOW = "https://x.com/intent/follow?screen_name=hard_felt_ai"  # X itself asks there: the follow button in one tap
SOCIAL_HANDLE = "@hard_felt_ai"
LOGO_INSTAGRAM = (
    '<svg class="logo logo-ig" viewBox="0 0 24 24" aria-hidden="true"><defs><radialGradient id="ig-g" cx="30%" cy="107%" r="150%">'
    '<stop offset="0" stop-color="#fdf497"/><stop offset=".05" stop-color="#fdf497"/><stop offset=".45" stop-color="#fd5949"/>'
    '<stop offset=".6" stop-color="#d6249f"/><stop offset=".9" stop-color="#285AEB"/></radialGradient></defs>'
    '<rect width="24" height="24" rx="6" fill="url(#ig-g)"/><rect x="4.5" y="4.5" width="15" height="15" rx="4.4" fill="none" stroke="#fff" stroke-width="1.8"/>'
    '<circle cx="12" cy="12" r="3.6" fill="none" stroke="#fff" stroke-width="1.8"/><circle cx="16.4" cy="7.6" r="1.1" fill="#fff"/></svg>'
)
LOGO_YOUTUBE = (
    '<svg class="logo logo-yt" viewBox="0 0 28 20" aria-hidden="true"><path fill="#FF0000" d="M27.4 3.1A3.5 3.5 0 0 0 24.9.6C22.7 0 14 0 14 0S5.3 0 3.1.6A3.5 3.5 0 0 0 .6 3.1C0 5.3 0 10 0 10s0 4.7.6 6.9a3.5 3.5 0 0 0 2.5 2.5C5.3 20 14 20 14 20s8.7 0 10.9-.6a3.5 3.5 0 0 0 2.5-2.5c.6-2.2.6-6.9.6-6.9s0-4.7-.6-6.9z"/>'
    '<path fill="#fff" d="M11.2 14.3 18.5 10l-7.3-4.3z"/></svg>'
)
LOGO_X = (
    '<svg class="logo logo-x" viewBox="0 0 24 24" aria-hidden="true"><rect width="24" height="24" rx="6" fill="#000"/>'
    '<path fill="#fff" d="M15.9 5.400h2.200l-4.800 5.500 5.700 7.500h-4.400l-3.500-4.500-4 4.500H4.900l5.200-5.900-5.500-7.100h4.600l3.100 4.100zm-.8 11.700h1.200L8.400 6.600H7.100z"/></svg>'
)


# The newsletter and the RSS feed, drawn like the platforms' marks so the Follow column lines up
LOGO_NEWSLETTER = (
    '<svg class="logo logo-nl" viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="5" width="19" height="14" rx="2.5" '
    'fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M3.5 6.5 12 13l8.5-6.5" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linejoin="round"/></svg>'
)
LOGO_RSS = (
    '<svg class="logo logo-rss" viewBox="0 0 24 24" aria-hidden="true"><rect width="24" height="24" rx="5" fill="#ee802f"/>'
    '<circle cx="7" cy="17" r="2" fill="#fff"/><path d="M5 10.5a8.5 8.5 0 0 1 8.5 8.5M5 5.5A13.5 13.5 0 0 1 18.5 19" fill="none" '
    'stroke="#fff" stroke-width="2.4" stroke-linecap="round"/></svg>'
)
# Threads appears once its profile exists: data/social.json (owner, 12 December 2026)
SOCIAL_MORE = json.loads((ROOT / "data" / "social.json").read_text(encoding="utf-8"))
THREADS = SOCIAL_MORE.get("threads")
if THREADS:
    if not str(THREADS).startswith("https://www.threads.com/@") or not (ROOT / "images" / "logo-threads.svg").exists():
        raise SystemExit("data/social.json: threads must be https://www.threads.com/@... and images/logo-threads.svg exist")
    LOGO_THREADS = '<img class="logo logo-th" src="/images/logo-threads.svg" width="20" height="20" alt="">'


def social(css: str = "", *, handle: bool = False) -> str:
    """Instagram, YouTube, X and (once it exists) Threads, each with its own logo; `handle` adds @hard_felt_ai."""
    h = f' <span class="social-handle">{SOCIAL_HANDLE}</span>' if handle else ""
    threads = (
        f'<a class="social {css}" href="{THREADS}" rel="noopener me">{LOGO_THREADS}<span>Threads</span>{h}</a>'
        if THREADS
        else ""
    )
    return (
        f'<a class="social {css}" href="{INSTAGRAM}" rel="noopener me">{LOGO_INSTAGRAM}<span>Instagram</span>{h}</a>'
        f'<a class="social {css}" href="{YOUTUBE}" rel="noopener me">{LOGO_YOUTUBE}<span>YouTube</span>{h}</a>'
        f'<a class="social {css}" href="{X}" rel="noopener me">{LOGO_X}<span>X</span>{h}</a>'
        + threads
    )
# Every icon, made from favicon.svg by tools/make_icons.py, and its size (the .ico holds 16, 32 and 48).
ICONS = {  # file: its sizes and its master (the elegant H, or the sturdy H for small sizes)
    "favicon.ico": ((16, 32, 48), "favicon-small.svg"),
    "favicon-32.png": ((32,), "favicon-small.svg"),
    "favicon-48.png": ((48,), "favicon-small.svg"),
    "favicon-96.png": ((96,), "favicon.svg"),
    "favicon-192.png": ((192,), "favicon.svg"),
    "apple-touch-icon.png": ((180,), "favicon.svg"),
    "images/icon-180.png": ((180,), "favicon.svg"),
    "images/icon-192.png": ((192,), "favicon.svg"),
    "images/icon-512.png": ((512,), "favicon.svg"),
    "images/icon-512-maskable.png": ((512,), "favicon.svg"),
}
MARKER = ".built"
MONTHS = {
    "en": "January February March April May June July August September October November December",
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
}

# As on the band site: Google's hosts are allowed only for Analytics, which loads only after a reader accepts.
GOOGLE = "https://www.googletagmanager.com https://*.google-analytics.com https://*.analytics.google.com"
NEWSLETTER = "https://hardfelt.substack.com/subscribe"
NEWSLETTER_FORM = "https://hardfelt.substack.com/embed"  # Substack's form in a frame that friend.js makes at a press, never before
CSP = (
    "default-src 'none'; style-src 'self'; script-src 'self' https://www.googletagmanager.com; "
    f"img-src 'self' data: {GOOGLE}; connect-src 'self' {GOOGLE}{shop.connect_src()}; media-src 'self' {BAND}; base-uri 'none'; "
    "frame-src https://hardfelt.substack.com; form-action 'none'; manifest-src 'self'; upgrade-insecure-requests"
)
THEME_ICON = (
    '<svg class="theme-icon" viewBox="0 0 24 24" aria-hidden="true"><g filter="url(#felt-small)">'
    '<circle class="sun" cx="12" cy="12" r="5"/><path class="rays" d="M12 1v4M12 19v4M1 12h4M19 12h4M4.2 4.2l2.8 2.8'
    'M17 17l2.8 2.8M4.2 19.8 7 17M17 7l2.8-2.8"/>'
    '<path class="moon" d="M15.5 3.5a8.5 8.5 0 1 0 5 13.6 7 7 0 0 1-5-13.6z"/>'
    "</g></svg>"
)


class BuildError(SystemExit):
    """Something in the sources that the site cannot be built from."""


def fail(where: str, problem: str) -> NoReturn:
    """Stop the build, naming the file and what is wrong with it.

    Raises:
        BuildError: always.
    """
    msg = f"build failed: {where}: {problem}"
    raise BuildError(msg)


# --- Sources ---------------------------------------------------------------------------------------------------


@dataclass
class Tag:
    """One entry of the controlled vocabulary."""

    slug: str
    kind: str
    text: dict[str, dict[str, str]]  # lang -> {name, definition, is_not}

    def name(self, lang: str) -> str:
        """The tag's name in one language."""
        return self.text[lang]["name"]


def read_blocks(path: Path) -> list[dict[str, str]]:
    """The `- slug:` blocks of tags.yaml as dictionaries; anything outside the strict format fails the build."""
    blocks: list[dict[str, str]] = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if line.startswith("- "):
            blocks.append({})
            line = "  " + line[2:]
        if not blocks or not line.startswith("  ") or line.startswith("   ") or ": " not in line:
            fail(f"tags.yaml line {number}", f"expected '- slug: ...' or '  key: value', got {raw!r}")
        key, _, value = line.strip().partition(": ")
        if key in blocks[-1]:
            fail(f"tags.yaml line {number}", f"key {key!r} given twice")
        blocks[-1][key] = value.strip()
    return blocks


def make_tag(block: dict[str, str]) -> Tag:
    """One tag from its block, with its name, definition and note in every language."""
    slug = block.get("slug", "")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        fail("tags.yaml", f"bad or missing slug {slug!r}")
    if block.get("kind") not in {"world", "life"}:
        fail("tags.yaml", f"{slug}: kind must be world or life")
    text: dict[str, dict[str, str]] = {}
    for lang in LANGS:
        suffix = "" if lang == "en" else f"_{lang}"
        entry = {k: block.get(k + suffix, "") for k in ("name", "definition", "is_not")}
        missing = [k + suffix for k, v in entry.items() if not v]
        if missing:
            fail("tags.yaml", f"{slug}: missing {', '.join(missing)}")
        text[lang] = entry
    return Tag(slug=slug, kind=block["kind"], text=text)


def load_tags() -> dict[str, Tag]:
    """The controlled vocabulary from tags.yaml, in file order."""
    tags: dict[str, Tag] = {}
    for block in read_blocks(ROOT / "tags.yaml"):
        tag = make_tag(block)
        if tag.slug in tags:
            fail("tags.yaml", f"slug {tag.slug!r} listed twice")
        tags[tag.slug] = tag
    if not tags:
        fail("tags.yaml", "no tags")
    return tags


def load_chrome() -> dict[str, dict[str, str]]:
    """The interface strings per language from i18n.json; every language must have every English key.

    Raises:
        BuildError: a language or key is missing.
    """
    chrome = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))
    for lang in LIVE:
        if lang not in chrome:
            fail("i18n.json", f"no strings for {lang}")
        missing = set(chrome["en"]) - set(chrome[lang])
        if missing:
            fail("i18n.json", f"{lang} lacks {', '.join(sorted(missing))}")
    return chrome


@dataclass
class Version:
    """One post in one language."""

    lang: str
    title: str
    description: str
    author: str
    byline: str
    body: str
    frame: dict[str, str]
    notes: int
    hero_alt: str
    hero_caption: str
    hook: str = ""  # two short lines under the title: what happened and why it is odd (optional, in all four or in none)
    send: str = ""  # the sentence a reader sends to a friend with the page (optional; else the description's first)


@dataclass
class Post:
    """One post: shared facts and its four language versions."""

    slug: str
    date: date
    order: int
    tags: list[str]
    mark: str
    hero: str
    author_slug: str
    events: list[str] = field(default_factory=list)  # timeline event ids the post covers (frontmatter `events:`)
    versions: dict[str, Version] = field(default_factory=dict)
    words: int = 0  # of the English text, without its frame: the minutes are the same in every language
    sources: int = 0

    def path(self, lang: str) -> str:
        """The post's path on the site in one language."""
        return f"{prefix(lang)}/{self.slug}/"


def frontmatter(path: Path) -> tuple[dict[str, str], str]:
    """Split a post file into its `key: value` frontmatter and its Markdown body.

    Raises:
        BuildError: there is no frontmatter.
    """
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        fail(str(path.relative_to(ROOT)), "no frontmatter between two '---' lines")
    head, body = text[4:].split("\n---\n", 1)
    meta: dict[str, str] = {}
    for line in head.splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            fail(str(path.relative_to(ROOT)), f"the frontmatter line {line!r} is no `key: value`")
        key, _, value = line.partition(":")
        value = value.strip()
        if len(value) >= QUOTED_MIN and value[0] == value[-1] and value[0] in "\"'":
            quote, value = value[0], value[1:-1]
            # YAML escapes a double quote and a backslash inside double quotes, and doubles a single quote inside single ones.
            value = re.sub(r'\\(["\\])', r"\1", value) if quote == '"' else value.replace("''", "'")
        meta[key.strip()] = value
    return meta, body


def parse_tags(where: str, value: str, vocabulary: dict[str, Tag]) -> list[str]:
    """`[a, b]` to a list of known tag slugs.

    Raises:
        BuildError: no tag, too many, a duplicate, or a tag that tags.yaml does not list.
    """
    inner = value.strip()
    if not (inner.startswith("[") and inner.endswith("]")):
        fail(where, f"tags must be a list like [music, night-shift], got {value!r}")
    tags = [t.strip() for t in inner[1:-1].split(",") if t.strip()]
    if not tags:
        fail(where, f"no tag; give 1 to {MAX_TAGS} of: {', '.join(vocabulary)}")
    if len(tags) > MAX_TAGS:
        fail(where, f"{len(tags)} tags; at most {MAX_TAGS}")
    if len(set(tags)) != len(tags):
        fail(where, "a tag is listed twice")
    unknown = [t for t in tags if t not in vocabulary]
    if unknown:
        fail(where, f"unknown tag {', '.join(unknown)}; tags.yaml lists only: {', '.join(vocabulary)}")
    return tags


def translation(post: Post, path: Path, lang: str, vocabulary: dict[str, Tag]) -> tuple[dict[str, str], str]:
    """The frontmatter and body of one translation, checked against the English post."""
    where = f"posts/{lang}/{path.name}"
    if not (POSTS / lang / path.name).exists():
        fail(f"posts/{path.name}", f"no {lang} version; expected {where}")
    meta, body = frontmatter(POSTS / lang / path.name)
    missing = REQUIRED - meta.keys()
    if missing:
        fail(where, "missing " + ", ".join(sorted(missing)))
    if meta.get("lang") != lang:
        fail(where, f"needs 'lang: {lang}'")
    if date.fromisoformat(meta["date"]) != post.date or parse_tags(where, meta["tags"], vocabulary) != post.tags:
        fail(where, "date and tags must be the same as in the English post")
    return meta, body


def load_post(path: Path, vocabulary: dict[str, Tag], chrome: dict[str, dict[str, str]]) -> Post:
    """One English post and its three translations."""
    where = f"posts/{path.name}"
    meta, body = frontmatter(path)
    missing = REQUIRED - meta.keys()
    if missing:
        fail(where, "missing " + ", ".join(sorted(missing)))
    slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", path.stem)
    if slug in RESERVED or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        fail(where, f"slug {slug!r} is reserved or not lowercase-with-hyphens")
    post = Post(
        slug=slug,
        date=date.fromisoformat(meta["date"]),
        order=int(meta.get("order", "0")),
        tags=parse_tags(where, meta["tags"], vocabulary),
        mark=meta.get("mark", "hat"),
        hero=meta.get("hero", ""),
        events=[e.strip() for e in meta.get("events", "").strip("[]").split(",") if e.strip()],
        author_slug=meta.get("author_slug", ""),
    )
    if post.mark not in MARKS:
        fail(where, f"mark {post.mark!r}; known marks: {', '.join(MARKS)}")
    post.versions["en"] = version("en", meta, body, chrome)
    for lang in LIVE[1:]:
        post.versions[lang] = version(lang, *translation(post, path, lang, vocabulary), chrome)
    text, frame = split_frame(body, chrome["en"])
    post.words = len(re.sub(r"\[\[\d+\]\]|\]\([^)]*\)", " ", text).split())
    post.sources = len(source_titles(frame.get("sources", "")))
    for name in ("hook", "send"):  # a line in some languages only is shown in none, and the build says so
        said = [lang for lang in LIVE if getattr(post.versions[lang], name)]
        if said and len(said) < len(LIVE):
            print(f"note: {where}: `{name}` only in {', '.join(said)}; not shown until every language has it")
            for lang in said:
                setattr(post.versions[lang], name, "")
    return post


def load_posts(vocabulary: dict[str, Tag], chrome: dict[str, dict[str, str]]) -> list[Post]:
    """Every post in every language, newest first."""
    english = sorted(POSTS.glob("*.md"))
    stray = {p.name for lang in LIVE[1:] for p in (POSTS / lang).glob("*.md")} - {p.name for p in english}
    if stray:
        fail("posts/", f"translation without an English post: {', '.join(sorted(stray))}")
    posts = [load_post(path, vocabulary, chrome) for path in english]
    heroes: dict[str, str] = {}
    for post in posts:
        if post.hero and post.hero in heroes:  # the owner, 12 December 2026: the same picture twice is a no go
            fail("posts/", f"two articles share the picture {post.hero!r}: {heroes[post.hero]} and {post.slug}")
        heroes[post.hero] = post.slug
    return dated.newest_first(posts, key=lambda p: (p.date, p.order, p.slug))


FRAME = ("k_facts", "k_remember", "k_terms", "k_previously", "k_timeline", "sources", "how_made")


def split_frame(source: str, t: dict[str, str]) -> tuple[str, dict[str, str]]:
    """Take the framing sections (key facts, sources, how this was made, ...) out of a post's Markdown.

    A post has no standard headings of its own; its frame is recognised by the headings named in i18n.json.
    """
    names = {t[k]: k for k in FRAME}
    parts = re.split(r"^## (.+)$", source, flags=re.MULTILINE)
    body, frame = parts[0], {}
    for heading, text in zip(parts[1::2], parts[2::2], strict=True):
        key = names.get(heading.strip())
        if key:
            frame[key] = text.strip()
        else:
            body += f"## {heading}{text}"
    return body, frame


def version(lang: str, meta: dict[str, str], body: str, chrome: dict[str, dict[str, str]]) -> Version:
    """One language version of a post, rendered, its frame apart."""
    t = chrome[lang]
    text, frame = split_frame(body, t)
    sources = source_titles(frame.get("sources", ""))
    return Version(
        lang=lang,
        title=meta["title"],
        description=meta["description"],
        author=meta["author"],
        byline=meta["byline"],
        body=render(text, lang, sources),
        frame={k: render(v, lang, sources) for k, v in frame.items()},
        notes=len(re.findall(r"\[\[\d+\]\]", body)),
        hero_alt=meta.get("hero_alt", ""),
        hero_caption=meta.get("hero_caption", ""),
        hook=meta.get("hook", ""),
        send=meta.get("send", ""),
    )


def source_titles(markdown_list: str) -> list[str]:
    """The link text of each numbered source, for the notes in the margin; one line, also where the source wraps it."""
    return [" ".join(x.split()) for x in re.findall(r"^- \[([^\]]+)\]", markdown_list, flags=re.MULTILINE)]


def cite(match: re.Match[str], sources: list[str]) -> str:
    """A source number in the text: a small linked numeral, and on wide screens a note in the margin."""
    n = int(match.group(1))
    title = sources[n - 1] if 0 < n <= len(sources) else ""
    note = f'<span class="sidenote" aria-hidden="true"><b>{n}</b> {esc(title)}</span>' if title else ""
    return f'<sup class="cite"><a href="#source-{n}">{n}</a></sup>{note}'


GERMAN_MONTHS = "(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)"


def render(source: str, lang: str, sources: list[str]) -> str:
    """Markdown to HTML, with [[n]] turned into numbered source notes."""
    extensions = ["sane_lists"] if lang == "zh" else ["smarty", "sane_lists"]
    if lang == "zh":
        # A line break inside a Chinese paragraph must not become a space.
        source = re.sub(r"(?<=[^\x00-\x7f])\n(?=[^\x00-\x7f\n-])", "", source)
    # A German date at the start of a line ("5. Dezember 2026: ...") is not an ordered list.
    source = re.sub(rf"^(\s*(?:[-*+]\s+)?)(\d{{1,2}})\. (?={GERMAN_MONTHS})", r"\1\2\\. ", source, flags=re.MULTILINE)
    out = markdown.markdown(source, extensions=[*extensions, "tables"], output_format="html")
    out = re.sub(r'<a href="(https?://)', r'<a rel="noopener" href="\1', out)
    return re.sub(r"\[\[(\d+)\]\]", lambda m: cite(m, sources), out)


# --- Felt: the inline SVG that makes the wool visible --------------------------------------------------------

PARTS = ROOT / "parts"
FELT_DEFS = (PARTS / "felt-defs.svg").read_text(encoding="utf-8").strip()
WORDMARK = (PARTS / "wordmark.svg").read_text(encoding="utf-8").strip()


def part(name: str) -> str:
    """One mark's shapes from parts/marks/; the `tip` group is what tips on hover, like a hat raised."""
    return '<g class="tip">' + (PARTS / "marks" / f"{name}.svg").read_text(encoding="utf-8").strip() + "</g>"


def mark_svg(paths: str, label: str, width: int = 40) -> str:
    """One felt mark as inline SVG."""
    return (
        f'<svg class="mark" viewBox="0 0 {width} 60" width="{width * 0.6:.0f}" height="36" role="img" '
        f'aria-label="{esc(label)}"><g filter="url(#felt-small)">{paths}</g></svg>'
    )


MARKS = {
    "bottle": [("bottle", "a deposit bottle")],
    "band": [
        ("helmi", "Helmi's hat"),
        ("epoch", "Epoch's hat"),
        ("backprop", "Backprop's hat"),
        ("bit", "Bit's Schnuller"),
    ],
    "hat": [("backprop", "a Heinzel hat")],
    "crab": [("crab", "the crab")],
    "minimax": [("minimax", "a very small espresso")],
    "guardrail": [("guardrail", "a rope between two posts")],
    "context": [("context", "an open window")],
    "bayes": [("bayes", "a ball of wool and two needles")],
    "batch": [("batch", "a loaf of bread")],
    "adam": [("adam", "a pocket watch")],
    "gradient": [("gradient", "a paper fan")],
    "latency": [("latency", "a rider's helmet")],
    "vector": [("vector", "an arrow with a direction")],
}


def marks(post: Post) -> str:
    """The author's marks, side by side."""
    return '<span class="marks">' + "".join(mark_svg(part(name), label) for name, label in MARKS[post.mark]) + "</span>"


# --- Pages -------------------------------------------------------------------------------------------------------


def prefix(lang: str) -> str:
    """The path prefix of a language: nothing for English, /de for German."""
    return "" if lang == "en" else f"/{lang}"


def esc(value: str) -> str:
    """Escape text for HTML content and attributes."""
    return html.escape(value, quote=True)


def long_date(d: date, lang: str) -> str:
    """29 November 2026, 29. November 2026, 29 novembre 2026, 2026年11月29日."""
    if lang == "zh":
        return f"{d.year}年{d.month}月{d.day}日"
    dot = "." if lang == "de" else ""
    return f"{d.day}{dot} {MONTHS[lang].split()[d.month - 1]} {d.year}"


# Mixed into every ?v= address, so that changing it makes every browser fetch every versioned file again (a copy a
# browser kept from a bad response, for instance 14 December 2026, empty ones, is then never used again).
ASSET_EPOCH = "20261214a"


def file_version(name: str) -> str:
    """A short hash of a file (and the asset epoch), so a changed file is fetched again."""
    return hashlib.sha256(ASSET_EPOCH.encode() + (ROOT / name).read_bytes()).hexdigest()[:8]


def style_version() -> str:
    """A short hash of the stylesheet, so a changed style is fetched again."""
    return file_version("style.css")


@dataclass
class Ctx:
    """What every page needs: its language, its strings, the vocabulary."""

    lang: str
    t: dict[str, str]
    tags: dict[str, Tag]


def chips(ctx: Ctx, slugs: list[str]) -> str:
    """Tags as small sewn felt labels."""
    items = "".join(
        f'<li><a class="chip" href="{prefix(ctx.lang)}/tags/{s}/">{esc(ctx.tags[s].name(ctx.lang))}</a></li>'
        for s in slugs
    )
    return f'<ul class="chips" aria-label="{esc(ctx.t["filed_under"])}">{items}</ul>'


def switch(ctx: Ctx, rest: str) -> str:
    """The language switch: plain links to the same page in the other languages."""
    if len(LIVE) < 2:  # noqa: PLR2004
        return ""
    links = []
    for lang in SWITCH_ORDER:
        href = f"{prefix(lang)}{rest}" or "/"
        current = ' aria-current="page"' if lang == ctx.lang else ""
        links.append(
            f'<a href="{href}" hreflang="{HTML_LANG[lang]}" lang="{HTML_LANG[lang]}"{current}>{SWITCH[lang]}</a>'
        )
    return f'<nav class="langs" aria-label="{esc(ctx.t["language"])}">{"".join(links)}</nav>'


def header_photo(ctx: Ctx, *, shop_teaser: bool) -> str:
    """The masthead's photograph; on the front page, three things from the shop lie over its lower corner."""
    photo = f"""<a class="cover" href="{prefix(ctx.lang)}/" tabindex="-1" aria-hidden="true"><picture>
      <source type="image/webp" srcset="/images/cover-600.webp">
      <img src="/images/cover-600.jpg" width="600" height="600" alt=""></picture></a>"""
    if not shop_teaser:
        return photo
    return f"""<div class="cover-cell">{photo}
      <a class="shop-teaser" href="{prefix(ctx.lang)}/shop/" aria-label="{esc(ctx.t["shop_teaser"])}">
        <img src="/images/shop-teaser.webp?v={file_version("images/shop-teaser.webp")}" width="410" height="250" alt="">
        <span aria-hidden="true">{esc(ctx.t["shop_title"])} →</span></a></div>"""


def sections(t: dict) -> list[tuple[str, str]]:
    """The sections in their one order: the header nav lists them, and the footer's "Read" column follows it."""
    return [
        ("/", t["latest"]),
        ("/shorts/", t["series_link"]),
        ("/worry-or-sweep/", t["worry_title"]),
        ("/timeline/", t["timeline"]),
        ("/listen/", t["listen_title"]),
        ("/precision-and-recall/", t["pr_title"]),
        *([("/shop/", t["shop_title"])] if shop.is_open() else []),
        ("/about/", t["about"]),
    ]


def masthead(ctx: Ctx, rest: str, *, home: bool, compact: bool = False) -> str:
    """The top bar (greeting, languages, theme; fixed) and the masthead: the felt cover and wordmark, the purpose on the front page, the sections."""
    t, pre = ctx.t, prefix(ctx.lang)
    tag = "h1" if home else "p"
    purpose = f'<p class="purpose"><strong>{esc(t["purpose_1"])}</strong> {esc(t["purpose_2"])}</p>' if home else ""
    links = sections(t)
    current = ' aria-current="page"'
    short = {
        "/": t["nav_s_latest"],
        "/shorts/": t["series_link"],
        "/worry-or-sweep/": t["nav_s_worry"],
        "/timeline/": t["nav_s_timeline"],
        "/precision-and-recall/": t["nav_s_pr"],
        "/about/": t["nav_s_about"],
    }  # on a phone the labels are shorter and the sections take two rows
    mark = '<img class="nav-mark" src="/favicon-48.png" width="28" height="28" alt="" decoding="async">'

    def nav_link(href: str, label: str) -> str:
        home = href == "/"  # on a phone the front page's link is Hard Felt's mark (the name is its aria-label)
        on = href == rest or (href in ("/shorts/", "/shop/") and rest.startswith(href) and rest != "/shop/cart/")  # the basket marks itself
        target = f"{pre}{href}"
        head = f'<a href="{target}"{current if on else ""}' + (f' class="nav-home" aria-label="{esc(label)}"' if home else "")
        if href not in short:
            return f"{head}>{esc(label)}</a>"
        return f'{head} data-short="{esc(short[href])}">{mark if home else ""}<span>{esc(label)}</span></a>'

    nav = "".join(nav_link(href, label) for href, label in links)
    return f"""<div class="top">
<div class="topbar">
  <p class="greeting">{esc(t["signoff"])}</p>
  <div class="topbar-tools">
    {topbar_updated(ctx, home=home)}
    {switch(ctx, rest)}
    <button class="theme-switch" type="button" aria-label="{esc(t["theme_switch"])}">{THEME_ICON}</button>
  </div>
</div>
<header class="masthead {"masthead-home" if home else "masthead-inner"}{" masthead-compact" if compact else ""}{" masthead-shop" if rest.startswith("/shop/") else ""}">
  <div class="mast">
    {header_photo(ctx, shop_teaser=home and shop.is_open())}
    {"" if home else doom_teaser(ctx)}
    <div class="mast-text">
      <a class="experiment chip" href="{pre}/about/">{esc(t["experiment"])}</a>
      <{tag} class="masthead-title"><a href="{pre}/">{WORDMARK}</a></{tag}>
      {purpose}
      {f'<div class="hero-row">{hero_listen(ctx)}{doom_chip(ctx)}</div>' if home else ""}
    </div>
    {f'<div class="mast-side">{series.teaser(sys.modules[__name__], ctx, t["shorts_head"], t["shorts_all"], count=3)}{doom_teaser(ctx)}</div>' if home else ""}
  </div>
</header>
</div>
<div class="sitebar">
  <nav class="sitenav" aria-label="{esc(t["nav_label"])}">{nav}</nav>{shop.basket_nav(sys.modules[__name__], ctx, rest)}
</div>
<div class="stitch-row"><div class="stitch" aria-hidden="true"></div></div>"""


@dataclass
class Image:
    """A picture for link previews: its path on the site, its size and what it shows."""

    src: str
    width: int
    height: int
    alt: str


@dataclass
class Article:
    """What a post's page adds to its head: dates, author, tags."""

    published: str
    modified: str
    author_url: str
    tags: list[str]


@dataclass
class Head:
    """What a page says about itself. `rest` is its path without the language prefix, like / or /tags/music/.

    `title` is the page's name (also its visible heading on simple pages); `doc_title`, when given, replaces the
    "Title · Hard Felt" in <title>. `meta` replaces the description in the head only; the build clips either to 160.
    """

    title: str
    description: str
    rest: str
    kind: str = "website"
    doc_title: str = ""
    meta: str = ""
    image: Image | None = None
    article: Article | None = None
    jsonld: list[dict[str, object]] = field(default_factory=list)
    robots: str = ""
    localized: bool = True
    large: bool = False
    facts: list[tuple[str, str]] = field(default_factory=list)  # further preview properties, like a product's price


def cover(ctx: Ctx) -> Image:
    """The felt cover, the preview picture of every page without its own."""
    return Image("/images/cover-1200.jpg", 1200, 630, ctx.t["cover_alt"])


def head_tags(ctx: Ctx, head: Head) -> str:
    """The preview tags: Open Graph and Twitter, with the picture and, on a post, its dates, author and tags."""
    title = esc(head.title)
    description = esc(seo.clip(head.meta or head.description))
    image = head.image or cover(ctx)
    lines = [
        f'<meta property="og:type" content="{head.kind}">',
        f'<meta property="og:site_name" content="{TITLE}">',
        f'<meta property="og:url" content="{SITE}{prefix(ctx.lang)}{head.rest}">',
        f'<meta property="og:title" content="{title}">',
        f'<meta property="og:description" content="{description}">',
        f'<meta property="og:locale" content="{OG_LOCALE[ctx.lang]}">',
    ]
    if head.localized:
        lines += [f'<meta property="og:locale:alternate" content="{OG_LOCALE[x]}">' for x in LIVE if x != ctx.lang]
    lines += [
        f'<meta property="og:image" content="{SITE}{image.src}">',
        f'<meta property="og:image:width" content="{image.width}">',
        f'<meta property="og:image:height" content="{image.height}">',
        f'<meta property="og:image:alt" content="{esc(image.alt)}">',
    ]
    if head.article:
        a = head.article
        lines.append(f'<meta property="article:published_time" content="{a.published}">')
        if a.modified:
            lines.append(f'<meta property="article:modified_time" content="{a.modified}">')
        lines.append(f'<meta property="article:author" content="{a.author_url}">')
        lines += [f'<meta property="article:tag" content="{esc(tag)}">' for tag in a.tags]
    lines += [f'<meta property="{name}" content="{esc(value)}">' for name, value in head.facts]
    lines += [
        f'<meta name="twitter:card" content="{"summary_large_image" if head.large else "summary"}">',
        f'<meta name="twitter:title" content="{title}">',
        f'<meta name="twitter:description" content="{description}">',
        f'<meta name="twitter:image" content="{SITE}{image.src}">',
        f'<meta name="twitter:image:alt" content="{esc(image.alt)}">',
    ]
    return "\n".join(lines)


def page(ctx: Ctx, head: Head, body: str) -> str:
    """The shared page shell: head, the given body, the colophon."""
    title, rest = head.title, head.rest
    url = SITE + (prefix(ctx.lang) + rest)
    full_title = head.doc_title or f"{title} {SEP} {TITLE}"
    alternates = ""
    if head.localized:
        alternates = "\n".join(
            f'<link rel="alternate" hreflang="{HTML_LANG[lang]}" href="{SITE}{prefix(lang)}{rest}">' for lang in LIVE
        )
        alternates += f'\n<link rel="alternate" hreflang="x-default" href="{SITE}{rest}">'
    robots = f'<meta name="robots" content="{head.robots}">\n' if head.robots else ""
    jsonld = "".join(f"\n{seo.ld_script(block)}" for block in head.jsonld)
    t = ctx.t
    return f"""<!doctype html>
<html lang="{HTML_LANG[ctx.lang]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta name="color-scheme" content="light">
<meta name="theme-color" content="{PAPER["light"]}" data-light="{PAPER["light"]}" data-dark="{PAPER["dark"]}">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(seo.clip(head.meta or head.description))}">
{robots}{head_tags(ctx, head)}
<link rel="canonical" href="{url}">
{alternates}
<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48">
<link rel="icon" href="/favicon-48.png" type="image/png" sizes="48x48">
<link rel="icon" href="/favicon-96.png" type="image/png" sizes="96x96">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="icon" href="/favicon.svg?v={file_version("favicon.svg")}" type="image/svg+xml">
<link rel="manifest" href="/site.webmanifest?v={file_version("images/icon-512.png")}">
<link rel="alternate" type="application/atom+xml" title="{TITLE}" href="{prefix(ctx.lang)}/feed.xml">{jsonld}
<link rel="stylesheet" href="/style.css?v={style_version()}">
<script src="/theme.js?v={file_version("theme.js")}"></script>
<script src="/analytics.js?v={file_version("analytics.js")}" defer></script>
<script src="/listen.js?v={file_version("listen.js")}" defer></script>
<script src="/friend.js?v={file_version("friend.js")}" defer></script>
<script src="/promoters.js?v={file_version("promoters.js")}" defer></script>
<script src="/stats.js?v={file_version("stats.js")}" defer></script>
</head>
<body>
{FELT_DEFS}
{LISTEN_ICONS}
<a class="skip" href="#main">{esc(t["skip"])}</a>
<section class="consent" aria-label="{esc(t["consent_label"])}" hidden>
  <p>{esc(t["consent_short"])} <button class="consent-more" type="button" aria-expanded="false" aria-controls="consent-all">{esc(t["consent_more"])}</button></p>
  <p class="consent-all" id="consent-all" hidden>{esc(t["consent_text"])} <a href="{prefix(ctx.lang)}/privacy/">{esc(t["consent_link"])}</a></p>
  <div class="consent-choices"><button class="consent-decline" type="button">{esc(t["consent_decline"])}</button><button
    class="consent-allow" type="button">{esc(t["consent_accept"])}</button></div>
</section>
{body}
<footer class="colophon">
  <div class="colophon-inner">
    <p class="signoff">{esc(t["signoff"])}</p>
    <p>{TITLE}. {esc(t["tagline"])}</p>
    <div class="foot-cols">
      <nav class="foot-col" aria-label="{esc(t["footer_read"])}">
        <p class="foot-head">{esc(t["footer_read"])}</p>
        {read_links(ctx)}
        <a href="{prefix(ctx.lang)}/letters/">{esc(t["letters"])}</a>
        <a href="{prefix(ctx.lang)}/tags/">{esc(t["tags"])}</a>
      </nav>
      <nav class="foot-col" aria-label="{esc(t["footer_house"])}">
        <p class="foot-head">{esc(t["footer_house"])}</p>
        <a href="{prefix(ctx.lang)}/about/">{esc(t["about"])}</a>
        <a href="{prefix(ctx.lang)}/about/#team">{esc(t["team_title"])}</a>
        <a href="{prefix(ctx.lang)}/sources/">{esc(t["sources_title"])}</a>
        <a href="{prefix(ctx.lang)}/the-meter/">{esc(t["meter_title"])}</a>
        <a href="{prefix(ctx.lang)}/rubric/">{esc(t["rubric"])}</a>
        <a href="{prefix(ctx.lang)}/corrections/">{esc(t["corrections"])}</a>
      </nav>
      <nav class="foot-col foot-follow" aria-label="{esc(t["footer_follow"])}">
        <p class="foot-head">{esc(t["footer_follow"])}</p>
        {social("foot-social")}
        <a class="social foot-social foot-newsletter" href="{NEWSLETTER}" rel="noopener">{LOGO_NEWSLETTER}<span>{esc(t["newsletter_foot"])} ↗</span></a>
        <a class="social foot-social" href="{prefix(ctx.lang)}/feed.xml">{LOGO_RSS}<span>{esc(t["feed"])}</span></a>
      </nav>
    </div>
    <nav class="foot-group foot-small" aria-label="{esc(t["footer_small"])}">
      <a href="{prefix(ctx.lang)}/imprint/">{esc(t["imprint"])}</a>
      <a href="{prefix(ctx.lang)}/privacy/">{esc(t["privacy"])}</a>
    </nav>
    <p class="fine">{esc(t["made_with"])} {esc(t["fine"])}</p>
    <p class="fine"><a href="{t["licence_link"]}" rel="license noopener">{esc(t["licence"])}</a></p>
    <div class="elsewhere">
      <p class="elsewhere-head">{esc(t["footer_elsewhere"])}</p>
      <nav class="foot-group" aria-label="{esc(t["footer_elsewhere"])}">
        <a href="{BAND}/">Latent Heinzels <span>{esc(t["band_note"])}</span></a>
        <a href="{SOFTWARE}/">Heinzelmännchen <span>{esc(t["software_note"])}</span></a>
        <a href="{ETSY}" rel="noopener">{esc(t["etsy_link"])}</a>
      </nav>
    </div>
  </div>
</footer>
{friend_button(ctx, head.rest, article=head.article is not None)}
{listen_dock(ctx)}
</body>
</html>
"""


def read_links(ctx: Ctx) -> str:
    """The footer's "Read" links in the header nav's order; About heads the next column, Shorts need data/series.json."""
    skip = {"/about/"} | (set() if series.DATA.is_file() else {"/shorts/"})
    links = [(href, label) for href, label in sections(ctx.t) if href not in skip]
    return "\n        ".join(f'<a href="{prefix(ctx.lang)}{href}">{esc(label)}</a>' for href, label in links)


def newsletter_line(ctx: Ctx) -> str:
    """One quiet line that leaves the site for the newsletter's subscribe page at Substack (no form, see the CSP)."""
    t = ctx.t
    return (
        f'<p class="newsletter-line"><span>{esc(t["newsletter_intro"])}</span> '
        f'<a href="{NEWSLETTER}" rel="noopener">{esc(t["newsletter_link"])} ↗</a></p>'
    )


def judges_means(ctx: Ctx, slug: str, *, named: bool = False) -> str:
    """The two judges' means of a post, in small figures; the model in the label, and in words where there is room."""
    latest = CARD.latest(slug)
    words = ctx.t | {"lang": ctx.lang}
    parts = [
        judges.small(latest, role, scores.mark(role, 7, 7, 4.5), words, named=named) for role in scores.ROLES if role in latest
    ]
    return f'<span class="judges-means">{"".join(parts)}</span>' if parts else ""


def entry(ctx: Ctx, p: Post) -> str:
    """One earlier post in the list: date, tags and the judges' means, title, the author, the abstract."""
    v = p.versions[ctx.lang]
    return f"""  <li class="entry">
    <time class="entry-date meta" datetime="{p.date.isoformat()}">{long_date(p.date, ctx.lang)}</time>
    <div class="entry-text">
      <h3 class="entry-title"><a href="{p.path(ctx.lang)}">{esc(v.title)}</a></h3>
      <p class="entry-desc">{esc(v.description)}</p>
      <p class="entry-author">{author_link(ctx, p, v.author, marks(p))}</p>
      <div class="entry-meta">{chips(ctx, p.tags)}{judges_means(ctx, p.slug, named=True)}</div>
    </div>
    <a class="entry-picture" href="{p.path(ctx.lang)}" tabindex="-1" aria-hidden="true">{square(p, v.hero_alt)}</a>
  </li>"""


def lead(ctx: Ctx, p: Post) -> str:
    """The latest post as the lead: title, hero picture, abstract and the opening paragraph."""
    v = p.versions[ctx.lang]
    opening = re.search(r"<p>.*?</p>", v.body, flags=re.DOTALL)
    first = re.sub(r'<span class="sidenote".*?</span>', "", opening.group(0)) if opening else ""
    first = first.replace('href="#source-', f'href="{p.path(ctx.lang)}#source-')
    return f"""<article class="lead">
  <p class="kicker"><span class="meta">{esc(ctx.t["latest"])}</span>
    <time class="meta" datetime="{p.date.isoformat()}">{long_date(p.date, ctx.lang)}</time>{chips(ctx, p.tags)}
    {judges_means(ctx, p.slug, named=True)}</p>
  <h2 class="lead-title"><a href="{p.path(ctx.lang)}">{esc(v.title)}</a></h2>
  <div class="entry-by lead-by"><p class="byline">{author_link(ctx, p, v.author, marks(p), beside_otto=True)}</p>{otto_tag(ctx, p.slug)}</div>
  <a class="lead-picture" href="{p.path(ctx.lang)}" tabindex="-1" aria-hidden="true">
    {picture(p, v.hero_alt, "hero-picture", "(min-width: 1100px) 1040px, 100vw")}</a>
  <div class="lead-text">
    <p class="standfirst">{esc(v.description)}</p>
    <div class="lead-opening">{first}</div>
    <p class="read-on"><a href="{p.path(ctx.lang)}">{esc(ctx.t["read_on"])}</a></p>
  </div>
</article>"""


def rolling(ctx: Ctx, key: str, path: str, empty: str) -> str:
    """A rolling side section: its latest entries, or its empty state, and a link to its page."""
    return f"""<section class="rolling" aria-label="{esc(ctx.t[key])}">
  <h2 class="frame-head"><a href="{prefix(ctx.lang)}{path}">{esc(ctx.t[key])}</a></h2>
  <p>{linkify(ctx, ctx.t[empty])}</p>
</section>"""


def linkify(ctx: Ctx, text: str) -> str:
    """Escape a string and turn the letters address in it into a mail link."""
    address = ctx.t["letters_address"]
    return esc(text).replace(address, f'<a href="mailto:{address}">{address}</a>')


def card(ctx: Ctx, p: Post) -> str:
    """An earlier post as a picture card: the felt picture, date, title, the author. Its abstract opens the article."""
    v = p.versions[ctx.lang]
    return f"""  <li class="card">
    <a class="card-picture" href="{p.path(ctx.lang)}" tabindex="-1" aria-hidden="true">{square(p, v.hero_alt)}</a>
    <time class="meta" datetime="{p.date.isoformat()}">{long_date(p.date, ctx.lang)}</time>
    <h3 class="card-title"><a href="{p.path(ctx.lang)}">{esc(v.title)}</a></h3>
    <div class="entry-by"><p class="entry-author">{author_link(ctx, p, v.author, marks(p), beside_otto=True)}</p>{otto_tag(ctx, p.slug)}</div>
  </li>"""


def row(ctx: Ctx, p: Post) -> str:
    """An older post as one line: date, title and Otto's tag, so that every article can be heard from the front page."""
    v = p.versions[ctx.lang]
    return f"""  <li><time class="meta" datetime="{p.date.isoformat()}">{long_date(p.date, ctx.lang)}</time>
    <a href="{p.path(ctx.lang)}">{esc(v.title)}</a>{otto_tag(ctx, p.slug)}</li>"""


def read_next(ctx: Ctx, p: Post, posts: list[Post]) -> str:
    """What to read after this one: the article that came after it, then older ones, first those that share a tag.

    A new article changes this on one page only, the one before it, so a night's push stays small.
    """
    posts = dated.newest_first({q.slug: q for q in [*posts, p]}.values(), key=lambda q: (q.date, q.order, q.slug))
    at = next(i for i, q in enumerate(posts) if q.slug == p.slug)  # newest first
    older = sorted(posts[at + 1 :], key=lambda q: not set(q.tags) & set(p.tags))  # stable: newest first within each
    newer = posts[at - 1 : at] if at else posts[:0]
    chosen = [*newer, *older, *reversed(posts[: max(at - 1, 0)])][:READ_NEXT]
    chosen.sort(key=lambda q: q.date, reverse=True)
    if not chosen:
        return ""
    cards = "\n".join(
        f"""  <li class="card">
    <a class="card-picture" href="{q.path(ctx.lang)}" tabindex="-1" aria-hidden="true">{square(q, q.versions[ctx.lang].hero_alt)}</a>
    <time class="meta" datetime="{q.date.isoformat()}">{long_date(q.date, ctx.lang)}</time>
    <h3 class="card-title"><a href="{q.path(ctx.lang)}">{esc(q.versions[ctx.lang].title)}</a></h3>
  </li>"""
        for q in chosen
    )
    return f"""<nav class="read-next" aria-labelledby="read-next-head">
  <h2 class="contents-head" id="read-next-head">{esc(ctx.t["read_next"])}</h2>
  <ol class="cards">
{cards}
  </ol>
  <p class="back"><a href="{prefix(ctx.lang)}/">{esc(ctx.t["all_posts"])}</a></p>
</nav>"""


def wos_band(ctx: Ctx) -> str:
    """Worry or Sweep as a full-width band under the lead: the crab and the dial at the left, the verdicts beside."""
    if not WOS:
        return ""
    t, pre = ctx.t, prefix(ctx.lang)
    ed = max(WOS, key=lambda e: e["date"])
    return f"""<section class="wos-band" aria-labelledby="wos-band-head">
  <div class="wos-band-side">
    <a class="wos-band-crab" href="{team_href(ctx, "the-crab")}"><picture><source type="image/webp"
      srcset="/images/crab-at-work-800.webp"><img src="/images/crab-at-work-1360.jpg" width="1360" height="768"
      alt="{esc(t["crab_alt"])}" loading="lazy"></picture></a>
    {doom_block(ctx, large=False)}
  </div>
  <div class="wos-band-main">
    <div class="head-row"><h2 class="frame-head wos-head" id="wos-band-head">{crab_avatar(ctx, 30)}
      <a href="{pre}/worry-or-sweep/">{esc(t["worry_title"])}</a>
      <span class="meta">{long_date(date.fromisoformat(ed["date"]), ctx.lang)}</span></h2>
    {otto_tag(ctx, "worry-or-sweep")}</div>
    <p class="wos-intro">{esc(tr(ed["intro"], ctx.lang))}</p>
    {wos_rows(ctx, ed)}
    <p class="box-links"><a href="{team_href(ctx, "the-crab")}">{esc(t["wos_by"])}</a>
      <a href="{pre}/worry-or-sweep/">{esc(t["worry_title"])} →</a>
      <a href="{pre}/p-doom/">{esc(t["doom_more"])} →</a></p>
  </div>
</section>"""


def revision_rounds(posts: list[Post]) -> dict[str, int]:
    """How many judged rounds each published post went through, from scorecard-history.yaml."""
    raw = json.loads((ROOT / "scorecard-history.yaml").read_text(encoding="utf-8"))
    history = {h["post"]: len(h["rounds"]) for h in raw["posts"]}
    missing = [p.slug for p in posts if p.slug not in history]
    if missing:
        fail("scorecard-history.yaml", f"no rounds recorded for {', '.join(missing)}")
    return {p.slug: history[p.slug] for p in posts}


def decimal(value: float, lang: str) -> str:
    """One decimal, with a comma in German and French."""
    text = f"{value:.1f}"
    return text.replace(".", ",") if lang in {"de", "fr"} else text


def judged_articles(ctx: Ctx, posts: list[Post]) -> list[judges.Article]:
    """The articles that are out, as the judges' figures name them."""
    return [judges.Article(p.slug, p.date.isoformat(), p.versions[ctx.lang].title, p.path(ctx.lang)) for p in posts]


def judges_script() -> str:
    """What says an article's scores when somebody points at it; the figures stand without it."""
    return f'\n<script src="/judges.js?v={file_version("judges.js")}" defer></script>'


def index_page(ctx: Ctx, posts: list[Post]) -> str:
    """The rolling front page: the lead, Worry or Sweep, a few earlier posts as cards and the rest as lines, the timeline, three panels."""
    published = judged_articles(ctx, posts)
    rounds = revision_rounds(posts)
    counts = {
        ctx.t["q_posts"]: str(len(posts)),
        ctx.t["q_drafts"]: str(len(list((ROOT / "drafts").glob("*.md")))),
        ctx.t["q_corrections"]: str(len(CORRECTIONS)),
        ctx.t["q_rounds"]: decimal(sum(rounds.values()) / max(len(posts), 1), ctx.lang),
    }
    take = TAKES[-1]
    take_lines = said_in(take["lines"], ctx.lang, "box.yaml")
    extras = {
        "counts": counts,
        "script": judges_script(),
        "take": {
            "date": take["date"],
            "articles": take["articles"],
            "lines": take_lines,
            "english": take["lines"]["en"],
        },
    }
    posts = [p for p in essay.first(posts) if p not in essay.teased(EVERY)]  # no picture twice on the front page
    earlier = ""
    if len(posts) > 1:
        shown, rest = posts[1 : 1 + FRONT_CARDS], posts[1 + FRONT_CARDS :]
        cards = "\n".join(card(ctx, p) for p in shown)
        rows = "\n".join(row(ctx, p) for p in rest)
        if rest:  # the lines go on where the cards end, and say so; essay-due.js only adds cards on top, so this stays true
            until = ctx.t["earlier_before"].format(date=long_date(dated.before((p.date for p in shown), (p.date for p in rest)), ctx.lang))
            rows = f'''<h3 class="contents-head older-head" id="older-head">{esc(until)}</h3>
  <ol class="older" aria-labelledby="older-head">\n{rows}\n  </ol>'''
        earlier = f"""<section class="earlier" aria-labelledby="earlier-head">
  <h2 class="contents-head" id="earlier-head">{esc(ctx.t["earlier"])}</h2>
  <ol class="cards">
{cards}
  </ol>
  {rows}
</section>"""
    teaser = timeline.teaser(TIMELINE, tl_labels_for(ctx, 42), prefix(ctx.lang), otto_tag(ctx, "timeline")) if TIMELINE.events else ""
    body = f"""{masthead(ctx, "/", home=True)}
<main id="main" class="front">
{lead(ctx, posts[0]) if posts else ""}
{newsletter_line(ctx)}
{wos_band(ctx)}
{essay.band(EVERY, ctx.t, ctx.lang, long_date, square)}
{earlier}
{essay.due(EVERY, file_version, lambda p: card(ctx, p))}
{teaser}
<div class="panels">
  {scores.quality_panel(CARD, published, labels(ctx), extras)}
  {rolling(ctx, "letters", "/letters/", "letters_empty")}
  {rolling_corrections(ctx)}
</div>
{updated_more(ctx)}
</main>"""
    head = Head(
        TITLE,
        ctx.t["description"],
        "/",
        doc_title=f"{TITLE} {SEP} {ctx.t['purpose_1']}",
        meta=ctx.t["meta_home"],
        jsonld=[home_ld(ctx)],
        large=True,
    )
    return page(ctx, head, body)


def publisher() -> dict[str, object]:
    """Hard Felt as the publisher, with its logo."""
    return {
        "@type": "Organization",
        "@id": f"{SITE}/#publisher",
        "name": TITLE,
        "url": f"{SITE}/",
        "logo": {"@type": "ImageObject", "url": f"{SITE}/images/icon-512.png", "width": 512, "height": 512},
        "sameAs": [INSTAGRAM, YOUTUBE, X],
    }


def home_ld(ctx: Ctx) -> dict[str, object]:
    """The front page's structured data: the website and its publisher."""
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": f"{SITE}{prefix(ctx.lang)}/#website",
                "url": f"{SITE}{prefix(ctx.lang)}/",
                "name": TITLE,
                "description": ctx.t["meta_home"],
                "inLanguage": HTML_LANG[ctx.lang],
                "publisher": {"@id": f"{SITE}/#publisher"},
                "license": LICENCE,
                **({"dateModified": last_change()[1].iso()} if last_change() else {}),
            },
            publisher(),
        ],
    }


def breadcrumbs(ctx: Ctx, *steps: tuple[str, str]) -> dict[str, object]:
    """A breadcrumb trail from the front page: each step is (name, path without the language prefix)."""
    trail = [(TITLE, "/"), *steps]
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": f"{SITE}{prefix(ctx.lang)}{path}"}
            for i, (name, path) in enumerate(trail, 1)
        ],
    }


def corrected(ctx: Ctx, slug: str) -> str:
    """What was corrected, by name: the article's title in the page's language, or the section's."""
    parts = {"timeline": "timeline", "worry-or-sweep": "worry_title", "about": "about"}
    if slug in parts:
        return ctx.t[parts[slug]]
    files = sorted((ROOT / "posts" / ("" if ctx.lang == "en" else ctx.lang)).glob(f"????-??-??-{slug}.md"))
    if not files:
        fail("corrections.yaml", f"no article or section {slug!r}")
    return frontmatter(files[0])[0]["title"]


def correction_items(ctx: Ctx, limit: int = 0) -> str:
    """The corrections, newest first, each dated, with the name of what was corrected, linked to it."""
    items = dated.newest_first(CORRECTIONS, key=lambda c: c["date"])
    if limit:
        items = items[:limit]
    rows = "".join(
        f'<li><p class="meta"><time datetime="{c["date"]}">{long_date(date.fromisoformat(c["date"]), ctx.lang)}</time> · '
        f'<a href="{prefix(ctx.lang)}/{c["post"]}/">{esc(corrected(ctx, c["post"]))}</a></p>'
        f'<p>{esc(said_in(c["text"], ctx.lang, "corrections.yaml"))}</p></li>'
        for c in items
    )
    return f'<ol class="corrections">{rows}</ol>' if rows else f"<p>{esc(ctx.t['corrections_empty'])}</p>"


def rolling_corrections(ctx: Ctx) -> str:
    """The rolling Corrections section on the front page."""
    return f"""<section class="rolling" aria-label="{esc(ctx.t["corrections"])}">
  <h2 class="frame-head"><a href="{prefix(ctx.lang)}/corrections/">{esc(ctx.t["corrections"])}</a></h2>
  {correction_items(ctx, 3)}
</section>"""


_RAW = json.loads((ROOT / "scorecard.yaml").read_text(encoding="utf-8"))
for _why in judges.problems(_RAW["records"]):  # no score without its model and its day (ruling 330)
    fail("scorecard.yaml", _why)
CARD = scores.load(ROOT / "scorecard.yaml")
CONCEPT = _RAW.get("concept", [])
CONCEPT_LINES = _RAW.get("concept_box", {})


def concept(ctx: Ctx) -> str:
    """The concept of the blog, as the two critics judged it."""
    lines = said_in(CONCEPT_LINES, ctx.lang, "scorecard.yaml concept_box")
    return scores.concept_section(CONCEPT, lines, labels(ctx), CONCEPT_LINES["en"])


AUTHORS = {a["slug"]: a for a in json.loads((ROOT / "authors.yaml").read_text(encoding="utf-8"))}
WOS = json.loads((ROOT / "worry-or-sweep.yaml").read_text(encoding="utf-8"))
SOURCES = json.loads((ROOT / "sources.yaml").read_text(encoding="utf-8"))


def check_headline_tags(editions: list[dict[str, object]]) -> None:
    """Every p(doom) headline carries one to three tags of tags.yaml; editions up to 13 December 2026 may lack them."""
    vocabulary = {b["slug"] for b in read_blocks(ROOT / "tags.yaml")}
    for ed in editions:
        for e in ed["entries"]:
            tags = e.get("tags", [])
            if not tags and ed["date"] <= "2026-12-13":
                continue
            if not 1 <= len(tags) <= MAX_TAGS or len(set(tags)) != len(tags) or set(tags) - vocabulary:
                fail("worry-or-sweep.yaml", f"{ed['date']} {e['headline'][:50]!r}: give 1 to {MAX_TAGS} tags of tags.yaml")


def check_headline_repeats(editions: list[dict[str, object]]) -> None:
    """A page the crab has sorted once is not sorted again: it would count twice in p(doom).

    Two stand in the record from before the rule (editions of 14 and 19 December 2026).
    """
    seen: dict[str, str] = {}
    for ed in sorted(editions, key=lambda x: str(x["date"])):
        for e in ed["entries"]:
            url = str(e["url"]).split("#")[0].rstrip("/")
            if url in seen and str(ed["date"]) > "2026-12-22":
                fail("worry-or-sweep.yaml", f"{ed['date']} {e['headline'][:50]!r} was sorted already on {seen[url]}")
            seen.setdefault(url, str(ed["date"]))


check_headline_tags(WOS)
check_headline_repeats(WOS)


def said_in[T](field: dict[str, T], lang: str, where: str) -> T:
    """A text the team wrote in every language; the build fails when the page's language is missing."""
    if lang not in field or not field[lang]:
        fail(where, f"no {lang} version of {str(field.get('en', ''))[:60]!r}")
    return field[lang]


def tr(field: dict[str, str], lang: str) -> str:
    """A translated field, falling back to English."""
    return said_in(field, lang, "a translated field")


def team_href(ctx: Ctx, slug: str) -> str:
    """The address of a member's page on the editorial team."""
    return f"{prefix(ctx.lang)}/team/{slug}/"


def author_link(ctx: Ctx, p: Post, text: str, mark: str = "", *, beside_otto: bool = False) -> str:
    """The byline: the author's felt mark and name, linked to the author's page when there is one. Where Otto's tag
    shares the row (`beside_otto`) the mark is the felt portrait, 40 px against his 36."""
    a = AUTHORS.get(p.author_slug)
    face = f'<span class="by-face">{portrait(a, 40)}</span>' if a and beside_otto else mark
    inner = f'{face}<span class="author">{esc(text)}</span>'
    if a:
        return f'<a class="byline-link" href="{team_href(ctx, p.author_slug)}">{inner}</a>'
    return inner


def portrait(a: dict[str, object], size: int = 120) -> str:
    """An author's felt portrait, or the felt mark when there is none."""
    name = str(a["portrait"])
    if not name:
        return f'<span class="portrait-mark">{mark_svg(part(MARKS[str(a["mark"])][0][0]), str(a["name"]))}</span>'
    return (
        f'<picture class="portrait"><source type="image/webp" srcset="/images/authors/{name}.webp">'
        f'<img src="/images/authors/{name}.jpg" width="{size}" height="{size}" alt="{esc(str(a["name"]))}" '
        f'loading="lazy"></picture>'
    )


def author_card(ctx: Ctx, p: Post) -> str:
    """The small card at the end of an article: portrait, two lines of bio, more by the author, the team."""
    a = AUTHORS.get(p.author_slug)
    if not a:
        return ""
    bio = tr(a["bio"], ctx.lang)
    short = " ".join(re.split(r"(?<=[.!?。])\s*", bio)[:2])
    more = ctx.t["more_by"].replace("{name}", str(a["name"]))
    href = team_href(ctx, str(a["slug"]))
    return f"""<aside class="author-card">
  <a class="portrait-link" href="{href}">{portrait(a)}</a>
  <div><p class="author-card-name"><a href="{href}">{esc(str(a["name"]))}</a></p><p>{esc(short)}</p>
  <p class="read-on"><a href="{href}">{esc(more)}</a> ·
  <a href="{prefix(ctx.lang)}/about/#team">{esc(ctx.t["team_link"])}</a></p></div>
</aside>"""


def member_card(ctx: Ctx, a: dict[str, object]) -> str:
    """One member of the editorial team as a card: portrait, name, role in one line; all of it links to the bio."""
    return (
        f'<li class="team-card" id="{esc(str(a["slug"]))}"><a href="{team_href(ctx, str(a["slug"]))}">{portrait(a)}'
        f'<span class="team-name">{esc(str(a["name"]))}</span></a>'
        f'<p class="team-role">{esc(tr(a["role"], ctx.lang))}</p></li>'
    )


def team_page(ctx: Ctx) -> str:
    """The editorial team now lives on the About page (owner, 12 December 2026): /team/ sends the reader there."""
    return ""


OWNER = json.loads((ROOT / "owner.json").read_text(encoding="utf-8"))


def owner_page(ctx: Ctx) -> str:
    """His own page on the team: the human behind the blog, his photo, a few facts, and the way to his homepage (ruling 306)."""
    t, slug, home = ctx.t, str(OWNER["slug"]), owner_home(ctx.lang)
    name, bio = str(OWNER["name"]), tr(OWNER["bio"], ctx.lang)
    inner = f"""<div class="author-head"><picture class="portrait"><source type="image/webp" srcset="/images/helmut.webp">
<img src="/images/helmut.jpg" width="200" height="200" alt="{esc(t["about_human"])}" loading="lazy"></picture>
<div><p class="frame-head">{esc(tr(OWNER["role"], ctx.lang))}</p>
<p>{esc(bio)}</p>
<p><a rel="me author noopener" href="{home}">{esc(tr(OWNER["link"], ctx.lang))} →</a></p></div></div>
<p class="read-on"><a href="{prefix(ctx.lang)}/about/#team">{esc(t["team_link"])}</a></p>"""
    head = Head(name, bio, f"/team/{slug}/")
    person = {
        "@context": "https://schema.org",
        "@type": "Person",
        "@id": OWNER_ID,
        "name": name,
        "url": "https://helmut.hoffer-von-ankershoffen.me/",
        "image": f"{SITE}/images/helmut.jpg",
    }
    head.jsonld = [breadcrumbs(ctx, (t["about"], "/about/"), (name, head.rest)), person]
    return simple_page(ctx, head, "", inner)


OWNER_ID = "https://helmut.hoffer-von-ankershoffen.me/#person"


def owner_home(lang: str) -> str:
    """His own homepage in the page's language (ruling 306); the English one has no prefix."""
    return "https://helmut.hoffer-von-ankershoffen.me/" + ("" if lang == "en" else f"{lang}/")


def team_faces(ctx: Ctx) -> str:
    """The About page's row of faces after the lede: every member, each a link to their card further down."""
    human = esc(ctx.t["about_human"])
    first = (
        f'<li><a href="{team_href(ctx, str(OWNER["slug"]))}" title="{human}"><picture class="portrait">'
        f'<source type="image/webp" srcset="/images/helmut.webp"><img src="/images/helmut.jpg" width="64" '
        f'height="64" alt="{human}" loading="lazy"></picture></a></li>'
    )
    faces = first + "".join(
        f'<li><a href="#{esc(str(a["slug"]))}" title="{esc(str(a["name"]))}">{portrait(a, 64)}</a></li>'
        for a in AUTHORS.values()
    )
    return f'<ul class="face-row" aria-label="{esc(ctx.t["about_team"])}">{faces}</ul>'


def shorts_about(ctx: Ctx) -> str:
    """The About page's Shorts: what they are, each published series with its start and a line, who signs them."""
    if not series.DATA.is_file():
        return ""
    data = series.localize(series.load(series.DATA, drafts=False), ctx.lang)
    words = json.loads((ROOT / "data" / "shorts-about.json").read_text(encoding="utf-8"))
    t = ctx.t
    rows, signers = [], {}
    for s in data.series:
        first = min(i.date for i in s.items)
        line = tr(words["series"][s.slug], ctx.lang) if s.slug in words["series"] else ""
        since = t["about_shorts_since"].replace("{date}", long_date(first, ctx.lang))
        rows.append(
            f'<li class="about-series series-{s.slug}"><a href="{prefix(ctx.lang)}/shorts/?series={s.slug}">'
            f'<strong>{esc(s.title)}</strong></a> <span class="meta">{esc(s.signed)} · {esc(since)}</span>'
            f"<br>{esc(line)}</li>"
        )
        for o in s.owners:
            signers.setdefault(o.name, (o, []))[1].append(s)
    cards = []
    for name, (o, mine) in signers.items():
        author = AUTHORS.get(o.team) if o.team else None
        if author and author.get("portrait"):
            face = f'<a href="{team_href(ctx, str(author["slug"]))}">{portrait(author)}</a>'
        elif name in words["faces"]:
            face = (f'<img class="portrait-img" src="/images/shorts-faces/{words["faces"][name]}.jpg" width="120" '
                    f'height="120" alt="{esc(name)}" loading="lazy">')
        else:
            face = ""
        who = tr(words["signers"][name], ctx.lang) if name in words["signers"] else ""
        what = " ".join(tr(words["series"][x.slug], ctx.lang) for x in mine if x.slug in words["series"])
        titles = ", ".join(f'<a href="{prefix(ctx.lang)}/shorts/?series={x.slug}">{esc(x.title)}</a>' for x in mine)
        cards.append(
            f'<li class="team-card signer-card"><span class="portrait-wrap">{face}</span>'
            f'<span class="team-name">{esc(name)}</span><p class="team-role">{titles}</p>'
            f'<p class="signer-who">{esc(who)}</p><p class="signer-what">{esc(what)}</p></li>'
        )
    return f"""<section class="about-shorts" id="shorts" aria-labelledby="about-shorts-head">
<h2 id="about-shorts-head">{esc(t["about_shorts"])}</h2>
<p>{esc(t["about_shorts_intro"])}</p>
<ul class="about-series-list">{"".join(rows)}</ul>
<p class="about-social"><span class="meta">{esc(t["about_follow"])}:</span> {social(handle=True)}</p>
<h3 id="signers">{esc(t["about_signers"])}</h3>
<ul class="team-cards signer-cards">{"".join(cards)}</ul>
</section>"""


def team_inner(ctx: Ctx) -> str:
    """The editorial team: the writers, the referees in their box, the crab at the desk, and who is not on it."""
    t = ctx.t

    def group(name: str) -> str:
        return "".join(member_card(ctx, a) for a in AUTHORS.values() if a["group"] == name)

    inner = f"""<p class="team-opening">{esc(t["team_opening"])}</p>
<section class="team-group" aria-labelledby="team-writers"><h2 id="team-writers">{esc(t["team_writers"])}</h2>
<ul class="team-cards">{group("writer")}</ul></section>
<section class="team-group team-referees" aria-labelledby="team-referees">
<h2 id="team-referees">{esc(t["team_referees"])}</h2>
<a class="team-box" href="{prefix(ctx.lang)}/precision-and-recall/">{scores.picture_of_the_box("box-photo")}</a>
<p class="team-note">{esc(t["team_referees_note"])}</p>
<ul class="team-cards">{group("referee")}</ul></section>
<section class="team-group team-desk" aria-labelledby="team-desk"><h2 id="team-desk">{esc(t["team_desk"])}</h2>
<p class="team-note">{esc(t["team_desk_note"])}</p>
<ul class="team-cards">{group("desk")}</ul></section>
<p class="team-not">{esc(t["team_not"])} <a href="#human">{esc(t["team_see"])}</a></p>"""
    return f"""<section class="about-team" id="team" aria-labelledby="team-head">
<h2 id="team-head">{esc(t["about_team"])}</h2>
<p class="team-intro">{esc(t["team_intro"])}</p>
{inner}
</section>"""


def voices(role: str) -> tuple[str, str, list[tuple[str, bool]]]:
    """The model in a referee's seat, since when, and the earlier ones with whether each only stood in: from the scorecard data."""
    firsts: dict[str, str] = {}
    for j in sorted((j for j in CARD.judgings if j.role == role), key=lambda j: (j.date, j.seq, j.at)):
        firsts.setdefault(j.model, j.date)
    seats = CARD.judge(role, []).seats
    if not seats:
        return "", "", []
    seated = {s.model for s in seats}
    now = seats[-1].model
    since = min([firsts[now], *(c["date"] for c in CONCEPT if c["role"] == role and c["model"] == now)])
    return now, since, [(m, m not in seated) for m in firsts if m != now]


def judged_list(ctx: Ctx, role: str, posts: list[Post]) -> str:
    """Every judging a referee has made, articles and the concept together, newest first, with the total."""
    t = ctx.t
    titles = {p.slug: (p.versions[ctx.lang].title, p.path(ctx.lang)) for p in posts}
    concept_link = f'<a href="{prefix(ctx.lang)}/precision-and-recall/#concept">{esc(t["concept_title"])}</a>'
    rows: list[tuple[str, int, str]] = []
    for j in CARD.judgings:
        if j.role != role:
            continue
        title, href = titles.get(j.post, (j.post, f"{prefix(ctx.lang)}/precision-and-recall/"))
        rows.append(
            (
                j.date,
                j.seq,
                judged_row(
                    ctx,
                    f"{t['pr_kind_article']} · {j.model}",
                    j.date,
                    str(j.rubric),
                    (f'<a href="{href}">{esc(title)}</a>', f"{j.total}/35"),
                ),
            )
        )
    rows.extend(
        (
            c["date"],
            0,
            judged_row(ctx, f"{t['pr_kind_concept']} · {c['model']}", c["date"], str(c["rubric"]), (concept_link, f"{c['total']}/30")),
        )
        for c in CONCEPT
        if c["role"] == role
    )
    items = "".join(row for _, _, row in dated.newest_first(rows, key=lambda r: (r[0], r[1])))
    return f'<ul class="judged">{items}</ul>'


def judged_row(ctx: Ctx, kind: str, when: str, rubric: str, link_total: tuple[str, str]) -> str:
    """One judging in a referee's list: kind, date, rubric version, the linked title, the total."""
    link, total = link_total
    day = long_date(date.fromisoformat(when), ctx.lang)
    version = ctx.t["rubric_version"].format(v=rubric.removeprefix("concept ").strip())
    return (
        f'<li><span class="meta">{esc(kind)} · <time datetime="{when}">{esc(day)}</time> · '
        f'{esc(version)}</span> {link} <span class="num">{total}</span></li>'
    )


def voice_line(ctx: Ctx, role: str) -> str:
    """'Voiced by … since …. Earlier voices: …' in small print."""
    model, since, earlier = voices(role)
    if not model:
        return ""
    when = long_date(date.fromisoformat(since), ctx.lang)
    names = [ctx.t["jd_voice_stood"].format(model=m) if stood else m for m, stood in earlier]
    rest = ctx.t["pr_earlier"].format(list=", ".join(names)) if names else ctx.t["pr_earlier_none"]
    return f"{esc(ctx.t['pr_voiced'].format(model=model, date=when))} {esc(rest)}"


def author_page(ctx: Ctx, a: dict[str, object], posts: list[Post]) -> str:
    """One member of the team: portrait, what the name means, the bio, and the work: articles, judgings or editions."""
    t = ctx.t
    slug = str(a["slug"])
    slugs = {slug, *a.get("members", [])}
    mine = [
        p
        for p in posts
        if p.author_slug in slugs
        or (p.author_slug == "latent-heinzels" and slug in AUTHORS["latent-heinzels"].get("members", []))
    ]
    members = ""
    if a.get("members"):
        links = ", ".join(f'<a href="{team_href(ctx, m)}">{esc(str(AUTHORS[m]["name"]))}</a>' for m in a["members"])
        members = f'<p><b>{esc(t["members"])}:</b> {links}. <a href="{BAND}/">latent-heinzels.com</a></p>'
    small = ""
    if slug == "checkpoint":
        heading, title = t["cp_lately"], t["cp_title"]
        lab = tl_labels_for(ctx)
        lab.keeper = ""
        latest = dated.newest_first(TIMELINE.events, key=lambda e: (e.date, e.id))[:10]
        listing = timeline.tag_listing(timeline.Timeline(latest, "", ""), lab, "", prefix(ctx.lang), every=True)
        listing += (
            f'<p class="read-on"><a href="{prefix(ctx.lang)}/timeline/">{esc(t["tl_title"])} →</a> · '
            f'<a href="{prefix(ctx.lang)}/timeline/#method">{esc(t["cp_how"])} →</a></p>'
        )
    elif a["group"] == "desk":
        heading = t["crab_editions"]
        eds = "".join(
            f'<li><a href="{prefix(ctx.lang)}/worry-or-sweep/"><time datetime="{ed["date"]}">'
            f"{long_date(date.fromisoformat(ed['date']), ctx.lang)}</time></a> · "
            f"{round(doom.value(ed) * 100)}%</li>"
            for ed in dated.newest_first(WOS, key=lambda e: e["date"])
        )
        listing = f'<ul class="corrections">{eds}</ul>'
        title = t["crab_title"]
    elif a["group"] == "referee":
        heading = t["pr_judged_head"]
        listing = judged_list(ctx, slug, posts)
        small = f'<p class="smallprint">{voice_line(ctx, slug)} {esc(t["pr_fictional"])}</p>'
        title = str(a["name"])
    else:
        if slug == READER:
            small = (
                f'<p class="smallprint">{listen_credit(ctx, model=True)} '
                f'<a href="{prefix(ctx.lang)}/listen/">{esc(t["listen_all"])} →</a></p>'
            )
        heading = t["articles_by"]
        items = "\n".join(entry(ctx, p) for p in mine)
        listing = f'<ol class="entries">{items}</ol>' if mine else f'<p class="empty">{esc(t["no_posts"])}</p>'
        title = str(a["name"])
    inner = f"""<div class="author-head">{portrait(a, 200)}
<div><p class="frame-head">{esc(t["name_means"])}</p><p class="name-meaning">{esc(tr(a["name_meaning"], ctx.lang))}</p>
<p>{esc(tr(a["bio"], ctx.lang))}</p>{members}{small}</div></div>
<h2 class="contents-head">{esc(heading)}</h2>
{listing}
<p class="read-on"><a href="{prefix(ctx.lang)}/about/#team">{esc(t["team_link"])}</a></p>"""
    head = Head(title, tr(a["bio"], ctx.lang), f"/team/{slug}/")
    head.jsonld = [breadcrumbs(ctx, (t["about"], "/about/"), (title, head.rest))]
    return simple_page(ctx, head, "", inner)


def wos_rows(ctx: Ctx, edition: dict[str, object], limit: int = 0) -> str:
    """One edition of Worry or Sweep as a small scoreboard."""
    rows = []
    for e in edition["entries"][: limit or None]:
        verdict = ctx.t[e["verdict"]]
        rows.append(
            f'<li class="wos-row wos-{e["verdict"]}"><span class="wos-source">{esc(e["source"])} · '
            f"{long_date(date.fromisoformat(e['date']), ctx.lang)}</span>"
            f'<a class="wos-headline" href="{esc(e["url"])}" rel="noopener"'
            f"{' lang="en"' if ctx.lang == 'en' else ''}>{said(e['headline'], ctx)}</a>"
            f'<span class="wos-verdict">{crab_avatar(ctx, 26)}<span class="stamp">{esc(verdict)}</span></span>'
            f'<span class="wos-line">{esc(tr(e["line"], ctx.lang))}</span></li>'
        )
    return f'<ol class="wos">{"".join(rows)}</ol>'


def wos_page(ctx: Ctx) -> str:
    """Every edition of Worry or Sweep, newest first."""
    t = ctx.t
    editions = "".join(
        f'<section class="wos-edition"><div class="head-row"><h2>{long_date(date.fromisoformat(ed["date"]), ctx.lang)}</h2>'
        f'{otto_tag(ctx, "worry-or-sweep", date=ed["date"])}</div>'
        f'<p class="wos-intro">{esc(tr(ed["intro"], ctx.lang))}</p>{wos_rows(ctx, ed)}'
        f'<p class="meta"><a href="{team_href(ctx, "the-crab")}">{esc(t["wos_by"])}</a> · '
        f'<a href="{prefix(ctx.lang)}/sources/">{esc(t["sources_title"])}</a></p></section>'
        for ed in dated.newest_first(WOS, key=lambda e: e["date"])
    )
    header = f"""<figure class="hero crab-hero"><picture><source type="image/webp"
  srcset="/images/crab-at-work-800.webp 800w, /images/crab-at-work-1360.webp 1360w"
  sizes="(min-width: 1100px) 1040px, 100vw">
  <img src="/images/crab-at-work-1360.jpg" width="1360" height="768" alt="{esc(t["crab_alt"])}"></picture>
  <figcaption>{esc(t["crab_caption"])}</figcaption></figure>
{doom_block(ctx, large=True)}
{doom_grounding(ctx)}
<p class="wos-rule">{crab_avatar(ctx, 48)} {esc(t["wos_rule"])}</p>"""
    head = Head(t["worry_title"], t["worry_intro"], "/worry-or-sweep/")
    return simple_page(ctx, head, t["worry_intro"], header + editions, sub=t["worry_sub"])


DOOM_SOURCE = (
    "https://www.abc.net.au/news/2023-07-15/whats-your-pdoom-ai-researchers-worry-catastrophe/102591340",
    (
        "Ange Lavoipierre, \u201c\u2018What\u2019s your p(doom)?\u2019 How AI could be learning a deceptive trick "
        "with apocalyptic potential\u201d, ABC News (Australia), 15 July 2023"
    ),
)


def doom_reading(ctx: Ctx, edition: dict[str, object], *, today: bool = True) -> str:
    """'2 of today's 5 headlines worried the crab', or with the edition's date."""
    worried, total = doom.ratio(edition)
    when = long_date(date.fromisoformat(edition["date"]), ctx.lang)
    key = "doom_today" if today else "doom_line"
    return ctx.t[key].replace("{n}", str(worried)).replace("{total}", str(total)).replace("{date}", when)


def doom_grounding(ctx: Ctx) -> str:
    """Two plain sentences on where the name comes from, with a numbered note."""
    url, title = DOOM_SOURCE
    return f"""<div class="doom-ground"><p>{esc(ctx.t["doom_ground_1"])}<sup class="cite"><a href="#doom-note-1"
  id="doom-ref-1">1</a></sup> {esc(ctx.t["doom_ground_2"])}</p>
<ol class="references doom-notes" aria-label="{esc(ctx.t["doom_notes"])}"><li id="doom-note-1"><a href="{url}"
  rel="noopener" lang="en">{esc(title)}</a></li></ol></div>"""


def doom_block(ctx: Ctx, *, large: bool) -> str:
    """The p(doom) dial with its reading and caption; on the large version also the trend."""
    if not WOS:
        return ""
    ed = max(WOS, key=lambda e: e["date"])
    v = doom.value(ed)
    t = ctx.t
    trend = ""
    if large:
        trend = f"""<figure class="figure doom-trend">{doom.trend(WOS, t | {"lang": ctx.lang})}</figure>
<p class="box-links"><a href="{prefix(ctx.lang)}/p-doom/">{esc(t["doom_more"])} →</a></p>"""
    return f"""<div class="doom doom-{doom.band(v)}{" doom-large" if large else ""}">
  {doom.dial(ed, t["doom_dial_alt"], mini=not large)}
  <p class="doom-read">{crab_avatar(ctx, 56 if large else 44)}<span class="doom-name">p(doom)</span>
  <span class="doom-num">{round(v * 100)}%</span>
  <span class="doom-count">{esc(doom_reading(ctx, ed, today=False))}</span></p>
  <p class="doom-caption"><a href="{prefix(ctx.lang)}/p-doom/">{esc(t["doom_caption"])}</a></p>
  {trend}
</div>"""


def doom_teaser(ctx: Ctx) -> str:
    """The small p(doom) label in the masthead: the dial, the number, what it is, and a link to the explanation."""
    if not WOS:
        return ""
    ed = max(WOS, key=lambda e: e["date"])
    v = doom.value(ed)
    pre = prefix(ctx.lang)
    return f"""<div class="doom-teaser doom-{doom.band(v)}">
  {crab_avatar(ctx, 44)}
  <a class="teaser-dial" href="{pre}/worry-or-sweep/" tabindex="-1" aria-hidden="true">
    {doom.dial(ed, ctx.t["doom_dial_alt"], mini=True)}</a>
  <p class="teaser-text"><a href="{pre}/worry-or-sweep/"><span class="doom-name">p(doom)</span>
  <span class="doom-num">{round(v * 100)}%</span></a>
  <span class="teaser-line">{esc(doom_reading(ctx, ed))}</span>
  <a class="teaser-what" href="{pre}/p-doom/">{esc(ctx.t["doom_what"])}</a></p>
</div>"""


def doom_chip(ctx: Ctx) -> str:
    """The p(doom) label for a phone, slim: the crab, the number and a tiny dial on one line; the whole chip links to
    the explanation, and the sentence under the big label is its title. Hidden above 600 px."""
    if not WOS:
        return ""
    ed = max(WOS, key=lambda e: e["date"])
    v = doom.value(ed)
    reading = doom_reading(ctx, ed)
    label = f"p(doom) {round(v * 100)}%: {reading}"
    return (
        f'<a class="doom-chip doom-{doom.band(v)}" href="{prefix(ctx.lang)}/p-doom/" title="{esc(reading)}" '
        f'aria-label="{esc(label)}"><picture class="avatar crab-avatar"><source type="image/webp" '
        f'srcset="/images/crab-240.webp"><img src="/images/crab-240.jpg" width="24" height="24" alt="" '
        f'loading="lazy"></picture><span class="doom-name">p(doom)</span> <span class="doom-num">{round(v * 100)}%</span>'
        f'{doom.dial(ed, "", mini=True, gid="doom-arc-chip")}</a>'
    )


def doom_page(ctx: Ctx) -> str:
    """p(doom) over time: the grounding, the trend, the pile, every edition, the method and the data."""
    t = ctx.t
    rows = "".join(
        f"<tr><td>{long_date(date.fromisoformat(e['date']), ctx.lang)}</td>"
        f'<td class="num doom-{doom.band(doom.value(e))}">{round(doom.value(e) * 100)}%</td>'
        f'<td class="num">{doom.ratio(e)[0]}</td><td class="num">{doom.ratio(e)[1] - doom.ratio(e)[0]}</td>'
        f"<td>{esc(', '.join(x['source'] for x in e['entries']))}</td></tr>"
        for e in dated.newest_first(WOS, key=lambda e: e["date"])
    )
    method = "".join(f"<p>{esc(t[k])}</p>" for k in ("doom_method_1", "doom_method_2", "doom_method_3", "doom_bands"))
    inner = f"""{doom_block(ctx, large=False)}
{doom_grounding(ctx)}
<figure class="figure">{doom.trend(WOS, t | {"lang": ctx.lang}, large=True)}</figure>
<h2>{esc(t["pile_title"])}</h2>
<figure class="figure">{doom.pile(WOS, t | {"lang": ctx.lang})}<figcaption>{esc(t["pile_caption"])}</figcaption></figure>
<div class="table-wrap"><table class="scores-table"><thead><tr><th>{esc(t["col_date"])}</th>
<th class="num">p(doom)</th><th class="num">{esc(t["col_worried"])}</th>
<th class="num">{esc(t["col_swept"])}</th><th>{esc(t["col_sources"])}</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p class="empty">{esc(t["too_few"])}</p>
<h2>{esc(t["doom_method"])}</h2>
{method}
<p>{esc(t["doom_data"])} <a href="/p-doom.json">p-doom.json</a></p>
<p class="wos-rule">{crab_avatar(ctx, 48)}
<a href="{prefix(ctx.lang)}/worry-or-sweep/">{esc(t["worry_title"])} →</a></p>"""
    head = Head(t["doom_page_title"], t["doom_page_intro"], "/p-doom/")
    return simple_page(ctx, head, t["doom_page_intro"], inner)


def crab_avatar(ctx: Ctx, size: int = 32) -> str:
    """The crab's small felt portrait, linked to her page on the team."""
    return (
        f'<a class="avatar-link" href="{team_href(ctx, "the-crab")}"><picture class="avatar crab-avatar">'
        f'<source type="image/webp" srcset="/images/crab-240.webp"><img src="/images/crab-240.jpg" width="{size}" '
        f'height="{size}" alt="{esc(ctx.t["crab_name"])}" loading="lazy"></picture></a>'
    )


def sources_page(ctx: Ctx) -> str:
    """What we read: the verified sources, grouped by kind."""
    t = ctx.t
    groups = []
    for kind in ("lab", "research", "preprints", "newsletter", "blog", "podcast", "press", "aggregator"):
        items = [s for s in SOURCES if s["kind"] == kind]
        if not items:
            continue
        rows = "".join(
            f'<li><a href="{esc(s["url"])}" rel="noopener">{esc(s["name"])}</a> '
            f'<span class="src-note">{said(s["note"], ctx)}</span> '
            f'<span class="meta">{esc(t["verified_on"].replace("{date}", s["verified"]))}</span></li>'
            for s in items
        )
        groups.append(f'<h2>{esc(t["kind_" + kind])}</h2><ul class="sources-list">{rows}</ul>')
    head = Head(t["sources_title"], t["sources_intro"], "/sources/")
    return simple_page(ctx, head, t["sources_intro"], "".join(groups) + newsletters(ctx))


STANCES = ("worry-leaning", "sceptic", "data-neutral", "society-business")


def load_newsletters() -> list[dict[str, str]]:
    """data/newsletters.yaml: the newsletters the editor subscribes to, with name, site and stance only."""
    where = "data/newsletters.yaml"
    items = json.loads((ROOT / where).read_text(encoding="utf-8"))["newsletters"]
    for n in items:
        if set(n) != {"id", "name", "stance", "site"}:
            fail(where, f"{n.get('id')}: needs exactly id, name, stance, site (nothing about the mailbox)")
        if n["stance"] not in STANCES:
            fail(where, f"{n['id']}: stance must be one of {', '.join(STANCES)}")
        if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", n["site"]):
            fail(where, f"{n['id']}: site must be a bare domain, got {n['site']!r}")
    return items


NEWSLETTERS = load_newsletters()


def newsletters(ctx: Ctx) -> str:
    """The newsletters the editor subscribes to, each with its stance."""
    t = ctx.t
    rows = "".join(
        f'<li><a href="https://{esc(n["site"])}/" rel="noopener">{esc(n["name"])}</a> '
        f'<span class="meta">{esc(t["stance_" + n["stance"]])}</span></li>'
        for n in sorted(NEWSLETTERS, key=lambda n: (STANCES.index(n["stance"]), n["name"].lower()))
    )
    return f'<h2>{esc(t["nl_title"])}</h2><p>{esc(t["nl_intro"])}</p><ul class="sources-list">{rows}</ul>'


TAKES = json.loads((ROOT / "box.yaml").read_text(encoding="utf-8"))
USAGE = meter.load(ROOT / "data" / "usage.yaml", fail)


def phase_table(ctx: Ctx, entries: list[meter.Entry]) -> str:
    """A small table of one article's or one day's phases, with the total (meter.py makes it)."""
    return meter.phase_table(entries, ctx.t, ctx.lang)


def meter_box(ctx: Ctx, p: Post) -> str:
    """Under the referees' box: which models made the article and with how many tokens, or why there are no numbers."""
    t = ctx.t
    mine = [e for e in USAGE if e.article == p.slug]
    measured = [e for e in mine if e.recorded]
    if measured:
        inner = phase_table(ctx, measured) + f'<p class="smallprint">{esc(t["meter_tokens_note"])}</p>'
    elif mine:
        inner = f'<p class="meter-none">{esc(t["meter_before"])}</p>'
    else:
        inner = f'<p class="meter-none">{esc(t["meter_pending"])}</p>'
    return f"""<section class="meter-box" aria-labelledby="meter-{p.slug}">
  <h2 class="frame-head" id="meter-{p.slug}">{esc(t["meter_box_head"])}</h2>
  {inner}
  <p class="read-on"><a href="{prefix(ctx.lang)}/the-meter/">{esc(t["meter_title"])}</a></p>
</section>"""


def meter_charts(ctx: Ctx) -> str:
    """The chart of tokens per day, once for all models and once per model, with a toggle that needs no script."""
    t = ctx.t
    day = lambda d: short_day(d, ctx.lang)  # noqa: E731
    models = list(dict.fromkeys(p.model for e in USAGE for p in e.phases))
    if not models:
        return f'<p class="empty">{esc(t["meter_empty"])}</p>'
    choices = ["", *models] if len(models) > 1 else [""]
    radios = "".join(
        f'<input type="radio" name="meter-model" id="meter-m{i}"{" checked" if i == 0 else ""}>'
        f'<label for="meter-m{i}">{esc(m or t["meter_all_models"])}</label>'
        for i, m in enumerate(choices)
    )
    figures = "".join(
        f'<figure class="figure meter-fig">{meter.chart(USAGE, m, t, ctx.lang, day)}'
        f"<figcaption>{esc(t['meter_chart_alt'].format(model=m or t['meter_all_models']))}</figcaption></figure>"
        for m in choices
    )
    toggle = (
        f'<div class="meter-toggle" role="radiogroup" aria-label="{esc(t["meter_toggle"])}">{radios}'
        if len(choices) > 1
        else '<div class="meter-toggle">'
    )
    return f'{toggle}{meter.legend(USAGE, t)}<div class="meter-figs">{figures}</div></div>'


def meter_page(ctx: Ctx, posts: list[Post]) -> str:
    """The meter: what is measured and how, tokens per day by phase, per article, the daily upkeep, the data."""
    t = ctx.t
    titles = {p.slug: (p.versions[ctx.lang].title, p.path(ctx.lang)) for p in posts}
    articles = []
    for slug in dict.fromkeys(e.article for e in reversed(USAGE) if e.article):
        entries = [e for e in USAGE if e.article == slug]
        title, href = titles.get(slug, (slug, ""))
        name = f'<a href="{href}">{esc(title)}</a>' if href else esc(title)
        measured = [e for e in entries if e.recorded]
        body = (
            phase_table(ctx, measured)
            if measured
            else f'<p class="meter-none">{esc(t["meter_not_recorded"])}: {esc(t["meter_before"])}</p>'
        )
        first = min(e.date for e in entries)
        articles.append(
            f'<section class="meter-article"><h3>{name} <time class="meta" datetime="{first.isoformat()}">'
            f"{long_date(first, ctx.lang)}</time></h3>{body}</section>"
        )
    upkeep = []
    for d in dated.newest_first({e.date for e in USAGE if not e.article}, key=lambda d: d):
        entries = [e for e in USAGE if not e.article and e.date == d]
        runs = ", ".join(dict.fromkeys(t["run_" + e.run] for e in entries if e.run))
        measured = [e for e in entries if e.recorded]
        body = phase_table(ctx, measured) if measured else f'<p class="meter-none">{esc(t["meter_not_recorded"])}</p>'
        upkeep.append(
            f'<section class="meter-day"><h3><time datetime="{d.isoformat()}">{long_date(d, ctx.lang)}</time> '
            f'<span class="meta">{esc(runs)}</span></h3>{body}</section>'
        )
    how = "".join(f"<p>{esc(t[k])}</p>" for k in ("meter_how_1", "meter_how_2", "meter_how_3"))
    inner = f"""{how}
<h2>{esc(t["meter_chart_head"])}</h2>
{meter_charts(ctx)}
<h2>{esc(t["meter_articles_head"])}</h2>
{"".join(articles) or f'<p class="empty">{esc(t["meter_empty"])}</p>'}
<h2>{esc(t["meter_upkeep_head"])}</h2>
<p>{esc(t["meter_upkeep_note"])}</p>
{"".join(upkeep) or f'<p class="empty">{esc(t["meter_empty"])}</p>'}
<p>{esc(t["meter_data"])} <a href="/usage.json">usage.json</a></p>"""
    return simple_page(ctx, Head(t["meter_title"], t["meter_intro"], "/the-meter/"), t["meter_intro"], inner)


CORRECTIONS = json.loads((ROOT / "corrections.yaml").read_text(encoding="utf-8"))


def labels(ctx: Ctx) -> dict[str, str]:
    """The interface strings plus the links the score figures need, in the page's language."""
    pre = prefix(ctx.lang)
    return ctx.t | {
        "scorecard_href": f"{pre}/precision-and-recall/",
        "rubric_href": f"{pre}/rubric/",
        "the_box_href": f"{pre}/precision-and-recall/",
        "team_href": f"{pre}/team/",
        "lang": ctx.lang,
    }


translated.STORE = translated.Store(ROOT / "data" / "translations.yaml", fail)


def english_only() -> set[str]:
    """Every text the data holds only in English: the judges' reasons and changes, outside headlines, source notes."""
    raw = json.loads((ROOT / "scorecard.yaml").read_text(encoding="utf-8"))
    texts = {
        str(x)
        for r in [*raw["records"], *raw.get("concept", [])]
        for x in [r["one_change"], *(v["reason"] for v in r["scores"].values())]
    }
    texts |= {x["headline"] for e in WOS for x in e["entries"]}
    return texts | {s["note"] for s in SOURCES}


def said(english: str, ctx: Ctx) -> str:
    """English-only content on a page: our translation and the marked original, or the English on English pages."""
    return translated.STORE.both(english, ctx.lang, ctx.t["tr_original"], esc)


TIMELINE = timeline.load(ROOT / "data" / "timeline.yaml", {b["slug"] for b in read_blocks(ROOT / "tags.yaml")}, fail)
timeline.translations(TIMELINE, ROOT / "data" / "timeline-i18n.yaml", fail)


def link_timeline(posts: list[Post], lang: str = "en") -> None:
    """Mark each timeline event with the posts that cover it, in one language; an unknown event fails the build."""
    known = TIMELINE.ids()
    for p in posts:
        unknown = [e for e in p.events if e not in known]
        if unknown:
            fail(f"posts/{p.date.isoformat()}-{p.slug}.md", f"events: no timeline event {', '.join(unknown)}")
    for event in TIMELINE.events:
        event.posts = [
            (p.path(lang), p.versions[lang if lang in p.versions else "en"].title)
            for p in posts
            if event.id in p.events
        ]


TIMELINE_META = json.loads((ROOT / "data" / "timeline-meta.yaml").read_text(encoding="utf-8"))
STAMPS: dict[str, updated.Stamp] = {}
EVERY: list[Post] = []  # with the essays whose day has not come: public, on no list yet (essay.py)
PUBLISHED: list[Post] = []  # every post, newest first, once main() has read them


def stamps() -> dict[str, updated.Stamp]:
    """When each part of the blog last changed: data/updated.yaml, never earlier than the part's own data."""
    if not STAMPS:
        days = lambda xs: max((x for x in xs if x), default="")  # noqa: E731
        scanned = TIMELINE_META.get("last_scanned", "")
        derived = {
            "articles": days(
                [*(p.date.isoformat() for p in PUBLISHED), *(c["date"] for c in CORRECTIONS if c["post"] != "timeline")]
            ),
            "timeline_scanned": scanned,
            "timeline_changed": scanned if TIMELINE_META.get("added") else "",
            "worry_or_sweep": days(e["date"] for e in WOS),
            "corrections": days(c["date"] for c in CORRECTIONS),
            "judging": days(
                [*(j.date for j in CARD.judgings), *(c["date"] for c in CONCEPT), *(x["date"] for x in TAKES)]
            ),
        }
        STAMPS.update(updated.load(ROOT / "data" / "updated.yaml", derived, fail))
    return STAMPS


def last_change() -> tuple[str, updated.Stamp] | None:
    """The part of the blog that changed last, and when."""
    return updated.latest(stamps())


def when(ctx: Ctx, stamp: updated.Stamp) -> str:
    """29 November 2026, 20:33 (Berlin time), or just the day when only the day is known, in a <time> element."""
    text = long_date(stamp.day, ctx.lang)
    if stamp.at:
        text += f"{'' if ctx.lang == 'zh' else ','} {stamp.at:%H:%M} ({ctx.t['upd_tz']})"
    return f'<time datetime="{stamp.iso()}">{esc(text)}</time>'


def topbar_updated(ctx: Ctx, *, home: bool) -> str:
    """The top bar's short 'Updated 6 Dec 2026, 11:38' (the front page's value; on a phone without the label and year),
    a link to the change list at the foot of the front page."""
    last = last_change()
    if not last:
        return ""
    stamp = last[1]
    at = f" {stamp.at:%H:%M}" if stamp.at else ""
    comma = "" if ctx.lang == "zh" or not at else ","
    day = short_day(stamp.day, ctx.lang, year=True)
    yy, year = f"{stamp.day:%y}", stamp.day.year  # two digits: the bar is one line
    day = day.replace(f"{year}年", f"{yy}年") if ctx.lang == "zh" else day.replace(f" {year}", f" ’{yy}")
    full = ctx.t["upd_short"].replace("{when}", f"{day}{comma}{at}")
    short = f"{short_day(stamp.day, ctx.lang, year=False)}{comma}{at}"
    href = "" if home else prefix(ctx.lang) + "/"
    return (
        f'<a class="topbar-upd" href="{href}#changed-when"><time datetime="{stamp.iso()}"><span class="u-long">{esc(full)}'
        f'</span><span class="u-short">{esc(short)}</span></time></a>'
    )


def site_part(ctx: Ctx, key: str) -> tuple[str, str]:
    """A part of the blog: its name in the page's language and its page."""
    t, pre = ctx.t, prefix(ctx.lang)
    newest = essay.first(PUBLISHED)[0].path(ctx.lang) if PUBLISHED else f"{pre}/"
    return {
        "articles": (t["upd_articles"], newest),
        "timeline_scanned": (t["upd_scanned"], f"{pre}/timeline/"),
        "timeline_changed": (t["timeline"], f"{pre}/timeline/"),
        "worry_or_sweep": (t["worry_title"], f"{pre}/worry-or-sweep/"),
        "letters": (t["letters"], f"{pre}/letters/"),
        "corrections": (t["corrections"], f"{pre}/corrections/"),
        "judging": (t["pr_title"], f"{pre}/precision-and-recall/"),
    }[key]


def updated_more(ctx: Ctx) -> str:
    """The front page's 'What changed when' disclosure, closed, at the foot of the page."""
    order = dated.newest_first(stamps(), key=lambda k: (stamps()[k].key, -updated.KEYS.index(k)))
    items = "".join(
        f'<li><a href="{site_part(ctx, k)[1]}">{esc(site_part(ctx, k)[0])}</a> {when(ctx, stamps()[k])}</li>'
        for k in order
        if k in stamps()
    )
    if not items:
        return ""
    return (
        f'<section class="updated-foot" id="changed-when"><details class="updated-more">'
        f'<summary>{esc(ctx.t["upd_more"])}</summary><ul>{items}</ul></details></section>'
    )


def scan_status(ctx: Ctx) -> str:
    """'Last scanned / latest event / last changed: 6 December 2026 · 40 events', with the dates that are the same said
    once, from data/timeline-meta.yaml, which the evening run writes; the reader's tag for the new entries is on its row."""
    t, pre = ctx.t, prefix(ctx.lang)
    if not TIMELINE.events:
        return ""
    changed = stamps().get("timeline_changed")
    found = [
        (t["tl_lbl_scan"], date.fromisoformat(TIMELINE_META["last_scanned"])),
        (t["tl_lbl_latest"], TIMELINE.events[-1].date),
    ] + ([(t["tl_lbl_changed"], changed.day)] if changed else [])
    groups: dict[date, list[str]] = {}
    for label, day in found:
        groups.setdefault(day, []).append(label)
    parts = [
        f"{' / '.join(x if i == 0 or ctx.lang == 'zh' else x[:1].lower() + x[1:] for i, x in enumerate(labels))}: "
        f"{long_date(day, ctx.lang)}"
        for day, labels in groups.items()
    ]
    parts.append(t["tl_events"].format(n=len(TIMELINE.events)))
    nothing = f' <span class="tl-nothing">{esc(t["tl_scan_nothing"])}</span>' if TIMELINE_META.get("added") == 0 else ""
    return (
        f'<div class="tl-scan"><p class="meta">{keeper(ctx, 18, "cp-inline")} {esc(" · ".join(parts))}{nothing} · '
        f'{esc(t["cp_kept_by"])} · <a href="{pre}/sources/">{esc(t["tl_sources_link"])} →</a></p>'
        f'{otto_tag(ctx, "timeline")}</div>'
    )


def tl_labels_for(ctx: Ctx, keeper_size: int = 42) -> timeline.Labels:
    """The strings, tag names and links the timeline needs, in the page's language."""
    pre = prefix(ctx.lang)
    return timeline.Labels(
        t=ctx.t,
        tag_name=lambda s: ctx.tags[s].name(ctx.lang),
        tag_href=lambda s: f"{pre}/tags/{s}/",
        filter_href=lambda s: f"{pre}/timeline/tag/{s}/" if s else f"{pre}/timeline/",
        lang=ctx.lang,
        keeper=keeper(ctx, keeper_size),
        site=SITE,
    )


def keeper(ctx: Ctx, size: int = 34, css: str = "") -> str:
    """Checkpoint, small, linked to the bio: the head of the line wherever timeline events are shown."""
    return checkpoint.figure(ctx.t["cp_alt"], team_href(ctx, "checkpoint"), size, css)


def timeline_tag_page(ctx: Ctx, tag: Tag) -> str:
    """The events with one tag: the timeline filtered, for readers without JavaScript and for links."""
    t, pre = ctx.t, prefix(ctx.lang)
    name = tag.name(ctx.lang)
    n = timeline.tag_count(TIMELINE, tag.slug)
    title = t["tl_tag_title"].format(tag=name)
    intro = (t["tl_tag_intro_one"] if n == 1 else t["tl_tag_intro"]).format(n=n, tag=name)
    inner = f"""{timeline.tag_listing(TIMELINE, tl_labels_for(ctx), tag.slug, pre)}
<p class="read-on"><a href="{pre}/timeline/?tag={tag.slug}">{esc(t["tl_tag_whole"])}</a>
· <a href="{pre}/tags/{tag.slug}/">{esc(t["tl_tag_articles"].format(tag=name))}</a></p>"""
    # A filtered view of /timeline/ with no text of its own: followed, not indexed, not in the sitemap.
    meta = f"{intro} {tag.text[ctx.lang]['definition']}"
    head = Head(title, intro, f"/timeline/tag/{tag.slug}/", meta=meta, robots="noindex,follow")
    return simple_page(ctx, head, intro, inner)


def timeline_page(ctx: Ctx) -> str:
    """The timeline of the field: the method, the overview, the filters and the month-by-month list."""
    t = ctx.t
    tl_labels = tl_labels_for(ctx)
    inner = timeline.body(TIMELINE, tl_labels, ctx.lang, english_note=ctx.lang != "en", status=scan_status(ctx))
    body = f"""{masthead(ctx, "/timeline/", home=False)}
<main id="main" class="tl-main">
<header class="page-head tl-head">
  <h1 class="post-title">{esc(t["tl_title"])}</h1>
  <p class="standfirst">{esc(t["tl_intro"])}</p>
  <div class="stitch" aria-hidden="true"></div>
</header>
{inner}
</main>
<script src="/timeline.js?v={file_version("timeline.js")}" defer></script>"""
    return page(ctx, Head(t["tl_title"], t["tl_intro"], "/timeline/"), body)


def square(p: Post, alt: str) -> str:
    """A post's felt picture as a square thumbnail for lists."""
    if not p.hero:
        return ""
    base = f"/images/{p.hero}-square"
    return f"""<picture class="thumb">
  <source type="image/webp" srcset="{base}.webp">
  <img src="{base}.jpg" width="600" height="600" alt="{esc(alt)}" loading="lazy" decoding="async">
</picture>"""


def picture(p: Post, alt: str, css: str, sizes: str) -> str:
    """A post's felt picture: WebP with a JPEG fallback, two widths."""
    if not p.hero:
        return ""
    base = f"/images/{p.hero}"
    return f"""<picture class="{css}">
  <source type="image/webp" srcset="{base}-800.webp 800w, {base}-1360.webp 1360w" sizes="{sizes}">
  <img src="{base}-1360.jpg" srcset="{base}-800.jpg 800w, {base}-1360.jpg 1360w" sizes="{sizes}"
    width="1360" height="768" alt="{esc(alt)}" decoding="async">
</picture>"""


def numbered(html_list: str) -> str:
    """The rendered source list as a numbered reference list, each item an anchor for the notes in the text."""
    items = re.findall(r"<li>(.*?)</li>", html_list, flags=re.DOTALL)
    rows = "".join(f'<li id="source-{i}">{item}</li>' for i, item in enumerate(items, 1))
    return f'<ol class="references">{rows}</ol>'


def frame_box(ctx: Ctx, v: Version, key: str, css: str) -> str:
    """One framing section, if the post has it."""
    if key not in v.frame:
        return ""
    head = f"{keeper(ctx, 22, 'cp-inline')} " if key == "k_timeline" else ""
    return f"""<section class="{css}" aria-label="{esc(ctx.t[key])}">
  <h2 class="frame-head">{head}{esc(ctx.t[key])}</h2>
  {v.frame[key]}
</section>"""


ICON_SEND = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M7.5 7.5 12 3l4.5 4.5M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/></svg>'
)


ICON_FRIEND = (  # a small pointed felt hat, its tip bent; not a heart, which readers took for a donation
    '<svg class="ic-friend" viewBox="0 0 24 24" aria-hidden="true"><path class="hat" d="M5.4 17.2C6.7 11.6 9 6.6 13.2 3.2c1-.8 2.5-.9 3.7-.3 1.5.7 2.4 2 2.7 3.6-1.3-1-2.6-1.2-3.7-.6 1 3.500 1.900 7.300 2.600 11.300z"/>'
    '<path class="brim" d="M2.8 18.300c5.800 1.700 12.600 1.700 18.400 0"/></svg>'
)


WORDS_A_MINUTE = 200


def send_line(v: Version) -> str:
    """What a reader sends to a friend with the page's address: the post's own `send`, else the description's first sentence."""
    return v.send or re.split(r"(?<=[^\d][.!?…])\s+|(?<=[。！？])", v.description, maxsplit=1)[0].strip()


def who_line(ctx: Ctx, p: Post, author: str) -> str:
    """A phone's one line on who writes: "Backprop, an AI · 5 minutes · 7 sources". That it is an AI stands first and
    plainly; the minutes come from the words of the English text, the sources are counted."""
    t = ctx.t
    name = f'<a href="{team_href(ctx, p.author_slug)}">{esc(author)}</a>' if p.author_slug in AUTHORS else esc(author)
    several = ":" in author or "," in author
    minutes = max(1, round(p.words / WORDS_A_MINUTE))
    parts = [esc(t["who_ais" if several else "who_ai"]).replace("{name}", name)]
    parts.append(esc(t["listen_minute"] if minutes == 1 else t["listen_minutes"].replace("{n}", str(minutes))))
    if p.sources:
        parts.append(esc(t["who_source"] if p.sources == 1 else t["who_sources"].replace("{n}", str(p.sources))))
    return " · ".join(f"<span>{x}</span>" for x in parts)


def keep_row(ctx: Ctx, slug: str) -> str:
    """For whoever has no time now: beside the closed facts, two quiet ways, to keep or send this page (the system's own
    sheet, friend.js) and the letter. They stand in the text's flow, so nothing has to lie on the text while somebody
    reads (climbed for, 25 December 2026)."""
    t = ctx.t
    letter = f"{NEWSLETTER}?utm_source=hard-felt&utm_medium=friend&utm_campaign={slug}&utm_content=top"
    strings = esc(json.dumps({"done": t["friend_copied"], "copy": t["copy_word"]}, ensure_ascii=False))
    return f"""<div class="keep-row"><button type="button" data-friend="share" data-friend-at="top" data-strings="{strings}" hidden>{ICON_SEND}<b>{esc(t["keep_send"])}</b></button><a data-friend="newsletter" data-friend-at="top" href="{esc(letter)}" rel="noopener">{LOGO_NEWSLETTER}<b>{esc(t["friend_letter"])}</b></a><small>{esc(t["form_before"])}</small></div>"""


def with_brief(ctx: Ctx, v: Version, slug: str, body: str) -> str:
    """A phone reads the text first: the abstract and the key facts wait there in one closed line after the first
    paragraph. A wide screen shows them beside the text as ever (style.css shows one of the two)."""
    facts = f'<h2 class="frame-head">{esc(ctx.t["k_facts"])}</h2>\n  {v.frame["k_facts"]}' if "k_facts" in v.frame else ""
    line = f"""<details class="brief">
  <summary>{esc(ctx.t["brief"])}</summary>
  <p>{esc(v.description)}</p>
  {facts}
</details>
{keep_row(ctx, slug)}"""
    first, end, rest = body.partition("</p>\n")
    return f"{first}{end}{line}\n{rest}" if end else f"{body}\n{line}"


def share_control(ctx: Ctx, p: Post) -> str:
    """An article's share control (share.js): the system share sheet where the browser has one, else this menu of
    plain links, which also opens without script. Nothing is loaded from anyone. `data-share` names the target of a
    press and `data-article` the article, for counting."""
    t = ctx.t
    title, send = p.versions[ctx.lang].title, send_line(p.versions[ctx.lang])  # a friend gets a sentence, not a title
    url = f"{SITE}{p.path(ctx.lang)}"
    u, ti, said, both = (quote(x, safe="") for x in (url, title, send, f"{send} {url}"))
    who = f'data-article="{p.slug}"'
    strings = json.dumps({"done": t["art_share_copied"], "failed": t["art_share_failed"]}, ensure_ascii=False)
    links = "".join(
        f'<li><a data-share="{key}" {who} href="{esc(href)}" target="_blank" rel="noopener noreferrer">{name}</a></li>'
        for key, name, href in (
            ("threads", "Threads", f"https://www.threads.com/intent/post?text={both}"),
            ("x", "X", f"https://x.com/intent/post?text={said}&url={u}"),
            ("linkedin", "LinkedIn", f"https://www.linkedin.com/sharing/share-offsite/?url={u}"),
            ("whatsapp", "WhatsApp", f"https://wa.me/?text={both}"),
        )
    )
    mail = esc(f"mailto:?subject={ti}&body={both}")
    return f"""<details class="art-share" data-send="{esc(send)}">
  <summary {who}>{ICON_SEND}<span>{esc(t["art_share"])}</span></summary>
  <ul>
    <li class="art-copy" hidden><button type="button" data-share="copy" {who} data-strings="{esc(strings)}">{esc(t["art_share_copy"])}</button></li>
    <li><a data-share="email" {who} href="{mail}">{esc(t["art_share_mail"])}</a></li>
    {links}
  </ul>
</details>"""


def post_page(ctx: Ctx, p: Post, posts: list[Post]) -> str:
    """One post, set like a paper: abstract and key facts, the text, then its frame and the numbered sources."""
    v = p.versions[ctx.lang]
    rest = f"/{p.slug}/"
    sources = ""
    if "sources" in v.frame:
        sources = f"""<section class="sources" aria-label="{esc(ctx.t["sources"])}">
  <h2 class="frame-head">{esc(ctx.t["sources"])}</h2>
  {numbered(v.frame["sources"])}
</section>"""
    made = ""
    if "how_made" in v.frame:
        made = f"""<details class="how-made">
  <summary>{esc(ctx.t["how_made"])}</summary>
  {v.frame["how_made"]}
</details>"""
    meta = f"""<p class="post-meta"><time class="meta" datetime="{p.date.isoformat()}">{long_date(p.date, ctx.lang)}</time></p>
    {chips(ctx, p.tags)}
    <div class="post-acts">{heart(ctx, p.slug)}{share_control(ctx, p)}</div>"""
    body = f"""{masthead(ctx, rest, home=False)}
<main id="main">
<article class="post{" essay" if essay.of(p.slug) else ""}" data-article="{p.slug}" data-send="{esc(send_line(v))}">
  <header class="post-head">
    <h1 class="post-title">{esc(v.title)}</h1>
    {f'<p class="hook">{esc(v.hook)}</p>' if v.hook else ""}
    <p class="post-who">{who_line(ctx, p, v.author)}</p>
    <p class="byline">{author_link(ctx, p, v.author, marks(p), beside_otto=True)}</p>
    <p class="affiliation">{esc(v.byline)}</p>
    {otto_tag(ctx, p.slug, cls=" post-tag")}
    <div class="post-more">{meta}</div>
  </header>
  {essay.player(p.slug, ctx.t, ctx.lang)}
  <figure class="hero">
    {picture(p, v.hero_alt, "hero-picture", "(min-width: 1100px) 1040px, 100vw")}
    <figcaption>{esc(v.hero_caption)}</figcaption>
  </figure>
  <div class="article-grid">
    <p class="standfirst"><span class="abstract-label">{esc(ctx.t["abstract"])}</span> {esc(v.description)}</p>
    {frame_box(ctx, v, "k_facts", "frame facts")}
    <div class="post-text">
    <div class="post-body">
{with_brief(ctx, v, p.slug, essay.with_film(v.body, p.slug, ctx.t, ctx.lang))}
    </div>
    {friend_end(ctx, p)}
    </div>
    {clip.place(p.slug, ctx.t, ctx.lang)}
    <div class="post-more">{meta}</div>
  </div>{essay.bets(p.slug, ctx.t, ctx.lang)}{essay.series_line(p.slug, ctx.t, ctx.lang)}
  {frame_box(ctx, v, "k_remember", "frame remember")}
  {shop.article_block(sys.modules[__name__], ctx, p.slug)}
  {author_card(ctx, p)}
  {read_next(ctx, p, posts)}
  <footer class="endmatter">
    {frame_box(ctx, v, "k_terms", "frame terms")}
    {frame_box(ctx, v, "k_previously", "frame previously")}
    {frame_box(ctx, v, "k_timeline", "frame timeline")}
    {sources}
    {made}
  </footer>
  {scores.box(CARD, p.slug, labels(ctx), ctx.lang)}
  {meter_box(ctx, p)}
  {newsletter_line(ctx)}
</article>
</main>
<script src="/share.js?v={file_version("share.js")}" defer></script>{essay.head_tags(p.slug, file_version, clip=True)}"""
    image = hero_image(p, v.hero_alt) or cover(ctx)
    author_url = (
        f"{SITE}{team_href(ctx, p.author_slug)}" if p.author_slug in AUTHORS else f"{SITE}{prefix(ctx.lang)}/about/#team"
    )
    tag_names = [ctx.tags[s].name(ctx.lang) for s in p.tags]
    head = Head(
        v.title,
        v.description,
        rest,
        "article",
        image=image,
        article=Article(went_online(p), modified(p), author_url, tag_names),
        large=True,
        doc_title=f"{esc(short)} {SEP} {TITLE}" if (short := essay.short(p.slug, ctx.lang)) else "",
    )
    head.jsonld = [post_ld(ctx, p, head), breadcrumbs(ctx, (v.title, rest)), *essay.film_ld(p, ctx.t, ctx.lang, SITE)]
    return page(ctx, head, once(body))


def hero_image(p: Post, alt: str) -> Image | None:
    """A post's own picture at its largest rendition (the pipeline makes 1360 x 768), for link previews."""
    return Image(f"/images/{p.hero}-1360.jpg", 1360, 768, alt) if p.hero else None


def modified(p: Post) -> str:
    """When a post was last corrected, or nothing; never earlier than its publication."""
    dates = [c["date"] for c in CORRECTIONS if c["post"] == p.slug]
    if not dates:
        return ""
    when = datetime.fromisoformat(f"{max(dates)}T12:00:00+00:00")
    return max(when, datetime.fromisoformat(went_online(p))).isoformat()


def post_ld(ctx: Ctx, p: Post, head: Head) -> dict[str, object]:
    """A post's structured data: the article, its fictional author, the publisher, the licence of the text."""
    v = p.versions[ctx.lang]
    url = f"{SITE}{p.path(ctx.lang)}"
    image = head.image or cover(ctx)
    article = head.article
    assert article is not None  # noqa: S101 - set by post_page
    data: dict[str, object] = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "@id": f"{url}#article",
        "headline": v.title,
        "description": v.description,
        "image": {
            "@type": "ImageObject",
            "url": f"{SITE}{image.src}",
            "width": image.width,
            "height": image.height,
            "caption": image.alt,
        },
        "datePublished": article.published,
        "inLanguage": HTML_LANG[ctx.lang],
        "author": {
            "@type": "Thing",
            "name": v.author,
            "url": article.author_url,
            "description": ctx.t["ld_fictional"],
        },
        "publisher": publisher(),
        "mainEntityOfPage": url,
        "url": url,
        "isAccessibleForFree": True,
        "license": LICENCE,
        "keywords": article.tags,
    }
    if article.modified:
        data["dateModified"] = article.modified
    return data


def once(html_text: str) -> str:
    """Keep only the first margin note for each source on a page; later numerals still link to the list."""
    seen: set[str] = set()

    def keep(match: re.Match[str]) -> str:
        n = match.group(1)
        if n in seen:
            return ""
        seen.add(n)
        return match.group(0)

    return re.sub(r'<span class="sidenote" aria-hidden="true"><b>(\d+)</b>.*?</span>', keep, html_text)


def count(ctx: Ctx, n: int) -> str:
    """1 post, 2 posts."""
    return ctx.t["post_one"] if n == 1 else ctx.t["post_many"].replace("{n}", str(n))


def headlines_tagged(slug: str) -> list[tuple[str, dict[str, object]]]:
    """(edition day, headline) of every p(doom) headline with the tag, newest first."""
    found = [(ed["date"], e) for ed in WOS for e in ed["entries"] if slug in e.get("tags", [])]
    return dated.newest_first(found, key=lambda x: (x[1]["date"], x[0]))


def products_tagged(slug: str) -> list["shop.Product"]:
    """The shop's products with the tag, while the shop is open."""
    return [p for p in shop.PRODUCTS if slug in p.tags] if shop.is_open() else []


def tag_total(slug: str, posts: list[Post]) -> int:
    """Articles, Exponential entries, p(doom) headlines and shop products that carry the tag."""
    entries = sum(slug in p.tags for p in posts) + timeline.tag_count(TIMELINE, slug)
    return entries + len(headlines_tagged(slug)) + len(products_tagged(slug))


def tag_counts(ctx: Ctx, slug: str, posts: list[Post]) -> str:
    """The overview's line for one tag: "1 post · Exponential: 58 · p(doom): 3"; empty kinds are left out."""
    n = sum(slug in p.tags for p in posts)
    events, headlines = timeline.tag_count(TIMELINE, slug), len(headlines_tagged(slug))
    products = len(products_tagged(slug))
    parts = [count(ctx, n)] if n or not (events or headlines or products) else []
    parts += [f"{ctx.t['timeline']}: {events}"] if events else []
    parts += [f"p(doom): {headlines}"] if headlines else []
    parts += [f"{ctx.t['shop_title']}: {products}"] if products else []
    return " · ".join(parts)


def tag_headlines(ctx: Ctx, slug: str) -> str:
    """The p(doom) headlines with one tag, each in the source's words, linked to it, with the crab's verdict."""
    pre = prefix(ctx.lang)
    items = []
    for _, e in headlines_tagged(slug):
        chips_ = "".join(
            f'<li><a class="chip tl-chip" href="{pre}/tags/{s}/">{esc(ctx.tags[s].name(ctx.lang))}</a></li>'
            for s in e["tags"]
        )
        day = date.fromisoformat(e["date"])
        items.append(
            f'<li class="tl-tag-item"><time class="meta" datetime="{e["date"]}">{long_date(day, ctx.lang)}</time>'
            f' <a href="{esc(e["url"])}" rel="noopener"{" lang=\'en\'" if ctx.lang == "en" else ""}>'
            f"{said(e['headline'], ctx)}</a>"
            f'<span class="meta tag-source">{esc(e["source"])} · {esc(ctx.t[e["verdict"]])}</span>'
            f' <ul class="chips tl-row-chips">{chips_}</ul></li>'
        )
    return f'<ol class="tl-tag-list">{"".join(items)}</ol>'


def tag_index(ctx: Ctx, posts: list[Post]) -> str:
    """Every tag with its definition, grouped into the world and Heinzel life."""
    groups = []
    for kind in ("world", "life"):
        rows = []
        for tag in (t for t in ctx.tags.values() if t.kind == kind):
            text = tag.text[ctx.lang]
            rows.append(f"""    <li class="tag-row">
      <a class="chip" href="{prefix(ctx.lang)}/tags/{tag.slug}/">{esc(text["name"])}</a>
      <span class="tag-count">{esc(tag_counts(ctx, tag.slug, posts))}</span>
      <p class="tag-def">{esc(text["definition"])}</p>
    </li>""")
        groups.append(f"""<section class="tag-group">
  <h2 class="contents-head">{esc(ctx.t[kind])}</h2>
  <ul class="tag-list">
{chr(10).join(rows)}
  </ul>
</section>""")
    body = f"""{masthead(ctx, "/tags/", home=False)}
<main id="main">
<header class="page-head">
  <h1 class="post-title">{esc(ctx.t["tags"])}</h1>
  <p class="standfirst">{esc(ctx.t["tags_intro"])}</p>
</header>
{chr(10).join(groups)}
</main>"""
    return page(ctx, Head(ctx.t["tags"], ctx.t["tags_intro"], "/tags/"), body)


def tag_page(ctx: Ctx, tag: Tag, posts: list[Post]) -> str:
    """One tag: its definition, what it is not, then its articles, Exponential entries and p(doom) headlines."""
    text = tag.text[ctx.lang]
    pre = prefix(ctx.lang)
    tagged = [p for p in posts if tag.slug in p.tags]
    items = "\n".join(entry(ctx, p) for p in tagged)
    listing = f'<ol class="entries">\n{items}\n</ol>' if tagged else f'<p class="empty">{esc(ctx.t["no_posts"])}</p>'
    rest = f"/tags/{tag.slug}/"
    n = timeline.tag_count(TIMELINE, tag.slug)
    on_timeline = (
        f'<h2 class="contents-head" id="exponential">{esc(ctx.t["timeline"])} · {n}</h2>\n'
        f'<p class="read-on tag-timeline">{keeper(ctx, 22, "cp-inline")} '
        f'<a href="{pre}/timeline/tag/{tag.slug}/">'
        f"{esc(ctx.t['tl_on_timeline_one' if n == 1 else 'tl_on_timeline_n'].format(n=n))}</a></p>\n"
        f"{timeline.tag_listing(TIMELINE, replace(tl_labels_for(ctx), keeper=''), tag.slug, pre)}"
        if n
        else ""
    )
    h = len(headlines_tagged(tag.slug))
    on_doom = (
        f'<h2 class="contents-head" id="p-doom">p(doom) · {h}</h2>\n'
        f'<p class="read-on"><a href="{pre}/worry-or-sweep/">{esc(ctx.t["worry_title"])}</a></p>\n'
        f"{tag_headlines(ctx, tag.slug)}"
        if h
        else ""
    )
    wares = products_tagged(tag.slug)
    on_shop = (
        f'<h2 class="contents-head" id="shop">{esc(ctx.t["shop_title"])} · {len(wares)}</h2>\n'
        f'<div class="tag-shop">{shop.rows(sys.modules[__name__], ctx, shop.mixed(wares), "shop", pictures=True)}</div>'
        if wares
        else ""
    )
    body = f"""{masthead(ctx, rest, home=False)}
<main id="main">
<header class="page-head">
  <p class="meta"><a href="{prefix(ctx.lang)}/tags/">{esc(ctx.t["tags"])}</a> · {esc(ctx.t[tag.kind])}</p>
  <h1 class="post-title">{esc(text["name"])}</h1>
  <p class="standfirst">{esc(text["definition"])}</p>
  <p class="is-not"><span>{esc(ctx.t["is_not"])}:</span> {esc(text["is_not"])}</p>
</header>
<h2 class="contents-head">{count(ctx, len(tagged))}</h2>
{listing}
{on_timeline}
{on_doom}
{on_shop}
</main>"""
    head = Head(
        text["name"],
        text["definition"],
        rest,
        doc_title=f"{text['name']} {SEP} {ctx.t['tags']} {SEP} {TITLE}",
        meta=f"{text['definition']} {ctx.t['is_not']}: {text['is_not']}",
        # A tag with nothing filed under it is only a definition: followed, not indexed.
        robots="" if tag_total(tag.slug, posts) else "noindex,follow",
        jsonld=[breadcrumbs(ctx, (ctx.t["tags"], "/tags/"), (text["name"], rest))],
    )
    return page(ctx, head, body)


def person_ld() -> dict[str, object]:
    """The human of the About page as a schema.org Person: his name and his own homepage (ruling 306)."""
    home = "https://helmut.hoffer-von-ankershoffen.me/"
    return {"@context": "https://schema.org", "@type": "Person", "@id": OWNER_ID, "name": "Helmut Hoffer von Ankershoffen", "url": home, "sameAs": [home]}


def about_page(ctx: Ctx) -> str:
    """The About page: what Hard Felt is and who writes it, from pages/about.md and its translations."""
    name = "about.md" if ctx.lang == "en" else f"{ctx.lang}/about.md"
    meta, source = frontmatter(ROOT / "pages" / name)
    if not {"title", "description"} <= meta.keys():
        fail(f"pages/{name}", "needs title and description")
    body = f"""{masthead(ctx, "/about/", home=False)}
<main id="main">
<article class="post">
  <header class="post-head">
    <h1 class="post-title">{esc(meta["title"])}</h1>
    <p class="standfirst">{esc(meta["description"])}</p>
    <div class="stitch" aria-hidden="true"></div>
  </header>
  <div class="post-body">
{team_faces(ctx)}
{shop.about(sys.modules[__name__], ctx, render(source, ctx.lang, []))}
{shorts_about(ctx)}
{team_inner(ctx)}
<p class="concept-line">{esc(ctx.t["concept_about"])}
<a href="{prefix(ctx.lang)}/precision-and-recall/#concept">{esc(ctx.t["pr_title"])} →</a></p>
{newsletter_line(ctx)}
  </div>
  <p class="back"><a href="{prefix(ctx.lang)}/">{esc(ctx.t["all_posts"])}</a></p>
</article>
</main>"""
    return page(ctx, Head(meta["title"], meta["description"], "/about/", jsonld=[person_ld()]), body)


def rubric_page(ctx: Ctx) -> str:
    """The rubric the judges score by: rubric.md in English, pages/<lang>/rubric.md for the others."""
    if ctx.lang == "en":
        text = (ROOT / "rubric.md").read_text(encoding="utf-8")
        title, _, source = text.partition("\n")
        title, description = title.lstrip("# ").strip(), ctx.t["rubric_meta"]
    else:
        meta, source = frontmatter(ROOT / "pages" / ctx.lang / "rubric.md")
        title, description = meta["title"], meta["description"]
    # The page's title is its one <h1>; a part heading in the text is set as an <h2> that looks the same.
    html_body = re.sub(r"<h1>(.*?)</h1>", r'<h2 class="part">\1</h2>', render(source, ctx.lang, []))
    # The seven criteria are the first seven paragraphs that open with a bold name, in every language; the scores
    # link to them by these anchors.
    anchors = iter(("grounded", "one-idea", "structure", "voice", "wit", "fairness", "usefulness"))
    html_body = re.sub(
        r"<p><strong>",
        lambda m: f'<p id="{anchor}"><strong>' if (anchor := next(anchors, "")) else m.group(0),
        html_body,
    )
    body = f"""{masthead(ctx, "/rubric/", home=False)}
<main id="main">
<article class="post">
  <header class="post-head">
    <h1 class="post-title">{esc(title)}</h1>
    <div class="stitch" aria-hidden="true"></div>
  </header>
  <div class="post-body">
{html_body}
  </div>
</article>
</main>"""
    return page(ctx, Head(title, description, "/rubric/"), body)


# Who reads the episodes and which model gives the voice. Named like the referees' voices.
READER, READER_MODEL = "otto", "Qwen3-TTS 1.7B"
SPEEDS = ("0.75", "1", "1.25", "1.5", "1.75", "2")
# The player's icons, drawn once per page and used by reference (the CSP allows no inline style).
LISTEN_ICONS = (
    '<svg class="felt-defs" aria-hidden="true" focusable="false" width="0" height="0">'
    '<symbol id="i-play" viewBox="0 0 24 24"><path d="M7 4.9c0-1.1 1.2-1.8 2.1-1.2l11 7.1c.9.6.9 1.8 0 2.4l-11 '
    '7.1c-.9.6-2.1-.1-2.1-1.2z"/></symbol>'
    '<symbol id="i-pause" viewBox="0 0 24 24"><rect x="5.5" y="4" width="4.6" height="16" rx="1.4"/>'
    '<rect x="13.9" y="4" width="4.6" height="16" rx="1.4"/></symbol>'
    '<symbol id="i-back" viewBox="0 0 24 24"><path d="M12 5.2a7.6 7.6 0 1 1-7.2 5.2"/><path d="M12.4 1.9 8.9 5.2l3.5 '
    '3.3"/><text x="12" y="15.4" font-family="ui-sans-serif,system-ui,Helvetica,Arial,sans-serif" font-size="7.2" '
    'font-weight="700" text-anchor="middle" fill="currentColor" stroke="none">15</text></symbol>'
    '<symbol id="i-fwd" viewBox="0 0 24 24"><path d="M12 5.2a7.6 7.6 0 1 0 7.2 5.2"/><path d="M11.6 1.9l3.5 3.3-3.5 '
    '3.3"/><text x="12" y="15.4" font-family="ui-sans-serif,system-ui,Helvetica,Arial,sans-serif" font-size="7.2" '
    'font-weight="700" text-anchor="middle" fill="currentColor" stroke="none">30</text></symbol>'
    '<symbol id="i-broom" viewBox="0 0 24 24"><path d="M19.5 3 12 12.5"/><path d="M8.3 10.8l6 4.6-3.4 5.6-8.4-5.4z"/>'
    '<path d="M6.2 17.2l2.2-3.2M9.4 19.3l2.2-3.4"/></symbol>'
    '<symbol id="i-line" viewBox="0 0 24 24"><path d="M3 12h18" stroke-dasharray="2.6 3"/>'
    '<circle cx="6" cy="12" r="2.6" fill="currentColor"/><circle cx="17" cy="12" r="2.6" fill="currentColor"/></symbol>'
    '<symbol id="i-page" viewBox="0 0 24 24"><path d="M6 3h8.5L19 7.5V21H6z"/><path d="M14.5 3v4.5H19M9 12h7M9 '
    '15.5h7"/></symbol>'
    '<symbol id="i-up" viewBox="0 0 24 24"><path d="M5 15l7-7 7 7"/></symbol>'
    '<symbol id="i-down" viewBox="0 0 24 24"><path d="M5 9l7 7 7-7"/></symbol>'
    '<symbol id="i-text" viewBox="0 0 24 24"><path d="M4 7h16M4 12h16M4 17h9" stroke-dasharray="3.4 2.6"/></symbol>'
    "</svg>"
)


def icon(name: str, line: bool = False) -> str:
    """One of the player's icons, by reference."""
    cls = f"ic i-{name} ln" if line else f"ic i-{name}"
    return f'<svg class="{cls}" aria-hidden="true" focusable="false"><use href="#i-{name}"/></svg>'


PLAY_PAUSE = icon("play") + icon("pause")


def reader_face(size: int, *, named: bool = False) -> str:
    """Otto's portrait: decoration inside a control that carries its own name, named where it is the link."""
    name = str(AUTHORS[READER]["portrait"])
    alt = esc(str(AUTHORS[READER]["name"])) if named else ""
    return (
        f'<picture class="otto-face"><source type="image/webp" srcset="/images/authors/{name}.webp">'
        f'<img src="/images/authors/{name}.jpg" width="{size}" height="{size}" alt="{alt}" loading="lazy"></picture>'
    )


def listen_credit(ctx: Ctx, model: bool = False) -> str:
    """'Read by Otto, an AI voice.', the name linked to the reader's page. The model's name is for the reader's
    own page only (`model=True`): never in a player, a teaser or the list of episodes."""
    name = f'<a href="{team_href(ctx, READER)}">{esc(str(AUTHORS[READER]["name"]))}</a>'
    line = esc(ctx.t["listen_by_model" if model else "listen_by"].format(name="\0", model=READER_MODEL))
    return line.replace("\0", name)


def otto_tag(ctx: Ctx, what: str, *, date: str = "", cls: str = "") -> str:
    """Otto's speech tag: the one trigger of a page's audio. It plays that item where it stands (`what` is a part's id,
    or "episode" for the newest episode; `date` pins an edition). Hidden until listen.js finds its audio, so a day
    without audio has no tag and no placeholder."""
    day = f' data-listen-date="{esc(date)}"' if date else ""
    return (
        f'<p class="otto-slot{cls}" data-listen-tag="{esc(what)}"{day} hidden><button class="otto-tag" type="button">'
        f'{reader_face(36)}<span class="otto-say">{PLAY_PAUSE}<b></b><span class="otto-meta"></span><i></i></span>'
        f"</button></p>"
    )


def hero_listen(ctx: Ctx) -> str:
    """The front page's one way to the newest episode: Otto's tag, 'Latest episode · 9 min'. The voice credit and all
    episodes are in the player and on Listen."""
    return otto_tag(ctx, "episode", cls=" otto-hero")


def listen_index(ctx: Ctx) -> str:
    """The Listen page's list of episodes, and the one credit line; listen.js fills in the episodes."""
    face = f'<a class="listen-face" href="{team_href(ctx, READER)}">{portrait(AUTHORS[READER], 48)}</a>'
    return (
        f'<div class="listen-index" data-listen="all" hidden><div class="listen-by">{face}'
        f"<p>{listen_credit(ctx)}</p></div></div>"
    )


ICON_HEART = '<svg viewBox="0 0.5 24 24" aria-hidden="true"><path d="M12 20.5s-7.5-4.6-9.2-9.4C1.6 7.6 4 4.5 7.3 4.5c2 0 3.6 1.1 4.7 2.7 1.1-1.6 2.7-2.7 4.7-2.7 3.3 0 5.7 3.1 4.5 6.6-1.7 4.8-9.2 9.4-9.2 9.4z"/></svg>'


def heart(ctx: Ctx, slug: str, at: str = "") -> str:
    """The heart of an article (owner, 25 December 2026): one count per article on /likes, the same in every language and
    nothing about who gave it (friend.js, which also shows it: without script there is none). Several stand on a page, all
    of them the same heart: beside "Share", at the foot (`at` = "foot", the sign alone) and at the end (`at` = "end")."""
    word = esc(ctx.t["heart"])
    name, inner = (f' aria-label="{word}"', "") if at == "foot" else ("", f'<b>{word}</b><span class="heart-n"></span>')
    return f'<button type="button" class="heart{f" heart-{at}" if at else ""}" data-key="post/{slug}" aria-pressed="false"{name} hidden>{ICON_HEART}{inner}</button>'


def friend_ways(ctx: Ctx, at: str, campaign: str, button: str = "") -> str:
    """The ways to stay, `at` the foot of a page or the end of an article: the letter large, then plainly to follow us, on X,
    Instagram and YouTube, and the page sent to a friend (friend.js; without script it is not there), each a whole sentence in
    one line. Whoever came from Instagram finds that first. `data-friend` names the way of a press and `data-friend-at` the
    place, for counting."""
    t = ctx.t
    mark = f'data-friend-at="{at}"'
    letter = f"{NEWSLETTER}?utm_source=hard-felt&utm_medium=friend&utm_campaign={campaign}&utm_content={at}"
    call = f'    <p class="fw-or">{esc(t["friend_or"])}</p>\n    <p class="fw-why">{esc(t["friend_why"])}</p>\n' if button else ""  # the menu says it at its top
    note = "" if button else f"<small>{esc(t['friend_letter_note'])}</small>"  # at the end the words above say it
    return f"""<div class="fw">
    <a class="fw-letter" data-friend="newsletter" {mark} href="{esc(letter)}" rel="noopener">{LOGO_NEWSLETTER}<span><b>{esc(button or t["friend_letter"])}</b>{note}</span></a>
    <p class="fw-note">{esc(t["form_before"])}</p>
{call}    <a data-friend="x" {mark} href="{esc(X_FOLLOW)}" rel="noopener me">{LOGO_X}<b>{esc(t["friend_x"])}</b></a>
    <a data-friend="instagram" {mark} href="{INSTAGRAM}" rel="noopener me">{LOGO_INSTAGRAM}<b>{esc(t["friend_instagram"])}</b></a>
    <a data-friend="youtube" {mark} href="{YOUTUBE}" rel="noopener me">{LOGO_YOUTUBE}<b>{esc(t["friend_youtube"])}</b></a>
    <button type="button" data-friend="share" {mark} data-strings="{esc(json.dumps({"done": t["friend_copied"], "copy": t["copy_word"]}, ensure_ascii=False))}" hidden>{ICON_SEND}<b>{esc(t["friend_share"])}</b></button>
  </div>"""


def friend_button(ctx: Ctx, rest: str, *, article: bool = False) -> str:
    """The small button at the foot of every page (owner, 25 December 2026): "Become a friend" beside "Listen". When the
    two come and go says friend.js; without script this one stands there and folds out. An article has its heart between them."""
    t = ctx.t
    campaign = re.sub(r"[^a-z0-9]+", "-", rest.lower()).strip("-") or "front"
    return f"""<div class="friend-row">{heart(ctx, rest.strip("/"), "foot") if article else ""}
<details class="friend" data-thanks="{esc(t["friend_thanks"])}" data-form="{NEWSLETTER_FORM}" data-form-strings="{esc(json.dumps({k: t["form_" + k] for k in ("say", "title", "own")}, ensure_ascii=False))}">
  <summary>{ICON_FRIEND}<span>{esc(t["friend"])}</span></summary>
  <div class="friend-in">
  <p class="friend-call">{esc(t["friend_call"])}</p>
  <p class="fw-why">{esc(t["friend_why"])}</p>
  {friend_ways(ctx, "foot", campaign)}
  </div>
</details>
</div>"""


def friend_end(ctx: Ctx, p: Post) -> str:
    """The question, directly after the last sentence of the text. The letter brings the night's articles and the day's
    five headlines, never an essay: so an essay's words promise the nights, not the next essay."""
    t = ctx.t
    own = "_essay" if essay.of(p.slug) else ""
    return f"""<section class="friend-end" aria-label="{esc(t["friend"])}">
  {heart(ctx, p.slug, "end")}
  <h2>{esc(t["friend_end" + own])}</h2>
  <p>{esc(t["friend_end_what"])}</p>
  {friend_ways(ctx, "end", p.slug, t["friend_next"])}
</section>"""


def listen_dock(ctx: Ctx) -> str:
    """The one player of every page: the hidden audio, the felt bar at the foot and the full player it opens.

    Hidden until listen.js has read /audio/latest.json. Every label listen.js sets comes from data-strings.
    """
    t = ctx.t
    keys = (
        "part parts min reader aria minute minutes pause resume play loading error today open "
        "episode_name article playing latest new_entries"
    ).split()
    strings = {key: t["listen_" + key] for key in keys} | {"name": str(AUTHORS[READER]["name"]), "site": TITLE}
    speeds = "".join(f'<option value="{s}"{" selected" if s == "1" else ""}>{s}×</option>' for s in SPEEDS)
    back = f'<button class="gb pl-skip" type="button" data-skip="-15" aria-label="{esc(t["listen_back"])}">{icon("back", line=True)}</button>'
    fwd = f'<button class="gb pl-skip" type="button" data-skip="30" aria-label="{esc(t["listen_forward"])}">{icon("fwd", line=True)}</button>'
    # The text as it is read: a toggle in the full player, a panel there and one line on the bar. Hidden until
    # listen.js finds captions for what plays.
    cc = (
        f'<button class="cc-btn" type="button" aria-pressed="false" aria-label="{esc(t["listen_cc_label"])}" title="{esc(t["listen_cc_label"])}" hidden>'
        f'<span class="cc-badge" aria-hidden="true">{esc(t["listen_cc"])}</span></button>'
    )
    panel = (
        f'<div class="cc" hidden><div class="cc-scroll"><ol class="cc-list" aria-label="{esc(t["listen_cc_list"])}"></ol></div>'
        f'<p class="cc-note" hidden></p><button class="cc-follow" type="button" hidden>{icon("down", line=True)}'
        f'<span>{esc(t["listen_cc_follow"])}</span></button></div>'
    )
    return f"""<section class="dock" aria-label="{esc(t["listen_player"])}" data-strings="{esc(json.dumps(strings, ensure_ascii=False))}" hidden>
  <audio preload="none" controlslist="nodownload noplaybackrate noremoteplayback"></audio>
  <div class="dk-thread" aria-hidden="true"></div>
  <p class="dk-cc" aria-hidden="true" hidden></p>
  <div class="dk-row">
    <button class="dk-main" type="button">{reader_face(42)}{PLAY_PAUSE}<span class="dk-short"><i></i> <span></span></span><span class="dk-txt"><b></b><span></span></span></button>
    <button class="fb dk-play" type="button">{PLAY_PAUSE}</button>
    <button class="gb dk-open" type="button" aria-label="{esc(t["listen_open"])}">{icon("up", line=True)}</button>
    <button class="gb dk-less" type="button" aria-label="{esc(t["listen_less"])}">{icon("down", line=True)}</button>
  </div>
  <p class="vh" role="status" aria-live="polite"></p>
</section>
<dialog class="sheet" aria-label="{esc(t["listen_player"])}">
  <div class="sheet-in">
    <div class="sheet-top"><span class="pl-when"></span><button class="gb sheet-close" type="button"
      aria-label="{esc(t["listen_close"])}">{icon("down", line=True)}</button></div>
    <div class="pl" role="group" aria-label="{esc(t["listen_player"])}">
      <div class="pl-head"><a class="pl-face" href="{team_href(ctx, READER)}">{reader_face(48, named=True)}</a><div class="pl-ttl">
        <p class="pl-part" aria-live="polite"><b></b></p></div></div>
      {panel}
      <div class="thread"><div class="knots" aria-hidden="true"></div><input type="range" min="0" max="100" value="0"
        step="5" aria-label="{esc(t["listen_position"])}"></div>
      <div class="pl-times"><span class="pl-cur"></span><span class="pl-rem"></span></div>
      <div class="pl-ctl"><label class="spd-sel"><span class="vh">{esc(t["listen_speed"])}</span><select>{speeds}</select></label>
        <div class="trio">{back}<button class="fb big pl-play" type="button">{PLAY_PAUSE}</button>{fwd}</div>{cc}</div>
    </div>
    <div class="sheet-foot"><a href="{prefix(ctx.lang)}/listen/">{esc(t["listen_all"])} →</a><span>{listen_credit(ctx)}</span></div>
  </div>
</dialog>"""


def listen_page(ctx: Ctx) -> str:
    """Every spoken episode, newest first; filled in by listen.js from /audio/latest.json."""
    t = ctx.t
    head = Head(t["listen_title"], t["listen_intro"], "/listen/", meta=t["listen_meta"])
    return simple_page(ctx, head, t["listen_intro"], listen_index(ctx))


def simple_page(ctx: Ctx, head: Head, intro: str, inner: str, sub: str = "") -> str:
    """A plain page in the site's shell: a title (with its older, longer name under it, if any), an intro and its
    content."""
    lead_in = f'<p class="standfirst">{esc(intro)}</p>' if intro else ""
    lead_in = (f'<p class="post-sub">{esc(sub)}</p>' if sub else "") + lead_in
    body = f"""{masthead(ctx, head.rest, home=False)}
<main id="main">
<article class="post page">
  <header class="post-head">
    <h1 class="post-title">{esc(head.title)}</h1>
    {lead_in}
    <div class="stitch" aria-hidden="true"></div>
  </header>
  <div class="post-body">
{inner}
  </div>
</article>
</main>"""
    return page(ctx, head, body)


def legal_page(ctx: Ctx, name: str) -> str:
    """The privacy notice or the imprint, adapted from the band site's (pages/legal/)."""
    sub = "" if ctx.lang == "en" else f"{ctx.lang}/"
    inner = (ROOT / "pages" / "legal" / f"{sub}{name}.html").read_text(encoding="utf-8")
    found = re.search(r"<h1>(.*?)</h1>", inner)
    title = found.group(1) if found else ctx.t[f"{name}_title"]
    inner = re.sub(r"<h1>.*?</h1>\s*", "", inner, count=1)
    if name == "privacy":
        inner = shop.privacy(inner, ctx.lang, ROOT / "pages" / "legal")
    return simple_page(ctx, Head(title, ctx.t[f"{name}_meta"], f"/{name}/"), "", inner)


def score_rows(ctx: Ctx, posts: list[Post]) -> str:
    """Every article, both judges: the score of its day and the newest model's, each with the model; sources, notes, corrections."""
    both = [CARD.judge(role, judged_articles(ctx, posts)) for role in scores.ROLES]
    places = [{a.slug: i for i, a in enumerate(judge.articles)} for judge in both]

    def cell(judge: judges.Judge, j: scores.Judging | None, css: str = "") -> str:
        if j is None:
            return f"<td>{esc(ctx.t['not_yet'])}</td>"
        when = judges.day(j.date, ctx.lang)
        return (
            f'<td{css}><b class="num">{judges.num(j.mean, ctx.lang)}</b> <span class="jd-by" title="{esc(when)}">'
            f"{judges.key(judge.shape[j.model_id], judges.css_of(j, judge.newest))} {esc(j.model)}</span></td>"
        )

    rows = []
    for p in posts:
        v = p.versions[ctx.lang]
        sources = numbered(v.frame.get("sources", "")).count('<li id="source-')
        counts = (("sc_sources", sources), ("sc_notes", v.notes), ("sc_corrections", sum(c["post"] == p.slug for c in CORRECTIONS)))
        for k, (judge, at) in enumerate(zip(both, places, strict=True)):
            i = at.get(p.slug)
            first, now = (None, None) if i is None else (judge.first[i], judge.now[i])
            same = ' class="is-same"' if now is not None and now is first else ""
            if k == 0:
                rows.append(
                    f'<tr class="article"><th colspan="3" scope="colgroup"><a href="{p.path(ctx.lang)}">{esc(v.title)}</a>'
                    f'<small><time datetime="{p.date.isoformat()}">{long_date(p.date, ctx.lang)}</time> · '
                    f"{' · '.join(f'{esc(ctx.t[name])} {n}' for name, n in counts)}</small></th></tr>"
                )
            rows.append(
                f'<tr><th scope="row">{esc(ctx.t["role_" + judge.role])}</th>{cell(judge, first)}{cell(judge, now, same)}</tr>'
            )
    return "".join(rows)


def has_cleared(p: Post) -> bool:
    """Both latest judgings clear the threshold (the rule the page's verdict uses)."""
    latest = CARD.latest(p.slug)
    pr, rc = latest.get("precision"), latest.get("recall")
    return bool(pr and rc) and all(
        j.total >= MIN_TOTAL and j.scores["grounded"] == SCALE_TOP and min(j.scores.values()) >= MIN_CRITERION
        for j in (pr, rc)
    )


def overview(ctx: Ctx, posts: list[Post]) -> str:
    """A compact overview, every figure counted from the same judgings as the page below it."""
    t = ctx.t
    judged = [p for p in posts if {"precision", "recall"} <= set(CARD.latest(p.slug))]
    newest = judged[0]  # posts come newest first
    both = {role: CARD.judge(role, judged_articles(ctx, posts)) for role in scores.ROLES}

    def mean(role: str) -> tuple[str, str]:
        judge = both[role]
        of = [j.total for j in judge.now if j]
        now = f"{decimal(sum(of) / len(of), ctx.lang)}/35"
        if len(judge.seats) == 1 and not judge.standins:
            return now, judge.newest.model
        day = decimal(sum(j.total for j in judge.first) / len(judge.first), ctx.lang)
        return now, f"{judge.newest.model} · {t['jd_was'].format(score=f'{day}/35')}"

    cleared = sum(has_cleared(p) for p in judged)
    nl = CARD.latest(newest.slug)
    cells = [
        (t["ov_judged"], str(len(judged))),
        (t["ov_mean_precision"], *mean("precision")),
        (t["ov_mean_recall"], *mean("recall")),
        (t["ov_cleared"], f"{round(100 * cleared / len(judged))} % ({cleared}/{len(judged)})"),
        (t["ov_newest"], f"{nl['precision'].total}/35 · {nl['recall'].total}/35"),
        (t["ov_threshold"], f"{MIN_TOTAL}/35"),
    ]
    items = "".join(
        f"<div><dt>{esc(k)}</dt><dd>{esc(v)}{''.join(f'<small>{esc(x)}</small>' for x in more)}</dd></div>" for k, v, *more in cells
    )
    return f'<section class="pr-overview" aria-label="{esc(t["ov_head"])}"><h2>{esc(t["ov_head"])}</h2><dl>{items}</dl></section>'


def score_detail(ctx: Ctx, p: Post, is_open: bool = False) -> str:
    """One article's full record: every criterion from each judge with its reason, totals, the threshold, history."""
    t = ctx.t
    latest = CARD.latest(p.slug)
    pr, rc = latest.get("precision"), latest.get("recall")
    rows = "".join(
        f'<tr><th scope="row"><a href="{prefix(ctx.lang)}/rubric/#{c.replace("_", "-")}">{esc(t["c_" + c])}</a></th>'
        + "".join(
            f'<td class="num">{j.scores[c]}</td><td class="reason">{said(j.reasons[c], ctx)}</td>'
            if j
            else "<td></td><td></td>"
            for j in (pr, rc)
        )
        + "</tr>"
        for c in scores.CRITERIA
    )
    cleared = has_cleared(p)
    verdict = t["cleared"] if cleared else t["not_cleared"]
    totals = "".join(
        f"<p><b>{esc(t['role_' + role])}</b> ({esc(j.model)}, {esc(judges.day(j.date, ctx.lang))}): {esc(t['sc_total'])} {j.total}/35. "
        f"{esc(t['one_change'])}: {said(j.one_change, ctx)}</p>"
        for role, j in (("precision", pr), ("recall", rc))
        if j
    )
    record = judges.rounds_table(CARD.judgings, p.slug, labels(ctx)) if latest else ""
    v = p.versions[ctx.lang]
    n = lambda j: f"{j.total}/35" if j else esc(t["not_yet"])
    return f"""<details class="score-detail" id="{p.slug}"{" open" if is_open else ""}>
<summary><span class="sd-title">{esc(v.title)}</span> <span class="verdict">{esc(verdict)}</span>
<span class="sd-totals">{esc(t["role_precision"])} {n(pr)} · {esc(t["role_recall"])} {n(rc)}</span></summary>
<p class="sd-link"><a href="{p.path(ctx.lang)}">{esc(v.title)}</a></p>
<p class="reasons-note">{esc(t["reasons_note"])}</p>
<div class="table-wrap"><table class="scores-table reasons-table">
<thead><tr><th></th><th class="num" colspan="2">{critic_head(ctx, "precision")}</th>
<th class="num" colspan="2">{critic_head(ctx, "recall")}</th></tr></thead>
<tbody>{rows}</tbody></table></div>
{totals}
{record}
</details>"""


def critic_head(ctx: Ctx, role: str) -> str:
    """A column head: the critic's portrait and name, linked to his page."""
    return f'{scores.avatar(role, 32, labels(ctx))} <a href="{team_href(ctx, role)}">{esc(ctx.t["role_" + role])}</a>'


def pr_card(ctx: Ctx, role: str) -> str:
    """One referee as a card: portrait, name, the card line, the voice, the bio link."""
    a = AUTHORS[role]
    href = team_href(ctx, role)
    return f"""<div class="pr-card"><a class="portrait-link" href="{href}">{portrait(a, 120)}</a>
<div><h3><a href="{href}">{esc(str(a["name"]))}</a></h3><p class="pr-line">{esc(tr(a["role"], ctx.lang))}</p>
<p class="smallprint">{voice_line(ctx, role)}</p>
<p class="read-on"><a href="{href}">{esc(ctx.t["pr_bio"])}</a></p></div></div>"""


def exchange_html(ctx: Ctx, take: dict[str, object]) -> str:
    """One dated exchange of the two on the whole blog."""
    lines = said_in(take["lines"], ctx.lang, "box.yaml")
    rows = scores.exchange_lines(lines, take["lines"]["en"], labels(ctx), 36)
    dateline = ctx.t["take_dateline"].format(date=take["date"], n=take["articles"])
    return f'<div class="exchange">{rows}</div><p class="dateline">{esc(dateline)}</p>'


def pr_page(ctx: Ctx, posts: list[Post]) -> str:
    """Precision and Recall: the two in their box, what they judge, their take, the concept, every score, the method."""
    t = ctx.t
    table = f"""<div class="table-wrap"><table class="scores-table all-scores">
<thead><tr><th>{esc(t["sc_post"])}</th><th>{esc(t["jd_t_day"])}</th><th>{esc(t["jd_t_now"])}</th></tr></thead>
<tbody>{score_rows(ctx, posts)}</tbody></table></div>"""
    figure = f'<div class="jd-page">{scores.judge_blocks(CARD, judged_articles(ctx, posts), labels(ctx))}</div>'
    method = "".join(
        f"<p>{esc(t[k].format(rubric=CARD.rubric))}</p>" for k in ("sc_method_1", "sc_method_2", "sc_method_3")
    )
    kinds = "".join(f"<li>{esc(t[k])}</li>" for k in ("pr_judge_1", "pr_judge_2", "pr_judge_3"))
    earlier = "".join(exchange_html(ctx, take) for take in dated.newest_first(TAKES[:-1], key=lambda x: x["date"]))
    earlier_html = f"<h2>{esc(t['what_before'])}</h2>{earlier}" if earlier else ""
    inner = f"""<figure class="hero box-hero">{scores.picture_of_the_box("box-photo")}</figure>
<div class="pr-cards">{pr_card(ctx, "precision")}{pr_card(ctx, "recall")}</div>
<p class="team-first"><a href="{prefix(ctx.lang)}/about/#team">{esc(t["team_link"])} →</a></p>
{overview(ctx, posts)}
<h2>{esc(t["sc_over_time"])}</h2>
{figure}
<h2>{esc(t["pr_judge_head"])}</h2>
<ul class="pr-judges">{kinds}</ul>
<h2>{esc(t["pr_take_head"])}</h2>
{exchange_html(ctx, TAKES[-1])}
<div id="concept">{concept(ctx)}</div>
<h2 id="scores">{esc(t["pr_scores_head"])}</h2>
{table}
{"".join(score_detail(ctx, p, i == 0) for i, p in enumerate(posts))}
{earlier_html}
<h2>{esc(t["sc_method"])}</h2>
{method}
<p><a href="{prefix(ctx.lang)}/rubric/">{esc(t["rubric_link"])} →</a></p>
<h2>{esc(t["sc_caveats"])}</h2>
<p>{esc(t["sc_caveat"])}</p>{judges_script()}"""
    return simple_page(ctx, Head(t["pr_title"], t["pr_intro"], "/precision-and-recall/"), t["pr_intro"], inner, sub=t["pr_sub"])


ROLLING = (
    ("letters", "letters", "letters_intro", "letters_empty"),
    ("corrections", "corrections", "corrections_intro", "corrections_empty"),
)


def not_found(ctx: Ctx) -> str:
    """The 404 page; root-absolute links so it works at any depth."""
    body = f"""{masthead(ctx, "/", home=False)}
<main id="main">
<article class="post">
  <header class="post-head">
    <h1 class="post-title">{esc(ctx.t["nf_title"])}</h1>
    <p class="post-meta"><span class="meta">{esc(ctx.t["nf_meta"])}</span></p>
  </header>
  <div class="post-body"><p>{esc(ctx.t["nf_body"])}</p></div>
  <p class="back"><a href="/">{esc(ctx.t["all_posts"])}</a></p>
</article>
</main>"""
    # The 404 page has no language versions of its own and is not indexed.
    head = Head(ctx.t["nf_title"], ctx.t["nf_description"], "/404.html", robots="noindex", localized=False)
    head.meta = f"{ctx.t['nf_description']} {ctx.t['nf_body']}"
    return page(ctx, head, body)


def stamp(p: Post) -> str:
    """A stable timestamp for the feed; posts of one day are ordered by `order`."""
    return datetime(p.date.year, p.date.month, p.date.day, 8, p.order, tzinfo=UTC).isoformat()


def went_online(p: Post) -> str:
    """The true day a page went public, for search engines: an essay stands under its address before its planned day."""
    return f"{essay.online(p).isoformat()}T{stamp(p).partition('T')[2]}"


def feed(ctx: Ctx, posts: list[Post]) -> str:
    """The Atom feed of one language, with each post's full text and its tags as categories."""
    pre = prefix(ctx.lang)
    updated = max(modified(p) or stamp(p) for p in posts) if posts else datetime.now(UTC).isoformat()
    entries = []
    for p in posts:
        v = p.versions[ctx.lang]
        cats = "".join(
            f'\n    <category term="{s}" scheme="{SITE}{pre}/tags/" label="{esc(ctx.tags[s].name(ctx.lang))}"/>'
            for s in p.tags
        )
        entries.append(f"""  <entry>
    <title>{esc(v.title)}</title>
    <link href="{SITE}{p.path(ctx.lang)}"/>
    <id>{SITE}{p.path(ctx.lang)}</id>
    <published>{stamp(p)}</published>
    <updated>{modified(p) or stamp(p)}</updated>
    <author><name>{esc(v.author)}</name></author>{cats}
    <summary>{esc(v.description)}</summary>
    <content type="html">{esc(absolute(v.body, SITE + p.path(ctx.lang)))}</content>
  </entry>
""")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="{HTML_LANG[ctx.lang]}">
  <title>{TITLE}</title>
  <subtitle>{esc(ctx.t["tagline"])}</subtitle>
  <link href="{SITE}{pre}/"/>
  <link rel="self" href="{SITE}{pre}/feed.xml"/>
  <id>{SITE}{pre}/</id>
  <updated>{updated}</updated>
  <author><name>The Heinzels</name></author>
{"".join(entries)}</feed>
"""


def absolute(body: str, url: str) -> str:
    """A post's HTML with every link absolute, for feed readers: #notes to the post, /paths to the site."""
    body = re.sub(r'(href|src)="#', rf'\1="{url}#', body)
    return re.sub(r'(href|src)="/(?!/)', rf'\1="{SITE}/', body)


def git_date(*patterns: str) -> str:
    """The day the newest of these source files last changed: today when one has uncommitted changes."""
    git = shutil.which("git")
    if not git:
        return ""

    def ask(*args: str) -> str:
        # git itself, found on PATH, with fixed arguments and this repository's own paths.
        out = subprocess.run([git, *args, "--", *patterns], cwd=ROOT, capture_output=True, text=True, check=False)  # noqa: S603
        return out.stdout.strip()

    if ask("status", "--porcelain"):
        return date.today().isoformat()  # noqa: DTZ011 - the local day of the edit
    return ask("log", "-1", "--format=%cs")


def sitemap(rests: list[tuple[str, str]]) -> str:
    """The sitemap: every indexable page in every language, its last change and its language versions."""
    urls = []
    for rest, lastmod in rests:
        if not lastmod:
            fail("sitemap.xml", f"no date of last change for {rest}")
        alts = "".join(
            f'\n    <xhtml:link rel="alternate" hreflang="{HTML_LANG[lang]}" href="{SITE}{prefix(lang)}{rest}"/>'
            for lang in LIVE
        )
        alts += f'\n    <xhtml:link rel="alternate" hreflang="x-default" href="{SITE}{rest}"/>'
        mod = f"<lastmod>{lastmod}</lastmod>"
        urls.extend(f"  <url><loc>{SITE}{prefix(lang)}{rest}</loc>{mod}{alts}\n  </url>" for lang in LIVE)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )


CHARACTER_IMG = re.compile(
    r'<img src="/images/(?:authors/([a-z-]+)|(crab|precision|recall)-240)\.jpg"|<svg class="(cp)" viewBox'
)


def check_avatars(rel: str, text: str) -> None:
    """Fail when a character's portrait is rendered without a link, except on that character's own page.

    A portrait that is itself a control counts as well: the reader's face inside a play button (a link cannot sit
    in a button).
    """
    depth, pos = 0, 0
    for m in re.finditer(r"<a[\s>]|</a>|<button[\s>]|</button>|" + CHARACTER_IMG.pattern, text):
        token = m.group(0)
        if token.startswith(("</a", "</button")):
            depth -= 1
        elif token.startswith(("<a", "<button")):
            depth += 1
        elif depth <= 0:
            slug = m.group(1) or {"crab": "the-crab", "cp": "checkpoint"}.get(m.group(2) or m.group(3), m.group(2))
            if f"/team/{slug}/" not in rel:
                fail(rel, f"the portrait of {slug} is not a link (near character {m.start() - pos})")


def redirect(rel: str, to: str, ctx: Ctx) -> None:
    """A stub at an old address that sends the reader to the new one, in the language of the page it stood for."""
    write(
        rel,
        f"""<!doctype html>
<html lang="{HTML_LANG[ctx.lang]}"><head><meta charset="utf-8"><title>{esc(ctx.t["moved_title"])}</title>
<script>location.replace({json.dumps(to.split("#")[0])} + (location.hash || {json.dumps("#" + to.split("#")[1] if "#" in to else "")}))</script>
<meta http-equiv="refresh" content="0; url={to}"><link rel="canonical" href="{SITE}{to}">
<meta name="robots" content="noindex"></head>
<body><p>{esc(ctx.t["moved"])} <a href="{to}">{to}</a></p></body></html>
""",
    )


SEEN: list[seo.Seen] = []  # every page written, as the head checks read it


NOT_WORDS = re.compile(r"(<(script|style|svg|code|pre)\b[\s\S]*?</\2>|<[^>]+>)")


def french_spaces(page: str) -> str:
    """French typography: no line may break before : ; ! ? %, inside \u00ab \u00bb or within a number.

    Writers type an ordinary space; the page gets the narrow or the wide no-break space French uses there. Tags,
    scripts, drawings and code stay as they are.
    """

    def fix(words: str) -> str:
        words = re.sub(r"\u00ab\s+", "\u00ab\u202f", words)
        words = re.sub(r"\s+\u00bb", "\u202f\u00bb", words)
        words = re.sub(r"[ \u00a0\n]+(?=[:;!?](?:[\s\u00bb)\]]|$))", "\u00a0", words)
        words = re.sub(r"(?<=\d)\s(?=[%$\u20ac])", "\u00a0", words)
        return re.sub(r"(?<=\d)[ \u00a0](?=\d{3}(?!\d))", "\u202f", words)

    out, at = [], 0
    for tag in NOT_WORDS.finditer(page):
        out += [fix(page[at : tag.start()]), tag.group(0)]
        at = tag.end()
    return "".join(out) + fix(page[at:])


def write(rel: str, text: str) -> None:
    """Write one generated file and mark each new directory on its way as built, so the next build can clear it."""
    if rel.startswith("/fr/") and rel.endswith(".html"):
        text = french_spaces(text)
    if rel.endswith(".html") and 'http-equiv="refresh"' not in text:
        lang = next((x for x in LIVE if x != "en" and rel.startswith(f"/{x}/")), "en")
        home = rel == f"{prefix(lang)}/index.html"
        SEEN.append(seo.check_page(rel, text, HTML_LANG[lang], seo.Target(SITE, fail), home=home))
        seo.check_identity(rel, text, TITLE, fail)
    if rel.endswith(".html"):
        check_avatars(rel, text)
        wrong = dated.ascending(text)
        if wrong:
            fail(rel, f"a dated list runs oldest first ({wrong[0]} before {wrong[1]}); sort it with dated.newest_first")
        text = signs.as_text(text)  # the very last step: nothing after it reads the words
    path = ROOT / rel.lstrip("/")
    path.parent.mkdir(parents=True, exist_ok=True)
    d = path.parent
    while d != ROOT:
        (d / MARKER).write_text("built by build.py\n")
        d = d.parent
    path.write_text(text, encoding="utf-8")


def clear() -> None:
    """Remove every directory an earlier build made (and the first iteration's `.post` directories)."""
    for d in ROOT.iterdir():
        if d.is_dir() and ((d / MARKER).exists() or (d / ".post").exists()):
            shutil.rmtree(d)


def write_doom_data() -> None:
    """p-doom.json, and a note at the old p-broom.json address."""
    data = [
        {
            "date": e["date"],
            "p_doom": round(doom.value(e), 4),
            "worried": doom.ratio(e)[0],
            "sorted": doom.ratio(e)[1],
            "headlines": [{k: x[k] for k in ("source", "date", "headline", "url", "verdict")} for x in e["entries"]],
        }
        for e in sorted(WOS, key=lambda e: e["date"])
    ]
    note = "p(doom) = worried / sorted; the share of the day's headlines the crab filed under worry."
    payload = {"licence": "CC BY 4.0", "definition": note, "editions": data}
    write("/p-doom.json", json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
    moved = {"moved_to": f"{SITE}/p-doom.json", "note": "p(broom) is now p(doom), inverted: worried / sorted."}
    write("/p-broom.json", json.dumps(moved, indent=1) + "\n")


def write_tag_pages(ctx: Ctx, vocabulary: dict[str, Tag], posts: list[Post]) -> None:
    """Every tag's page, and its page on the timeline when events carry it."""
    pre = prefix(ctx.lang)
    for tag in vocabulary.values():
        write(f"{pre}/tags/{tag.slug}/index.html", tag_page(ctx, tag, posts))
        if timeline.tag_count(TIMELINE, tag.slug):
            write(f"{pre}/timeline/tag/{tag.slug}/index.html", timeline_tag_page(ctx, tag))


MOVED = (
    ("/scorecard/", "/precision-and-recall/"),
    ("/the-box/", "/precision-and-recall/"),
    ("/p-broom/", "/p-doom/"),
    ("/authors/", "/about/#team"),
    *((f"/authors/{slug}/", f"/team/{slug}/") for slug in ("token", "epoch", "backprop", "bit", "latent-heinzels")),
    ("/authors/the-crab/", "/team/the-crab/"),
)


def sitemap_pages(posts: list[Post], vocabulary: dict[str, Tag]) -> list[tuple[str, str]]:
    """Every indexable page (path without the language prefix) and the day it last changed.

    The day comes from the data a page shows (posts, corrections, editions, judgings, the evening scan) or, for a
    page made from a source file, from that file's last commit. A tag with nothing filed under it and the filtered timeline
    pages are `noindex` and left out.
    """

    def newest(*days: str) -> str:
        return max(d for d in days if d)

    post_day = {p.slug: modified(p)[:10] or essay.online(p).isoformat() for p in EVERY}
    posts_day = newest(*(post_day[p.slug] for p in posts))
    corrected = newest(*(c["date"] for c in CORRECTIONS)) if CORRECTIONS else ""
    edition = newest(*(e["date"] for e in WOS)) if WOS else ""
    scanned = TIMELINE_META["last_scanned"]
    judged = newest(*(j.date for j in CARD.judgings), *(c["date"] for c in CONCEPT), *(x["date"] for x in TAKES))
    chrome = git_date("i18n.json")
    team = newest(git_date("authors.yaml"), chrome)

    def by(slug: str) -> str:
        slugs = {slug, *AUTHORS[slug].get("members", [])}
        mine = [post_day[p.slug] for p in posts if p.author_slug in slugs]
        band = AUTHORS["latent-heinzels"].get("members", [])
        mine += [post_day[p.slug] for p in posts if p.author_slug == "latent-heinzels" and slug in band]
        extra = {"desk": edition, "referee": judged}.get(str(AUTHORS[slug]["group"]), "")
        return newest(team, extra, *mine)

    rests = [
        (
            "/",
            newest(
                posts_day, corrected, edition, scanned, judged, chrome, *(s.day.isoformat() for s in stamps().values())
            ),
        ),
        ("/tags/", newest(posts_day, git_date("tags.yaml"), chrome)),
        ("/about/", newest(git_date("pages/about.md", "pages/*/about.md"), chrome)),
        ("/rubric/", newest(git_date("rubric.md", "pages/*/rubric.md"), chrome)),
        ("/precision-and-recall/", newest(judged, posts_day, chrome)),
        ("/letters/", chrome),
        ("/corrections/", newest(corrected, chrome)),
        ("/worry-or-sweep/", newest(edition, chrome)),
        ("/sources/", newest(*(s["verified"] for s in SOURCES), git_date("data/newsletters.yaml"), chrome)),
        ("/the-meter/", newest(*(e.date.isoformat() for e in USAGE), git_date("meter.py"), chrome)),
        ("/p-doom/", newest(edition, chrome)),
        ("/listen/", newest(edition, chrome)),
        ("/privacy/", git_date("pages/legal/privacy.html", "pages/legal/*/privacy.html")),
        ("/imprint/", git_date("pages/legal/imprint.html", "pages/legal/*/imprint.html")),
        ("/timeline/", newest(scanned, chrome)),
    ]
    rests += [(f"/{p.slug}/", post_day[p.slug]) for p in EVERY]
    if essays := [post_day[p.slug] for p in EVERY if essay.of(p.slug)]:
        rests.append(("/essays/", newest(*essays, chrome)))
    if shop.is_open():
        rests += shop.rests(newest(git_date("data/shop.json"), chrome))
    for slug in vocabulary:
        tagged = [post_day[p.slug] for p in posts if slug in p.tags]
        tagged += [e.date.isoformat() for e in TIMELINE.events if slug in e.tags]
        tagged += [day for day, _ in headlines_tagged(slug)]
        tagged += [git_date("data/shop.json")] if products_tagged(slug) else []
        if tagged:
            rests.append((f"/tags/{slug}/", newest(*tagged, git_date("tags.yaml"))))
    rests += [(f"/team/{a}/", by(a)) for a in AUTHORS]
    rests.append((f"/team/{OWNER['slug']}/", newest(team, git_date("owner.json"))))
    rests += series.rests()
    return rests


def icon_sizes(data: bytes) -> tuple[int, ...]:
    """The pixel sizes in a PNG (from its header) or an ICO (from its directory; 0 means 256)."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return (int.from_bytes(data[16:20], "big"),) if data[16:20] == data[20:24] else (-1,)
    if data[:4] == b"\x00\x00\x01\x00":
        count = int.from_bytes(data[4:6], "little")
        return tuple(sorted(data[6 + 16 * i] or 256 for i in range(count)))
    return ()


def check_icons() -> None:
    """Every icon exists, is square, has its declared size and is newer than its master; masters are paths, no text."""
    remake = "run: uv run --with pillow python tools/make_icons.py"
    for master in sorted({m for _, m in ICONS.values()}):
        svg = (ROOT / master).read_text(encoding="utf-8")
        if "<text" in svg or 'id="mark"' not in svg or 'id="tile"' not in svg:
            fail(master, 'the H must be drawn as paths (id="mark") on a tile (id="tile"), with no <text> and no font')
    for name, (sizes, master) in ICONS.items():
        path = ROOT / name
        if not path.is_file():
            fail(name, f"missing; {remake}")
        if icon_sizes(path.read_bytes()) != sizes:
            fail(name, f"has sizes {icon_sizes(path.read_bytes())}, expected {sizes}; {remake}")
        if git_date(master) > git_date(name):
            fail(name, f"is older than its master {master}; {remake}")


def write_manifest() -> None:
    """site.webmanifest: the name, the icons and the paper colours, for a reader who adds the site to a home screen."""
    check_icons()
    manifest = {
        "name": TITLE,
        "short_name": TITLE,
        "start_url": "/",
        "scope": "/",
        "display": "browser",
        "theme_color": PAPER["light"],
        "background_color": PAPER["light"],
        "icons": [
            *(
                {
                    "src": f"/images/icon-{s}.png?v={file_version(f'images/icon-{s}.png')}",
                    "sizes": f"{s}x{s}",
                    "type": "image/png",
                    "purpose": "any",
                }
                for s in (192, 512)
            ),
            {
                "src": f"/images/icon-512-maskable.png?v={file_version('images/icon-512-maskable.png')}",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    for key in ("name", "short_name"):
        seo.check_named("site.webmanifest", str(manifest[key]), TITLE, fail)
    write("/site.webmanifest", json.dumps(manifest, indent=1) + "\n")


def finish(rests: list[tuple[str, str]]) -> None:
    """The sitemap and manifest, then the checks that need every page: translations, uniqueness, sitemap, feeds."""
    translated.STORE.check(english_only())
    write("/sitemap.xml", sitemap(rests))
    write_manifest()
    seo.check_unique(SEEN, fail)
    seo.check_sitemap((ROOT / "sitemap.xml").read_text(encoding="utf-8"), SEEN, len(LIVE), fail)
    for lang in LIVE:
        rel = f"{prefix(lang)}/feed.xml"
        seo.check_feed(rel, (ROOT / rel.lstrip("/")).read_text(encoding="utf-8"), SITE, fail)
        feed_title = re.search(r"<title>(.*?)</title>", (ROOT / rel.lstrip("/")).read_text(encoding="utf-8"))
        seo.check_named(rel, feed_title.group(1) if feed_title else "", TITLE, fail)


def main() -> None:
    """Build every page in every language."""
    vocabulary = load_tags()
    chrome = load_chrome()
    EVERY.extend(load_posts(vocabulary, chrome))
    essay.check({p.slug for p in EVERY})
    clip.check({p.slug for p in EVERY}, set(vocabulary))
    posts = essay.posts_of(EVERY)
    PUBLISHED.extend(posts)
    link_timeline(posts)
    clear()
    shorts = series.load(series.DATA, drafts=False).series if series.DATA.is_file() else []
    shop.check({f"{s.slug}/{i.n}" for s in shorts for i in s.items}, {p.slug for p in EVERY})
    shop.copy_media(sys.modules[__name__])
    rests = sitemap_pages(posts, vocabulary)
    for lang in LIVE:
        ctx = Ctx(lang=lang, t=chrome[lang], tags=vocabulary)
        pre = prefix(lang)
        write(f"{pre}/index.html", index_page(ctx, posts))
        for p in EVERY:
            write(f"{pre}/{p.slug}/index.html", post_page(ctx, p, posts))
        if inner := essay.overview(EVERY, ctx.t, lang, long_date, square):
            write(f"{pre}/essays/index.html", simple_page(ctx, Head(ctx.t["es_title"], ctx.t["es_intro"], "/essays/"), ctx.t["es_intro"], inner + essay.due_script(file_version)))
        write(f"{pre}/tags/index.html", tag_index(ctx, posts))
        write(f"{pre}/about/index.html", about_page(ctx))
        write(f"{pre}/rubric/index.html", rubric_page(ctx))
        write(f"{pre}/precision-and-recall/index.html", pr_page(ctx, posts))
        link_timeline(posts, lang)
        write(f"{pre}/timeline/index.html", timeline_page(ctx))
        for key, path, intro, empty in ROLLING:
            inner = f'<p class="empty">{esc(ctx.t[empty])}</p>'
            if path == "corrections":
                inner = correction_items(ctx)
            if path == "letters":
                inner = f'<p class="empty">{linkify(ctx, ctx.t["letters_empty"])}</p>'
            head = Head(ctx.t[key], ctx.t[intro], f"/{path}/")
            write(f"{pre}/{path}/index.html", simple_page(ctx, head, ctx.t[intro], inner))
        write(f"{pre}/worry-or-sweep/index.html", wos_page(ctx))
        write(f"{pre}/listen/index.html", listen_page(ctx))
        write(f"{pre}/sources/index.html", sources_page(ctx))
        write(f"{pre}/the-meter/index.html", meter_page(ctx, posts))
        write(f"{pre}/p-doom/index.html", doom_page(ctx))
        redirect(f"{pre}/team/index.html", f"{pre}/about/#team", ctx)
        for a in AUTHORS.values():
            write(f"{pre}/team/{a['slug']}/index.html", author_page(ctx, a, posts))
        write(f"{pre}/team/{OWNER['slug']}/index.html", owner_page(ctx))
        for old, new in MOVED:
            redirect(f"{pre}{old}index.html", f"{pre}{new}", ctx)
        for name in ("privacy", "imprint"):
            write(f"{pre}/{name}/index.html", legal_page(ctx, name))
        write_tag_pages(ctx, vocabulary, posts)
        shop.write_pages(sys.modules[__name__], ctx)
        write(f"{pre}/feed.xml", feed(ctx, posts))
    link_timeline(posts)
    write("/clips.json", clip.listing(EVERY))
    write("/timeline.json", timeline.as_json(TIMELINE, SITE))
    write("/stats-keys.json", json.dumps([f"post/{p.slug}" for p in EVERY]) + "\n")  # what stats may count
    write("/updated.json", updated.as_json(stamps(), SITE))
    write("/usage.json", meter.as_json(USAGE, SITE))
    write("/404.html", not_found(Ctx(lang="en", t=chrome["en"], tags=vocabulary)))
    series.build(sys.modules[__name__], Ctx(lang="en", t=chrome["en"], tags=vocabulary))  # nothing without data/series.json
    finish(rests)
    write_doom_data()
    write("/robots.txt", f"User-agent: *\nContent-Signal: search=yes, ai-input=yes, ai-train=yes\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
    write("/CNAME", "hard-felt.com\n")
    write("/.nojekyll", "")
    if unnamed := check_privacy.problems(ROOT):
        fail("pages/legal/", "the privacy notice: " + "; ".join(unnamed))
    used = sorted({t for p in EVERY for t in p.tags})
    waiting = len(EVERY) - len(posts)
    sys.stdout.write(
        f"built {len(posts)} posts{f' and {waiting} essays to come' if waiting else ''} in {len(LIVE)} languages: {', '.join(p.slug for p in posts)}; "
        f"{len(vocabulary)} tags, {len(used)} in use\n"
    )


if __name__ == "__main__":
    main()
