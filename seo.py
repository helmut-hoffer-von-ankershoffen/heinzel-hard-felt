"""What every page tells search engines and link previews, and the build checks that keep it right.

The build guarantees, and fails otherwise:

- every page has one <title>, one meta description and one <h1>, and `lang` is the page's language;
- titles and descriptions are unique within a language; a description is 50 to 160 characters wide (a Chinese
  character counts as two, as it takes two columns in a result list); a title is at most 70 wide, the front
  page's (the name and the tagline) at most 130;
- every <img> has alt (empty for decoration), width and height;
- every JSON-LD block parses, has the keys its type needs and only absolute https links;
- the sitemap lists exactly the indexable pages (no `noindex` page, no redirect stub), each with <lastmod> and its
  language versions; the Atom feeds parse and carry ids, updated, authors and only absolute links.
"""

from __future__ import annotations

import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

DESC_MIN = 50
DESC_MAX = 160
TITLE_MAX = 70
HOME_TITLE_MAX = 130
ELLIPSIS = "\N{HORIZONTAL ELLIPSIS}"
CJK_STOP = "\u3002\uff01\uff1f"  # the ideographic full stop, exclamation and question marks
CJK_PAUSE = "\uff0c\uff1b\uff1a"  # the fullwidth comma, semicolon and colon
# A Latin sentence ends at . ! ? followed by a space; a Chinese one at its own stop, with or without a space.
SENTENCE_END = re.compile(rf"(?<=[.!?])\s+|(?<=[{CJK_STOP}])\s*")

# The keys a JSON-LD node of each type must have.
REQUIRED = {
    "WebSite": {"name", "url", "inLanguage", "publisher"},
    "Organization": {"name", "url", "logo"},
    "BlogPosting": {
        "headline",
        "description",
        "image",
        "datePublished",
        "inLanguage",
        "author",
        "publisher",
        "mainEntityOfPage",
        "isAccessibleForFree",
        "license",
    },
    "BreadcrumbList": {"itemListElement"},
    "ListItem": {"position", "name", "item"},
    "ImageObject": {"url", "width", "height"},
    "VideoObject": {"name", "description", "thumbnailUrl", "uploadDate", "contentUrl", "transcript", "inLanguage"},
    "CreativeWork": {"name", "text", "image", "datePublished", "author", "url", "inLanguage"},
    "CreativeWorkSeries": {"name", "description", "url", "inLanguage"},
    "CollectionPage": {"name", "description", "url", "inLanguage"},
    "Thing": {"name", "url", "description"},
}
LINK_KEYS = {"@id", "url", "item", "mainEntityOfPage", "license"}


def width(text: str) -> int:
    """The width of a text in columns: a wide (CJK) character counts as two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def clip(text: str, limit: int = DESC_MAX) -> str:
    """A meta description from a longer text: as many whole sentences as fit, else cut at a word with an ellipsis."""
    text = " ".join(text.split())
    if width(text) <= limit:
        return text
    kept = ""
    for sentence in (s for s in SENTENCE_END.split(text) if s):
        joined = f"{kept} {sentence}".strip() if not re.search(rf"[{CJK_STOP}]$", kept) else kept + sentence
        if width(joined) > limit:
            break
        kept = joined
    if width(kept) >= DESC_MIN:
        return kept
    cut = ""
    for ch in text:
        if width(cut + ch) > limit - 1:
            break
        cut += ch
    if " " in cut and not re.search(r"[　-鿿]", cut[-1]):
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:." + CJK_PAUSE) + ELLIPSIS


# --- Reading a page ------------------------------------------------------------------------------------------------


class _Page(HTMLParser):
    """The parts of a page the checks look at."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.titles: list[str] = []
        self.descriptions: list[str] = []
        self.robots = ""
        self.canonical = ""
        self.h1 = 0
        self.images: list[dict[str, str | None]] = []
        self.jsonld: list[str] = []
        self._in: str = ""
        self._body = False  # an SVG <title> in the body is not the page's title
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang") or ""
        elif tag == "title" and not self._body:
            self._in, self._buf = "title", []
        elif tag == "body":
            self._body = True
        elif tag == "meta" and a.get("name") == "description":
            self.descriptions.append(a.get("content") or "")
        elif tag == "meta" and a.get("name") == "robots":
            self.robots = a.get("content") or ""
        elif tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href") or ""
        elif tag == "h1":
            self.h1 += 1
        elif tag == "img":
            self.images.append(a)
        elif tag == "script" and a.get("type") == "application/ld+json":
            self._in, self._buf = "ld", []

    def handle_data(self, data: str) -> None:
        if self._in:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title" and self._in == "title":
            self.titles.append("".join(self._buf))
            self._in = ""
        elif tag == "script" and self._in == "ld":
            self.jsonld.append("".join(self._buf))
            self._in = ""


@dataclass
class Seen:
    """One page as the checks recorded it."""

    rel: str
    lang: str
    title: str
    description: str
    canonical: str
    indexable: bool


