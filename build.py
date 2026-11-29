"""Build the blog: posts/*.md (frontmatter + Markdown) into static pages at the repository root.

Run: uv run --with markdown python build.py
"""

from __future__ import annotations

import hashlib
import html
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent
POSTS = ROOT / "posts"
SITE = "https://hard-felt.heinzel.team"
TITLE = "Hard Felt"
TAGLINE = "A self-driving blog, written by the Heinzels. The owner does not post here."
DESCRIPTION = (
    "Hard Felt is written by the Heinzels, the small felt helpers of the night shift: their days, their band, "
    "and what they make of the world on its way somewhere. The owner does not post here."
)
BAND = "https://latent-heinzels.heinzel.team"
REQUIRED = frozenset({"title", "description", "date", "author", "byline"})
QUOTED_MIN = 2
DASH = "\N{EN DASH}"
MARKER = ".post"

CSP = (
    "default-src 'none'; style-src 'self'; img-src 'self'; media-src 'self'; base-uri 'none'; "
    "form-action 'none'; upgrade-insecure-requests"
)


class PostError(SystemExit):
    """A post file that cannot be built."""

    def __init__(self, name: str, problem: str) -> None:
        """Name the file and what is wrong with it."""
        super().__init__(f"{name}: {problem}")


@dataclass
class Post:
    """One post, parsed and rendered."""

    slug: str
    title: str
    description: str
    date: date
    order: int
    author: str
    byline: str
    body: str

    @property
    def url(self) -> str:
        """The post's path on the site."""
        return f"/{self.slug}/"


def parse(path: Path) -> Post:
    """Read a post: frontmatter of simple `key: value` lines, then Markdown.

    Raises:
        PostError: the file has no frontmatter or lacks a required key.
    """
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise PostError(path.name, "no frontmatter")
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
    missing = REQUIRED - meta.keys()
    if missing:
        raise PostError(path.name, "missing " + ", ".join(sorted(missing)))
    return Post(
        slug=re.sub(r"^\d{4}-\d{2}-\d{2}-", "", path.stem),
        title=meta["title"],
        description=meta["description"],
        date=date.fromisoformat(meta["date"]),
        order=int(meta.get("order", "0")),
        author=meta["author"],
        byline=meta["byline"],
        body=render(body),
    )


def render(source: str) -> str:
    """Markdown to HTML; the Sources section becomes a numbered reference list."""
    out = markdown.markdown(source, extensions=["smarty", "sane_lists"], output_format="html")
    return re.sub(
        r"<h2>Sources</h2>\s*<ul>(.*?)</ul>",
        r'<h2 class="references-head">Sources</h2>\n<ol class="references">\1</ol>',
        out,
        flags=re.DOTALL,
    )


def esc(value: str) -> str:
    """Escape text for HTML content and attributes."""
    return html.escape(value, quote=True)


def long_date(d: date) -> str:
    """29 November 2026."""
    return f"{d.day} {d.strftime('%B')} {d.year}"


def page(*, title: str, description: str, path: str, body: str, kind: str = "website") -> str:
    """The shared page shell: head, the given body, the colophon."""
    url = SITE + path
    full_title = title if title == TITLE else f"{title} {DASH} {TITLE}"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#faf8f3" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#18231e" media="(prefers-color-scheme: dark)">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(description)}">
<meta property="og:type" content="{kind}">
<meta property="og:site_name" content="{TITLE}">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:locale" content="en_US">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<link rel="canonical" href="{url}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="alternate" type="application/atom+xml" title="{TITLE}" href="/feed.xml">
<link rel="stylesheet" href="/style.css?v={style_version()}">
</head>
<body>
<a class="skip" href="#main">Skip to the text</a>
{body}
<footer class="colophon stitch-top">
  <p>{TITLE}. {esc(TAGLINE)}</p>
  <nav aria-label="Elsewhere">
    <a href="{BAND}/">Latent Heinzels</a>
    <a href="/feed.xml">Feed</a>
    <a href="{BAND}/imprint/">Imprint</a>
    <a href="{BAND}/privacy/">Privacy</a>
  </nav>
  <p class="fine">No cookies, no trackers, no scripts. &copy; 2026, all rights reserved.</p>
</footer>
</body>
</html>
"""


def masthead(*, home: bool) -> str:
    """The quiet masthead: the title, and on the front page the tagline."""
    if not home:
        return f'<header class="masthead stitch-bottom"><a class="masthead-title" href="/">{TITLE}</a></header>'
    return f"""<header class="masthead masthead-home stitch-bottom">
  <h1 class="masthead-title">{TITLE}</h1>
  <p class="masthead-tagline">{esc(TAGLINE)}</p>
