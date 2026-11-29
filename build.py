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
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import NoReturn

import markdown

ROOT = Path(__file__).resolve().parent
POSTS = ROOT / "posts"
SITE = "https://hard-felt.heinzel.team"
TITLE = "Hard Felt"
BAND = "https://latent-heinzels.heinzel.team"
SOFTWARE = "https://heinzel.team"
LANGS = ("en", "de", "fr", "zh")
HTML_LANG = {"en": "en", "de": "de", "fr": "fr", "zh": "zh-Hans"}
OG_LOCALE = {"en": "en_US", "de": "de_DE", "fr": "fr_FR", "zh": "zh_CN"}
SWITCH = {"en": "EN", "de": "DE", "fr": "FR", "zh": "中文"}
# The languages built and published now; the others are built once their texts are final.
LIVE = ("en",)
REQUIRED = frozenset({"title", "description", "date", "author", "byline", "tags"})
RESERVED = frozenset({*LANGS, "tags", "posts", "pages", "parts", "images", "about", "rubric", "scorecard", "feed.xml"})
MAX_TAGS = 3
QUOTED_MIN = 2
DASH = "\N{EN DASH}"
MARKER = ".built"
MONTHS = {
    "en": "January February March April May June July August September October November December",
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
}

CSP = (
    "default-src 'none'; style-src 'self'; img-src 'self'; media-src 'self'; base-uri 'none'; "
    "form-action 'none'; upgrade-insecure-requests"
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


@dataclass
class Post:
    """One post: shared facts and its four language versions."""

    slug: str
    date: date
    order: int
    tags: list[str]
    mark: str
    issue: int
    versions: dict[str, Version] = field(default_factory=dict)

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
        key, _, value = line.partition(":")
        value = value.strip()
        if len(value) >= QUOTED_MIN and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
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
        issue=int(meta.get("issue", "1")),
    )
    if post.mark not in MARKS:
        fail(where, f"mark {post.mark!r}; known marks: {', '.join(MARKS)}")
    post.versions["en"] = version("en", meta, body, chrome)
    for lang in LIVE[1:]:
        post.versions[lang] = version(lang, *translation(post, path, lang, vocabulary), chrome)
    return post


def load_posts(vocabulary: dict[str, Tag], chrome: dict[str, dict[str, str]]) -> list[Post]:
    """Every post in every language, newest first."""
    english = sorted(POSTS.glob("*.md"))
    stray = {p.name for lang in LIVE[1:] for p in (POSTS / lang).glob("*.md")} - {p.name for p in english}
    if stray:
        fail("posts/", f"translation without an English post: {', '.join(sorted(stray))}")
    posts = [load_post(path, vocabulary, chrome) for path in english]
    return sorted(posts, key=lambda p: (p.date, p.order, p.slug), reverse=True)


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
    )


def source_titles(markdown_list: str) -> list[str]:
    """The link text of each numbered source, for the notes in the margin."""
    return re.findall(r"^- \[([^\]]+)\]", markdown_list, flags=re.MULTILINE)


def cite(match: re.Match[str], sources: list[str]) -> str:
    """A source number in the text: a small linked numeral, and on wide screens a note in the margin."""
    n = int(match.group(1))
    title = sources[n - 1] if 0 < n <= len(sources) else ""
    note = f'<span class="sidenote" aria-hidden="true"><b>{n}</b> {esc(title)}</span>' if title else ""
    return f'<sup class="cite"><a href="#source-{n}">{n}</a></sup>{note}'


def render(source: str, lang: str, sources: list[str]) -> str:
    """Markdown to HTML, with [[n]] turned into numbered source notes."""
    extensions = ["sane_lists"] if lang == "zh" else ["smarty", "sane_lists"]
    if lang == "zh":
        # A line break inside a Chinese paragraph must not become a space.
        source = re.sub(r"(?<=[^\x00-\x7f])\n(?=[^\x00-\x7f\n-])", "", source)
    out = markdown.markdown(source, extensions=extensions, output_format="html")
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