def _nodes(value: object) -> list[dict[str, object]]:
    """Every JSON object inside a JSON-LD value, depth first."""
    found: list[dict[str, object]] = []
    if isinstance(value, dict):
        found.append(value)
        for v in value.values():
            found.extend(_nodes(v))
    elif isinstance(value, list):
        for v in value:
            found.extend(_nodes(v))
    return found


def check_jsonld(rel: str, block: str, site: str, fail: Callable[[str, str], None]) -> list[str]:
    """Parse one JSON-LD block and check its nodes; returns the types found."""
    try:
        data = json.loads(block)
    except json.JSONDecodeError as e:
        fail(rel, f"JSON-LD does not parse: {e}")
        return []
    if not isinstance(data, dict) or data.get("@context") != "https://schema.org":
        fail(rel, "JSON-LD needs @context https://schema.org")
    types = []
    for node in _nodes(data):
        kind = node.get("@type")
        if isinstance(kind, str):
            types.append(kind)
            missing = REQUIRED.get(kind, set()) - node.keys()
            if missing:
                fail(rel, f"JSON-LD {kind} lacks {', '.join(sorted(missing))}")
        for key in LINK_KEYS & node.keys():
            value = node[key]
            if isinstance(value, str) and not value.startswith("https://"):
                fail(rel, f"JSON-LD {key} is not an absolute https link: {value!r}")
        image = node.get("image")
        if isinstance(image, str) and not image.startswith(site):
            fail(rel, f"JSON-LD image is not absolute: {image!r}")
    return types


@dataclass
class Target:
    """Where the checks run: the site's address and how a failure stops the build."""

    site: str
    fail: Callable[[str, str], None]


def _check_head(rel: str, p: _Page, fail: Callable[[str, str], None], *, home: bool) -> tuple[str, str]:
    """One title and one description of the right width."""
    if len(p.titles) != 1 or not p.titles[0].strip():
        fail(rel, f"needs exactly one non-empty <title>, has {len(p.titles)}")
    if len(p.descriptions) != 1:
        fail(rel, f"needs exactly one meta description, has {len(p.descriptions)}")
    title, description = p.titles[0], p.descriptions[0]
    limit = HOME_TITLE_MAX if home else TITLE_MAX
    if width(title) > limit:
        fail(rel, f"title is {width(title)} wide, more than {limit}: {title!r}")
    if not DESC_MIN <= width(description) <= DESC_MAX:
        fail(rel, f"meta description is {width(description)} wide, not {DESC_MIN} to {DESC_MAX}: {description!r}")
    return title, description


def check_page(rel: str, text: str, lang: str, target: Target, *, home: bool) -> Seen:
    """Check one built page and record what it says about itself."""
    fail = target.fail
    p = _Page()
    p.feed(text)
    title, description = _check_head(rel, p, fail, home=home)
    if p.lang != lang:
        fail(rel, f"<html lang> is {p.lang!r}, expected {lang!r}")
    if p.h1 != 1:
        fail(rel, f"needs exactly one <h1>, has {p.h1}")
    for img in p.images:
        missing = [k for k in ("alt", "width", "height") if img.get(k) is None]
        if missing:
            fail(rel, f"<img src={img.get('src')!r}> lacks {', '.join(missing)}")
    for block in p.jsonld:
        check_jsonld(rel, block, target.site, fail)
    if not p.canonical.startswith(target.site):
        fail(rel, f"canonical {p.canonical!r} is not absolute")
    return Seen(rel, lang, title, description, p.canonical, "noindex" not in p.robots)


def check_unique(pages: list[Seen], fail: Callable[[str, str], None]) -> None:
    """Titles and descriptions must differ between the pages of one language."""
    for field in ("title", "description"):
        first: dict[tuple[str, str], str] = {}
        for page in pages:
            key = (page.lang, getattr(page, field))
            if key in first:
                fail(page.rel, f"same {field} as {first[key]}: {key[1]!r}")
            first[key] = page.rel


SM = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
XHTML = "{http://www.w3.org/1999/xhtml}"
ATOM = "{http://www.w3.org/2005/Atom}"


def check_sitemap(xml: str, pages: list[Seen], langs: int, fail: Callable[[str, str], None]) -> None:
    """The sitemap lists exactly the indexable pages, each with a lastmod and every language version."""
    root = ET.fromstring(xml)  # noqa: S314 - our own generated file
    listed = set()
    for url in root.iter(f"{SM}url"):
        loc = url.findtext(f"{SM}loc") or ""
        listed.add(loc)
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", url.findtext(f"{SM}lastmod") or ""):
            fail("sitemap.xml", f"{loc} has no <lastmod>")
        alternates = url.findall(f"{XHTML}link")
        if len(alternates) != langs + 1:  # every language and x-default
            fail("sitemap.xml", f"{loc} lists {len(alternates)} language versions, expected {langs + 1}")
    indexable = {p.canonical for p in pages if p.indexable and not p.rel.endswith("404.html")}
    if listed - indexable:
        fail("sitemap.xml", f"lists pages that are not indexable: {', '.join(sorted(listed - indexable))}")
    if indexable - listed:
        fail("sitemap.xml", f"misses indexable pages: {', '.join(sorted(indexable - listed))}")