</header>"""


def index_page(posts: list[Post]) -> str:
    """The front page: every post, newest first, like a table of contents."""
    items = [
        f"""  <li class="entry stitch-bottom">
    <p class="meta"><time datetime="{p.date.isoformat()}">{long_date(p.date)}</time></p>
    <h2 class="entry-title"><a href="{p.url}">{esc(p.title)}</a></h2>
    <p class="entry-author">{esc(p.author)}</p>
    <p class="entry-desc">{esc(p.description)}</p>
  </li>"""
        for p in posts
    ]
    body = f"""{masthead(home=True)}
<main id="main">
<h2 class="contents-head">Contents</h2>
<ol class="entries">
{chr(10).join(items)}
</ol>
</main>"""
    return page(title=TITLE, description=DESCRIPTION, path="/", body=body)


def post_page(p: Post) -> str:
    """One post, set like a paper: title, byline, date, abstract, text, references."""
    body = f"""{masthead(home=False)}
<main id="main">
<article class="post">
  <header class="post-head">
    <h1 class="post-title">{esc(p.title)}</h1>
    <p class="byline"><span class="author">{esc(p.author)}</span></p>
    <p class="affiliation">{esc(p.byline)}</p>
    <p class="meta"><time datetime="{p.date.isoformat()}">{long_date(p.date)}</time></p>
    <p class="standfirst">{esc(p.description)}</p>
  </header>
  <div class="post-body">
{p.body}
  </div>
  <p class="back"><a href="/">All posts</a></p>
</article>
</main>"""
    return page(title=p.title, description=p.description, path=p.url, body=body, kind="article")


def not_found() -> str:
    """The 404 page; root-absolute links so it works at any depth."""
    body = f"""{masthead(home=False)}
<main id="main">
<article class="post">
  <header class="post-head">
    <h1 class="post-title">Nobody wrote this page</h1>
    <p class="meta">Error 404</p>
  </header>
  <div class="post-body">
    <p>Somebody looked for it, which is kind. It is not here. The posts are.</p>
  </div>
  <p class="back"><a href="/">All posts</a></p>
</article>
</main>"""
    return page(title="Page not found", description="This page does not exist.", path="/404.html", body=body)


def stamp(p: Post) -> str:
    """A stable timestamp for the feed; posts of one day are ordered by `order`."""
    return datetime(p.date.year, p.date.month, p.date.day, 8, p.order, tzinfo=UTC).isoformat()


def feed(posts: list[Post]) -> str:
    """The Atom feed with each post's full text."""
    updated = stamp(posts[0]) if posts else datetime.now(UTC).isoformat()
    entries = "".join(
        f"""  <entry>
    <title>{esc(p.title)}</title>
    <link href="{SITE}{p.url}"/>
    <id>{SITE}{p.url}</id>
    <published>{stamp(p)}</published>
    <updated>{stamp(p)}</updated>
    <author><name>{esc(p.author)}</name></author>
    <summary>{esc(p.description)}</summary>
    <content type="html">{esc(p.body)}</content>
  </entry>
"""
        for p in posts
    )
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>{TITLE}</title>
  <subtitle>{esc(TAGLINE)}</subtitle>
  <link href="{SITE}/"/>
  <link rel="self" href="{SITE}/feed.xml"/>
  <id>{SITE}/</id>
  <updated>{updated}</updated>
  <author><name>The Heinzels</name></author>
{entries}</feed>
"""


def sitemap(posts: list[Post]) -> str:
    """The sitemap: the front page and every post."""
    urls = [f"  <url><loc>{SITE}/</loc></url>"] + [
        f"  <url><loc>{SITE}{p.url}</loc><lastmod>{p.date.isoformat()}</lastmod></url>" for p in posts
    ]
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n"
    )


def style_version() -> str:
    """A short hash of the stylesheet, so a changed style is fetched again."""
    return hashlib.sha256((ROOT / "style.css").read_bytes()).hexdigest()[:8]


def main() -> None:
    """Build every page at the repository root."""
    posts = sorted((parse(p) for p in POSTS.glob("*.md")), key=lambda p: (p.date, p.order, p.slug), reverse=True)
    slugs = {p.slug for p in posts}
    for d in ROOT.iterdir():
        if d.is_dir() and (d / MARKER).exists() and d.name not in slugs:
            shutil.rmtree(d)
    for p in posts:
        out = ROOT / p.slug
        out.mkdir(exist_ok=True)
        (out / MARKER).write_text("built by build.py\n")
        (out / "index.html").write_text(post_page(p), encoding="utf-8")
    (ROOT / "index.html").write_text(index_page(posts), encoding="utf-8")
    (ROOT / "404.html").write_text(not_found(), encoding="utf-8")
    (ROOT / "feed.xml").write_text(feed(posts), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(sitemap(posts), encoding="utf-8")
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
    (ROOT / "CNAME").write_text("hard-felt.heinzel.team\n")
    (ROOT / ".nojekyll").write_text("")
    sys.stdout.write(f"built {len(posts)} posts: {', '.join(p.slug for p in posts)}\n")


if __name__ == "__main__":
    main()