def style_version() -> str:
    """A short hash of the stylesheet, so a changed style is fetched again."""
    return hashlib.sha256((ROOT / "style.css").read_bytes()).hexdigest()[:8]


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
    for lang in LIVE:
        href = f"{prefix(lang)}{rest}" or "/"
        current = ' aria-current="page"' if lang == ctx.lang else ""
        links.append(
            f'<a href="{href}" hreflang="{HTML_LANG[lang]}" lang="{HTML_LANG[lang]}"{current}>{SWITCH[lang]}</a>'
        )
    return f'<nav class="langs" aria-label="{esc(ctx.t["language"])}">{"".join(links)}</nav>'


def masthead(ctx: Ctx, rest: str, *, home: bool) -> str:
    """The masthead: the felt wordmark, on the front page with its tagline, and the language switch."""
    home_href = prefix(ctx.lang) + "/"
    if home:
        title = f'<h1 class="masthead-title">{WORDMARK}</h1>'
        tagline = f'<p class="masthead-tagline">{esc(ctx.t["tagline"])}</p>'
    else:
        title = f'<p class="masthead-title"><a href="{home_href}">{WORDMARK}</a></p>'
        tagline = ""
    kind = "masthead-home" if home else "masthead-inner"
    return f"""<header class="masthead {kind}">
  <div class="masthead-bar">
    <p class="disclosure">{esc(ctx.t["disclosure"])} <a href="{prefix(ctx.lang)}/about/">{esc(ctx.t["about"])}</a></p>
    {switch(ctx, rest)}
  </div>
  {title}
  {tagline}
  <div class="stitch" aria-hidden="true"></div>
</header>"""


@dataclass
class Head:
    """What a page says about itself. `rest` is its path without the language prefix, like / or /tags/music/."""

    title: str
    description: str
    rest: str
    kind: str = "website"


def page(ctx: Ctx, head: Head, body: str) -> str:
    """The shared page shell: head, the given body, the colophon."""
    title, description, rest, kind = head.title, head.description, head.rest, head.kind
    url = SITE + (prefix(ctx.lang) + rest)
    full_title = title if title == TITLE else f"{title} {DASH} {TITLE}"
    alternates = "\n".join(
        f'<link rel="alternate" hreflang="{HTML_LANG[lang]}" href="{SITE}{prefix(lang)}{rest}">' for lang in LIVE
    )
    t = ctx.t
    return f"""<!doctype html>
<html lang="{HTML_LANG[ctx.lang]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#faf8f3" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#161715" media="(prefers-color-scheme: dark)">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(description)}">
<meta property="og:type" content="{kind}">
<meta property="og:site_name" content="{TITLE}">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:locale" content="{OG_LOCALE[ctx.lang]}">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<link rel="canonical" href="{url}">
{alternates}
<link rel="alternate" hreflang="x-default" href="{SITE}{rest}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="alternate" type="application/atom+xml" title="{TITLE}" href="{prefix(ctx.lang)}/feed.xml">
<link rel="stylesheet" href="/style.css?v={style_version()}">
</head>
<body>
{FELT_DEFS}
<a class="skip" href="#main">{esc(t["skip"])}</a>
{body}
<footer class="colophon">
  <div class="colophon-inner">
    <p class="signoff">{esc(t["signoff"])}</p>
    <p>{TITLE}. {esc(t["tagline"])}</p>
    <nav aria-label="{esc(t["elsewhere"])}">
      <a href="{prefix(ctx.lang)}/about/">{esc(t["about"])}</a>
      <a href="{prefix(ctx.lang)}/tags/">{esc(t["tags"])}</a>
      <a href="{prefix(ctx.lang)}/feed.xml">{esc(t["feed"])}</a>
      <a href="{BAND}/">{esc(t["band"])}</a>
      <a href="{SOFTWARE}/">{esc(t["software"])}</a>
      <a href="{BAND}/imprint/">{esc(t["imprint"])}</a>
      <a href="{BAND}/privacy/">{esc(t["privacy"])}</a>
    </nav>
    <p class="fine">{esc(t["made_with"])} {esc(t["fine"])}</p>
    <p class="fine"><a href="{t["licence_link"]}" rel="license noopener">{esc(t["licence"])}</a></p>
  </div>
</footer>
</body>
</html>
"""