def check_feed(rel: str, xml: str, site: str, fail: Callable[[str, str], None]) -> None:
    """Check an Atom feed: it parses and has an id, updated, an author and a self link.

    Every entry has an id, updated, an author, an absolute link and no relative link in its content.
    """
    root = ET.fromstring(xml)  # noqa: S314 - our own generated file
    for key in ("id", "updated", "title"):
        if not (root.findtext(f"{ATOM}{key}") or "").strip():
            fail(rel, f"feed lacks <{key}>")
    if root.find(f"{ATOM}author/{ATOM}name") is None:
        fail(rel, "feed lacks <author>")
    if not any(link.get("rel") == "self" for link in root.findall(f"{ATOM}link")):
        fail(rel, "feed lacks its self link")
    for entry in root.findall(f"{ATOM}entry"):
        ident = entry.findtext(f"{ATOM}id") or ""
        if not ident.startswith(site) or not entry.findtext(f"{ATOM}updated"):
            fail(rel, f"entry {ident!r} lacks an absolute id or updated")
        if entry.find(f"{ATOM}author/{ATOM}name") is None:
            fail(rel, f"entry {ident} lacks an author")
        link = entry.find(f"{ATOM}link")
        if link is None or not (link.get("href") or "").startswith(site):
            fail(rel, f"entry {ident} lacks an absolute link")
        content = entry.findtext(f"{ATOM}content") or ""
        relative = re.search(r'(?:href|src)="(?!https?://|mailto:)([^"]*)"', content)
        if relative:
            fail(rel, f"entry {ident} content has a relative link {relative.group(1)!r}")


def ld_script(data: dict[str, object]) -> str:
    """A JSON-LD block; `<` is escaped so the text cannot end the script element."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{text}</script>'


# --- The publication's own name ----------------------------------------------------------------------------------

BAND_NAME = re.compile(r"latent[\s_-]*heinzels", re.IGNORECASE)
# Where the band is named on purpose in the imprint: its pictures, characters, names and music keep their rights.
BAND_ALLOWED = (
    "the characters, names and music of Latent Heinzels",
    "die Figuren, Namen und die Musik von Latent Heinzels",
    "les personnages, les noms et la musique de Latent Heinzels",
    "以及 Latent Heinzels 的角色、名称和音乐",
)


def _meta(text: str, attr: str, name: str) -> list[str]:
    return re.findall(rf'<meta {attr}="{re.escape(name)}" content="([^"]*)"', text)


def _identity_head(rel: str, text: str, title: str, fail: Callable[[str, str], None]) -> None:
    """The title suffix, og:site_name and the JSON-LD website and publisher carry the site's own name."""
    page_title = re.search(r"<title>(.*?)</title>", text, re.DOTALL)
    if page_title and not (page_title.group(1).endswith(f" {title}") or page_title.group(1).startswith(f"{title} ")):
        fail(rel, f"<title> does not carry the site's name {title!r}")
    for value in _meta(text, "property", "og:site_name") + _meta(text, "name", "application-name"):
        if value != title:
            fail(rel, f"og:site_name or application-name is {value!r}, not {title!r}")
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.DOTALL):
        for node in _nodes(json.loads(block)):
            if node.get("@type") in {"WebSite", "Organization"} and node.get("name") != title:
                fail(rel, f"JSON-LD {node.get('@type')} name is {node.get('name')!r}, not {title!r}")


def check_identity(rel: str, text: str, title: str, fail: Callable[[str, str], None]) -> None:
    """Check that the site's own name is Hard Felt wherever the publication names itself.

    That is the title suffix, og:site_name, the JSON-LD publisher and website, the footer's own lines, the imprint
    and the privacy notice. The band, Latent Heinzels, appears there only in the allowed places: the imprint's
    rights note (BAND_ALLOWED) and the footer's link under "elsewhere".
    """
    _identity_head(rel, text, title, fail)
    footer = re.search(r'<footer class="colophon">(.*?)<div class="elsewhere">', text, re.DOTALL)
    parts = [("the footer's own lines", footer.group(1) if footer else "")]
    if re.search(r"/(imprint|privacy)/index\.html$", rel):
        main = re.search(r'<main id="main">(.*?)</main>', text, re.DOTALL)
        body = main.group(1) if main else ""
        for allowed in BAND_ALLOWED:
            body = body.replace(allowed, "")
        parts.append(("the imprint or privacy notice", body))
    for where, value in parts:
        if BAND_NAME.search(value):
            fail(rel, f"{where} names Latent Heinzels where the publication's own name, {title}, belongs")


def check_named(rel: str, name: str, title: str, fail: Callable[[str, str], None]) -> None:
    """A feed's title or the manifest's name: exactly the site's name."""
    if name != title:
        fail(rel, f"the site's name here is {name!r}, not {title!r}")