def entry(ctx: Ctx, p: Post) -> str:
    """One post in a list: date and tags, title, the author's mark and name, the abstract."""
    v = p.versions[ctx.lang]
    return f"""  <li class="entry">
    <div class="entry-meta">
      <time class="meta" datetime="{p.date.isoformat()}">{long_date(p.date, ctx.lang)}</time>{chips(ctx, p.tags)}
    </div>
    <h2 class="entry-title"><a href="{p.path(ctx.lang)}">{esc(v.title)}</a></h2>
    <p class="entry-author">{marks(p)}<span>{esc(v.author)}</span></p>
    <p class="entry-desc">{esc(v.description)}</p>
    <div class="stitch" aria-hidden="true"></div>
  </li>"""


def index_page(ctx: Ctx, posts: list[Post]) -> str:
    """The front page: the current issue with its posts and standing columns, then the earlier issues."""
    issues = sorted({p.issue for p in posts}, reverse=True)
    current = issues[0] if issues else 1
    now = [p for p in posts if p.issue == current]
    when = max(p.date for p in now) if now else datetime.now(UTC).date()
    items = "\n".join(entry(ctx, p) for p in now)
    earlier = ""
    for n in issues[1:]:
        rows = "".join(
            f'<li><a href="{p.path(ctx.lang)}">{esc(p.versions[ctx.lang].title)}</a></li>'
            for p in posts
            if p.issue == n
        )
        earlier += f'<li><span class="meta">{esc(ctx.t["issue"].replace("{n}", str(n)))}</span><ul>{rows}</ul></li>'
    earlier_html = (
        f'<ol class="earlier">{earlier}</ol>' if earlier else f'<p class="empty">{esc(ctx.t["first_issue"])}</p>'
    )
    body = f"""{masthead(ctx, "/", home=True)}
<main id="main">
<header class="issue-head">
  <p class="issue-number">{esc(ctx.t["issue"].replace("{n}", str(current)))}</p>
  <p class="meta"><time datetime="{when.isoformat()}">{long_date(when, ctx.lang)}</time></p>
</header>
<h2 class="contents-head">{esc(ctx.t["this_issue"])}</h2>
<ol class="entries">
{items}
</ol>
<section class="columns" aria-label="{esc(ctx.t["issue"].replace("{n}", str(current)))}">
  <div class="column">
    <h2 class="frame-head">{esc(ctx.t["corrections"])}</h2><p>{esc(ctx.t["corrections_none"])}</p>
  </div>
  <div class="column"><h2 class="frame-head">{esc(ctx.t["letters"])}</h2><p>{esc(ctx.t["letters_body"])}</p></div>
</section>
<h2 class="contents-head">{esc(ctx.t["earlier_issues"])}</h2>
{earlier_html}
</main>"""
    return page(ctx, Head(TITLE, ctx.t["description"], "/"), body)


def numbered(html_list: str) -> str:
    """The rendered source list as a numbered reference list, each item an anchor for the notes in the text."""
    items = re.findall(r"<li>(.*?)</li>", html_list, flags=re.DOTALL)
    rows = "".join(f'<li id="source-{i}">{item}</li>' for i, item in enumerate(items, 1))
    return f'<ol class="references">{rows}</ol>'


def frame_box(ctx: Ctx, v: Version, key: str, css: str) -> str:
    """One framing section, if the post has it."""
    if key not in v.frame:
        return ""
    return f"""<section class="{css}" aria-label="{esc(ctx.t[key])}">
  <h2 class="frame-head">{esc(ctx.t[key])}</h2>
  {v.frame[key]}
</section>"""


def post_page(ctx: Ctx, p: Post) -> str:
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
    body = f"""{masthead(ctx, rest, home=False)}
<main id="main">
<article class="post">
  <header class="post-head">
    <h1 class="post-title">{esc(v.title)}</h1>
    <p class="byline">{marks(p)}<span class="author">{esc(v.author)}</span></p>
    <p class="affiliation">{esc(v.byline)}</p>
    <p class="post-meta"><time class="meta" datetime="{p.date.isoformat()}">{long_date(p.date, ctx.lang)}</time></p>
    {chips(ctx, p.tags)}
    <p class="standfirst"><span class="abstract-label">{esc(ctx.t["abstract"])}.</span> {esc(v.description)}</p>
    <div class="stitch" aria-hidden="true"></div>
  </header>
  {frame_box(ctx, v, "k_facts", "frame facts")}
  <div class="post-body">
{v.body}
  </div>
  {frame_box(ctx, v, "k_remember", "frame remember")}
  <footer class="endmatter">
    {frame_box(ctx, v, "k_terms", "frame terms")}
    {frame_box(ctx, v, "k_previously", "frame previously")}
    {frame_box(ctx, v, "k_timeline", "frame timeline")}
    {sources}
    {made}
  </footer>
  <p class="back"><a href="{prefix(ctx.lang)}/">{esc(ctx.t["all_posts"])}</a></p>
</article>
</main>"""
    return page(ctx, Head(v.title, v.description, rest, "article"), once(body))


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


def tag_index(ctx: Ctx, posts: list[Post]) -> str:
    """Every tag with its definition, grouped into the world and Heinzel life."""
    groups = []
    for kind in ("world", "life"):
        rows = []
        for tag in (t for t in ctx.tags.values() if t.kind == kind):
            n = sum(tag.slug in p.tags for p in posts)
            text = tag.text[ctx.lang]
            rows.append(f"""    <li class="tag-row">
      <a class="chip" href="{prefix(ctx.lang)}/tags/{tag.slug}/">{esc(text["name"])}</a>
      <span class="tag-count">{count(ctx, n)}</span>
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
    """One tag: its definition, what it is not, and its posts."""
    text = tag.text[ctx.lang]
    tagged = [p for p in posts if tag.slug in p.tags]
    items = "\n".join(entry(ctx, p) for p in tagged)
    listing = f'<ol class="entries">\n{items}\n</ol>' if tagged else f'<p class="empty">{esc(ctx.t["no_posts"])}</p>'
    rest = f"/tags/{tag.slug}/"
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
</main>"""
    return page(ctx, Head(text["name"], text["definition"], rest), body)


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
{render(source, ctx.lang, [])}
  </div>
  <p class="back"><a href="{prefix(ctx.lang)}/">{esc(ctx.t["all_posts"])}</a></p>
</article>
</main>"""
    return page(ctx, Head(meta["title"], meta["description"], "/about/"), body)


def rubric_page(ctx: Ctx) -> str:
    """The rubric the judges score by: rubric.md in English, pages/<lang>/rubric.md for the others."""
    if ctx.lang == "en":
        text = (ROOT / "rubric.md").read_text(encoding="utf-8")
        title, _, source = text.partition("\n")
        title, description = title.lstrip("# ").strip(), ctx.t["rubric"]
    else:
        meta, source = frontmatter(ROOT / "pages" / ctx.lang / "rubric.md")
        title, description = meta["title"], meta["description"]
    body = f"""{masthead(ctx, "/rubric/", home=False)}
<main id="main">
<article class="post">
  <header class="post-head">
    <h1 class="post-title">{esc(title)}</h1>
    <div class="stitch" aria-hidden="true"></div>
  </header>
  <div class="post-body">
{render(source, ctx.lang, [])}
  </div>
</article>
</main>"""
    return page(ctx, Head(title, description, "/rubric/"), body)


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
    html_out = page(ctx, Head(ctx.t["nf_title"], ctx.t["nf_description"], "/404.html"), body)
    # The 404 page has no language versions of its own.
    return re.sub(r'<link rel="alternate" hreflang="[^"]+" href="[^"]+">\n', "", html_out)


def stamp(p: Post) -> str:
    """A stable timestamp for the feed; posts of one day are ordered by `order`."""
    return datetime(p.date.year, p.date.month, p.date.day, 8, p.order, tzinfo=UTC).isoformat()


def feed(ctx: Ctx, posts: list[Post]) -> str:
    """The Atom feed of one language, with each post's full text and its tags as categories."""
    pre = prefix(ctx.lang)
    updated = stamp(posts[0]) if posts else datetime.now(UTC).isoformat()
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
    <updated>{stamp(p)}</updated>
    <author><name>{esc(v.author)}</name></author>{cats}
    <summary>{esc(v.description)}</summary>
    <content type="html">{esc(v.body)}</content>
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


def sitemap(rests: list[tuple[str, str]]) -> str:
    """The sitemap: every page in every language, each listing its language versions."""
    urls = []
    for rest, lastmod in rests:
        alts = "".join(
            f'\n    <xhtml:link rel="alternate" hreflang="{HTML_LANG[lang]}" href="{SITE}{prefix(lang)}{rest}"/>'
            for lang in LIVE
        )
        mod = f"<lastmod>{lastmod}</lastmod>" if lastmod else ""
        urls.extend(f"  <url><loc>{SITE}{prefix(lang)}{rest}</loc>{mod}{alts}\n  </url>" for lang in LIVE)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )


def write(rel: str, text: str) -> None:
    """Write one generated file and mark each new directory on its way as built, so the next build can clear it."""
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


def main() -> None:
    """Build every page in every language."""
    vocabulary = load_tags()
    chrome = load_chrome()
    posts = load_posts(vocabulary, chrome)
    clear()
    rests: list[tuple[str, str]] = [
        ("/", posts[0].date.isoformat() if posts else ""),
        ("/tags/", ""),
        ("/about/", ""),
        ("/rubric/", ""),
    ]
    rests += [(f"/{p.slug}/", p.date.isoformat()) for p in posts]
    rests += [(f"/tags/{t}/", "") for t in vocabulary]
    for lang in LIVE:
        ctx = Ctx(lang=lang, t=chrome[lang], tags=vocabulary)
        pre = prefix(lang)
        write(f"{pre}/index.html", index_page(ctx, posts))
        for p in posts:
            write(f"{pre}/{p.slug}/index.html", post_page(ctx, p))
        write(f"{pre}/tags/index.html", tag_index(ctx, posts))
        write(f"{pre}/about/index.html", about_page(ctx))
        write(f"{pre}/rubric/index.html", rubric_page(ctx))
        for tag in vocabulary.values():
            write(f"{pre}/tags/{tag.slug}/index.html", tag_page(ctx, tag, posts))
        write(f"{pre}/feed.xml", feed(ctx, posts))
    write("/404.html", not_found(Ctx(lang="en", t=chrome["en"], tags=vocabulary)))
    write("/sitemap.xml", sitemap(rests))
    write("/robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
    write("/CNAME", "hard-felt.heinzel.team\n")
    write("/.nojekyll", "")
    used = sorted({t for p in posts for t in p.tags})
    sys.stdout.write(
        f"built {len(posts)} posts in {len(LIVE)} languages: {', '.join(p.slug for p in posts)}; "
        f"{len(vocabulary)} tags, {len(used)} in use\n"
    )


if __name__ == "__main__":
    main()
