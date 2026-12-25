"""Check that English, German, French and Chinese say and show the same thing, each in its own language.

Run after the build:  python3 tools/check_languages.py  (`--root DIR` for another tree, `--only REGEX` to compare
the structure of some pages only, `--dump PAGE` to see what is compared for one page, like
`--dump de/about/index.html`). Standard library only, no network. It prints each
problem as "file: [class] problem" and exits 1 when there is one.

Sources: `i18n.json` has the same keys in the four languages, none empty, the same placeholders and markup, and no
long sentence left in English; every text that the data files hold per language (`authors.yaml`, `box.yaml`,
`corrections.yaml`, `scorecard.yaml`, `worry-or-sweep.yaml`, `data/timeline-i18n.yaml`, `data/translations.yaml`)
has all four, none empty, in the same shape; every tag in `tags.yaml` has its name and definitions in the four;
every timeline event, outside headline and source note has its translation; `pages/` and `posts/` hold the same
files per language, and a post's translations keep its date, tags, picture, sources, sections and numbers and
translate its quotations.

Built site: the same pages exist under `/`, `/de`, `/fr` and `/zh`; the sitemap, each page's alternates and the
feeds name all four; every post is in every feed; every page carries the navigation that stays at the top
(`.sitebar` with the `.nav-home` mark) with the same items in the same order, and a language switch that marks
its own language.

Structure: each built page is read into a skeleton without its words (elements, classes, ids, roles, `data-*`,
which `aria-*` there are, link targets without the language prefix, pictures, the numbers and dates outside
running text, the shape of the structured data) and the four skeletons of a page must be equal. A date that turns
a paragraph into a list in one language, a missing Listen button, footnote, byline, tag or lead picture, or a link
that leaves the page's language all show up as a difference.

What may differ is in `tools/language_allow.yaml` (JSON), each entry with its reason; an entry that no longer
matches anything is itself a problem, so the list stays short.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import zlib
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import essay  # noqa: E402  (the site's own module, beside build.py)

ROOT = Path(__file__).resolve().parent.parent
ALLOW = Path(__file__).resolve().parent / "language_allow.yaml"
SITE = "https://hard-felt.com"
LANGS = ("en", "de", "fr", "zh")
OTHERS = LANGS[1:]
HTML_LANG = {"en": "en", "de": "de", "fr": "fr", "zh": "zh-Hans"}
NOT_SITE = {".git", "node_modules", "drafts", "posts", "pages", "parts", "infra", "tools", "data", "images", "http:"}
DATA = (
    "authors.yaml",
    "box.yaml",
    "corrections.yaml",
    "scorecard.yaml",
    "sources.yaml",
    "worry-or-sweep.yaml",
    "data/timeline-i18n.yaml",
    "data/translations.yaml",
)
POST_SAME = ("date", "order", "mark", "tags", "events", "hero")
POST_ENGLISH = ("events", "author_slug")  # read from the English post only  # frontmatter a translation must not change
LONG_WORDS, LONG_CHARS = 4, 25  # from here on a text that equals the English is taken for untranslated
VOID = frozenset(["area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"])
URL_ATTRS = frozenset({"href", "src", "action", "poster", "data-src", "data-href", "data-url"})
PRESENCE = frozenset({"title", "placeholder", "aria-label", "aria-description", "aria-roledescription", "label", "data-none", "data-one", "data-many", "data-play", "data-pause", "data-on", "data-off", "data-send", "data-thanks", "data-call", "data-form-strings"})
MAX_VALUE = 80
EN = ["January", "February", "March", "April", "May", "June"]
EN += ["July", "August", "September", "October", "November", "December"]
DE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November"]
FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre"]
MONTHS = {"en": EN, "de": [*DE, "Dezember"], "fr": [*FR, "décembre"]}
SHORT = {
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "de": ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"],
    "fr": ["janv", "févr", "mars", "avr", "mai", "juin", "juil", "août", "sept", "oct", "nov", "déc"],
}
NUMBER = re.compile(r"\d+(?:[.,\u00a0\u202f ]\d{3})*(?:[.,]\d+)?")
PLACEHOLDER = re.compile(r"\{[a-z_]*\}|</?[a-z][a-z0-9]*|href=\"[^\"]*\"")


def share_target(href: str, article: str, lang: str) -> str:
    """A share link as the skeleton keeps it: where it goes and what it carries, not the words. It must carry the
    article's address in the page's own language; one that does not is kept whole, so the languages differ."""
    where, _, query = href.partition("?")
    own = f"{SITE}{'' if lang == 'en' else '/' + lang}/{article}/"
    if own not in unquote(query):
        return href
    return f"{where}?{'&'.join(part.partition('=')[0] for part in query.split('&'))}"


class Problems:
    """What is wrong, each with its file and class."""

    def __init__(self) -> None:
        """Start with nothing wrong."""
        self.lines: list[tuple[str, str, str]] = []

    def add(self, where: str, kind: str, problem: str) -> None:
        """One more problem."""
        self.lines.append((where, kind, problem))

    def kinds(self) -> Counter[str]:
        """How many problems of each class."""
        return Counter(kind for _, kind, _ in self.lines)


class Allow:
    """The differences that are meant, each with a reason; counts what was used."""

    def __init__(self, path: Path, problems: Problems) -> None:
        """Read the file and refuse an entry without a reason."""
        self.where = path.name
        self.raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.used: set[tuple[str, int]] = set()
        for section, entries in self.raw.items():
            if section == "about":
                continue
            for n, entry in enumerate(entries):
                if not str(entry.get("reason", "")).strip():
                    problems.add(f"tools/{self.where}", "allow", f"{section}[{n}] has no reason")

    def entries(self, section: str) -> list[tuple[int, dict[str, object]]]:
        """A section's entries with their positions."""
        return list(enumerate(self.raw.get(section, [])))

    def use(self, section: str, n: int) -> None:
        """Remember that an entry matched something."""
        self.used.add((section, n))

    def values(self, section: str, key: str) -> dict[str, int]:
        """A section's values of one key, each with its position."""
        return {str(e[key]): n for n, e in self.entries(section)}

    def matches(self, section: str, key: str, text: str) -> bool:
        """Whether an entry's pattern matches the text all the way; marks it used."""
        hit = False
        for n, entry in self.entries(section):
            if re.fullmatch(str(entry[key]), text):
                self.use(section, n)
                hit = True
        return hit

    def stale(self, problems: Problems) -> None:
        """An entry that matched nothing is a problem: remove it."""
        for section, entries in self.raw.items():
            if section == "about":
                continue
            for n, entry in enumerate(entries):
                if (section, n) not in self.used:
                    shown = {k: v for k, v in entry.items() if k != "reason"}
                    problems.add(f"tools/{self.where}", "allow", f"{section}[{n}] {shown} matches nothing: remove it")


# --- Sources ---------------------------------------------------------------------------------------------------


def long_sentence(text: str) -> bool:
    """Whether a text is long enough that leaving it in English is a miss, not a name."""
    return len(text) >= LONG_CHARS and len([w for w in text.split() if re.search(r"[A-Za-z]{2,}", w)]) >= LONG_WORDS


def shape(value: object) -> object:
    """A value without its words: the kind, the keys, the lengths."""
    if isinstance(value, dict):
        return {k: shape(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [shape(v) for v in value]
    return type(value).__name__


def empty(value: object) -> bool:
    """Whether a translated value says nothing, anywhere inside."""
    if isinstance(value, dict):
        return not value or any(empty(v) for v in value.values())
    if isinstance(value, list):
        return not value or any(empty(v) for v in value)
    return value is None or not str(value).strip()


def strings(value: object) -> list[str]:
    """Every text inside a value, in order."""
    if isinstance(value, dict):
        return [s for _, v in sorted(value.items()) for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return [value] if isinstance(value, str) else []


def check_four(where: str, field: dict[str, object], problems: Problems, allow: Allow) -> None:
    """One text held per language: all four, none empty, the same shape, translated."""
    missing = [x for x in LANGS if x not in field]
    if missing:
        problems.add(where, "missing-language", f"no {', '.join(missing)}")
        return
    for lang in LANGS:
        if empty(field[lang]):
            problems.add(where, "empty", f"{lang} is empty")
    for lang in OTHERS:
        if shape(field[lang]) != shape(field["en"]):
            problems.add(where, "shape", f"{lang} is not shaped like en (other keys, kinds or lengths)")
            continue
        for en, other in zip(strings(field["en"]), strings(field[lang]), strict=True):
            if en == other and long_sentence(en) and not allow.matches("same_as_english", "where", where):
                problems.add(where, "untranslated", f"{lang} equals the English: {en[:60]!r}")


def walk(where: str, value: object, problems: Problems, allow: Allow) -> None:
    """Find every per-language text in a data file: a mapping with an `en`, or with only language keys."""
    if isinstance(value, dict):
        keys = set(value)
        if "en" in keys or (keys and keys <= set(LANGS)):
            check_four(where, {k: v for k, v in value.items() if k in LANGS}, problems, allow)
            return
        for k, v in value.items():
            walk(f"{where}.{k}", v, problems, allow)
    elif isinstance(value, list):
        for n, v in enumerate(value):
            walk(f"{where}[{n}]", v, problems, allow)


def check_chrome(root: Path, problems: Problems, allow: Allow) -> None:  # noqa: C901
    """i18n.json: the same keys everywhere, none empty, the same placeholders and markup, translated."""
    where = "i18n.json"
    chrome = json.loads((root / where).read_text(encoding="utf-8"))
    for lang in LANGS:
        if lang not in chrome:
            problems.add(where, "missing-language", f"no {lang}")
    have = {lang: chrome.get(lang, {}) for lang in LANGS}
    for key in sorted(set().union(*have.values())):
        missing = [lang for lang in LANGS if key not in have[lang]]
        if missing:
            problems.add(where, "missing-key", f"{key}: not in {', '.join(missing)}")
            continue
        for lang in LANGS:
            if empty(have[lang][key]):
                problems.add(where, "empty", f"{key}: {lang} is empty")
        en = have["en"][key]
        for lang in OTHERS:
            other = have[lang][key]
            if shape(other) != shape(en):
                problems.add(where, "shape", f"{key}: {lang} is not shaped like en")
                continue
            for a, b in zip(strings(en), strings(other), strict=True):
                if sorted(PLACEHOLDER.findall(a)) != sorted(PLACEHOLDER.findall(b)):
                    problems.add(where, "placeholder", f"{key}: {lang} has other placeholders or markup than en")
                if a == b and long_sentence(a) and not allow.matches("same_as_english", "where", f"{where}:{key}"):
                    problems.add(where, "untranslated", f"{key}: {lang} equals the English: {a[:60]!r}")


def tag_blocks(path: Path) -> list[dict[str, str]]:
    """tags.yaml as build.py reads it: one block per "- slug:", then "key: value" lines."""
    blocks: list[dict[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        key, _, value = line.lstrip("- ").partition(":")
        if line.startswith("- "):
            blocks.append({})
        if blocks:
            blocks[-1][key.strip()] = value.strip()
    return blocks


def check_tags(root: Path, problems: Problems) -> None:
    """Every tag has each of its texts in the four languages."""
    for block in tag_blocks(root / "tags.yaml"):
        where = f"tags.yaml:{block.get('slug', '?')}"
        bases = {re.sub(r"_(de|fr|zh)$", "", k) for k in block} - {"slug", "kind"}
        for base in sorted(bases | {"name", "definition"}):
            for lang in LANGS:
                key = base if lang == "en" else f"{base}_{lang}"
                if not block.get(key, "").strip():
                    problems.add(where, "missing-language", f"no {key}")


def check_data(root: Path, problems: Problems, allow: Allow) -> None:
    """The data files: every per-language text complete, every English-only text translated."""
    loaded = {}
    for name in DATA:
        if not (root / name).exists():
            problems.add(name, "missing-file", "the file is gone")
            continue
        loaded[name] = json.loads((root / name).read_text(encoding="utf-8"))
        walk(name, loaded[name], problems, allow)
    events = json.loads((root / "data/timeline.yaml").read_text(encoding="utf-8")).get("events", [])
    translated = loaded.get("data/timeline-i18n.yaml", {})
    for event in events:
        if event["id"] not in translated:
            problems.add("data/timeline-i18n.yaml", "missing-language", f"no translation of the event {event['id']}")
    for extra in sorted(set(translated) - {e["id"] for e in events}):
        problems.add("data/timeline-i18n.yaml", "stray", f"{extra} translates an event that is not on the timeline")
    store = {e.get("en") for e in loaded.get("data/translations.yaml", [])}
    english = [
        ("worry-or-sweep.yaml", x["headline"]) for e in loaded.get("worry-or-sweep.yaml", []) for x in e["entries"]
    ]
    english += [("sources.yaml", s["note"]) for s in loaded.get("sources.yaml", [])]
    for record in [
        *loaded.get("scorecard.yaml", {}).get("records", []),
        *loaded.get("scorecard.yaml", {}).get("concept", []),
    ]:
        english += [
            ("scorecard.yaml", x) for x in [record["one_change"], *(v["reason"] for v in record["scores"].values())]
        ]
    for name, text in english:
        if text and text not in store:
            problems.add(name, "missing-language", f"no entry in data/translations.yaml for {text[:60]!r}")


def frontmatter(path: Path) -> tuple[dict[str, str], str]:
    """A post's or page's head and text."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}, text
    head, _, body = text[4:].partition("\n---\n")
    meta = {}
    for line in head.splitlines():
        key, sep, value = line.partition(":")
        if sep and not line.startswith((" ", "#")):
            meta[key.strip()] = value.split(" #")[0].strip()
    return meta, body


QUOTES_MIN, QUOTES_SHARE = 6, 3  # six quotations and more than a third of them left in English
NUMBERS_LOST = 3  # numbers that a whole section of the English has and the translation does not


def running(text: str) -> str:
    """The words of a post without drawings, addresses, source numbers and markup."""
    text = re.sub(r"<svg.*?</svg>", " ", text, flags=re.DOTALL)
    return re.sub(r"\]\([^)]*\)|\[\[\d+\]\]|<[^>]+>", " ", text)


def quotes_left(english: str, text: str) -> tuple[int, int]:
    """How many of the English post's quotations stand untranslated in a translation, and how many there are.

    The house translates them. On 22 December 2026 two articles carried half of theirs in English in all three
    languages, for readers who came for their own.
    """
    flat = " ".join(running(text).split()).replace("\u2019", "'")
    body = running(english).rpartition("\n## ")[0]  # "How this was made" quotes rules and names
    said = re.findall(r'["\u201c]([^"\u201c\u201d]{12,}?)["\u201d]', " ".join(body.split()).replace("\u2019", "'"))
    quotes = [q.strip(" .,;:") for q in said if len(q.split()) >= LONG_WORDS - 1]
    return sum(q in flat for q in quotes), len(quotes)


def in_thousands(text: str) -> str:
    """Chinese counts in ten thousands: 50万 is 500000, 1.6万 is 16000, 3万8000 is 38000, 2亿 is 200000000."""

    def full(m: re.Match[str]) -> str:
        whole = round(float(m[1].replace(",", "")) * {"万": 10_000, "亿": 100_000_000}[m[2]])
        said = whole + int(m[3] or 0)
        return f"{said} / {said / 1_000_000:g}" if said >= 1_000_000 else str(said)  # the English says "320 million"

    return re.sub(r"(\d[\d,]*(?:\.\d+)?)\s?([万亿])(?:(\d{1,4})(?!\d))?", full, text)


def numbers_lost(english: str, text: str) -> list[tuple[str, list[str]]]:
    """The sections in which a translation lacks numbers of the English: a later change that never reached it.

    Months are left out (a language may write "that day"), and so are a few numbers a language words differently
    (a billion, ten hundred millions): only a section that lacks NUMBERS_LOST or more is named.
    """
    out = []
    pairs = zip(re.split(r"^## ", running(english), flags=re.M), re.split(r"^## ", running(text), flags=re.M), strict=True)
    for mine, theirs in pairs:
        lost = Counter(n for n in numbers(mine) if n[0] != "M") - Counter(numbers(in_thousands(theirs)))
        if lost.total() >= NUMBERS_LOST:
            out.append((theirs.partition("\n")[0].strip() or "the text", sorted(lost.elements())))
    return out


def check_files(root: Path, problems: Problems) -> None:  # noqa: C901, PLR0912
    """pages/ and posts/: the same files per language; a translated post keeps what is not words."""
    english = {p.name for p in (root / "pages").glob("*.md")} | (
        {"rubric.md"} if (root / "rubric.md").exists() else set()
    )
    legal = {p.name for p in (root / "pages/legal").glob("*.html")}
    posts = {p.name for p in (root / "posts").glob("*.md")}
    for lang in OTHERS:
        for kind, here, there in (
            (f"pages/{lang}", english, {p.name for p in (root / "pages" / lang).glob("*.md")}),
            (f"pages/legal/{lang}", legal, {p.name for p in (root / "pages/legal" / lang).glob("*.html")}),
            (f"posts/{lang}", posts, {p.name for p in (root / "posts" / lang).glob("*.md")}),
        ):
            for name in sorted(here - there):
                problems.add(f"{kind}/{name}", "missing-file", f"the {lang} version does not exist")
            for name in sorted(there - here):
                problems.add(f"{kind}/{name}", "stray", "no English version")
    for name in sorted(posts):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.md", name):
            problems.add(f"posts/{name}", "name", "not named YYYY-MM-DD-slug.md")
        meta, body = frontmatter(root / "posts" / name)
        for lang in OTHERS:
            path = root / "posts" / lang / name
            if not path.exists():
                continue
            where = f"posts/{lang}/{name}"
            other, text = frontmatter(path)
            if other.get("lang") != lang:
                problems.add(where, "frontmatter", f"needs 'lang: {lang}'")
            # what is not words (events, the author's page) is read from the English post; what is words is translated
            keys = (set(meta) ^ set(other)) - {"lang", *POST_ENGLISH}
            if keys:
                problems.add(where, "frontmatter", f"other keys than the English: {', '.join(sorted(keys))}")
            for key in POST_SAME:
                if key in other and meta.get(key) != other[key]:
                    problems.add(where, "frontmatter", f"{key} is {other[key]!r}, the English says {meta.get(key)!r}")
            for key in sorted(set(other) - set(POST_SAME)):
                if not other[key]:
                    problems.add(where, "empty", f"{key} is empty")
            if sorted(re.findall(r"\[\[\d+\]\]", body)) != sorted(re.findall(r"\[\[\d+\]\]", text)):
                problems.add(where, "sources", "cites other source numbers than the English")
            if len(re.findall(r"^## ", body, re.MULTILINE)) != len(re.findall(r"^## ", text, re.MULTILINE)):
                problems.add(where, "sections", "another number of sections than the English")
                continue
            left, all_quotes = quotes_left(body, text)
            if left >= QUOTES_MIN and left * QUOTES_SHARE > all_quotes:
                problems.add(where, "quotations", f"{left} of {all_quotes} quotations are still in English")
            for section, lost in numbers_lost(body, text):
                problems.add(where, "numbers", f"{section}: the English says {', '.join(lost)}, this version does not")


# --- The built site ----------------------------------------------------------------------------------------------


def split(rel: str) -> tuple[str, str]:
    """A built file's language and its path without the language's directory."""
    first, _, rest = rel.partition("/")
    return (first, rest) if first in OTHERS and rest else ("en", rel)


def built(root: Path) -> dict[str, dict[str, Path]]:
    """Every page and feed of the built site: path without the language, then language, then the file."""
    pages: dict[str, dict[str, Path]] = {}
    for path in sorted([*root.rglob("*.html"), *root.rglob("feed.xml")]):
        rel = path.relative_to(root).as_posix()
        if NOT_SITE & set(rel.split("/")):
            continue
        lang, rest = split(rel)
        pages.setdefault(rest, {})[lang] = path
    return pages


def is_stub(text: str) -> bool:
    """Whether a page only sends the reader on."""
    return 'http-equiv="refresh"' in text


# The Shorts' pictures and films: every language has its own, drawn in its words (series.py, SERIES.md), under
# /shorts/media/ with the language and the content's hash in the name. They compare as one file; `check_shorts`
# makes sure a page shows its own language's.
# A film too large for this repository has the same name in the band's media store (series.STORE).
SHORTS_MEDIA = re.compile(
    r"(?:https://latent-heinzels\.com/media/hard-felt)?/shorts/media/(?:(de|fr|zh)-)?([a-z0-9-]+?)"
    r"(?:-[0-9a-f]{8})?-[0-9a-f]{8}(\.[a-z0-9]+)"
)
# A Short of the band's DJ set links its place there, in the page's own language; the opening essay "Your number" on the page about 2027.
SET_PLACE = re.compile(r"https://latent-heinzels\.com(?:/(de|fr|zh))?/stay-close-until-we-see-the-light/((?:movie/)?(?:\d+/)?|2027/#your-number)")
SHARED = ("/shorts/accents.css", "/shorts/keys.json")  # one file for all languages


def strip_lang(path: str) -> str:
    """A site path without any language prefix."""
    return re.sub(r"^/(?:de|fr|zh)(?=/|$)", "", path) or "/"


OWNER_HOME = "https://helmut.hoffer-von-ankershoffen.me/"


class Urls:
    """Link targets made comparable: the page's own language becomes "~", everything else stays."""

    def __init__(self, localised: set[str]) -> None:
        """`localised` is every first path segment that exists per language (about, feed.xml, ...)."""
        self.localised = localised

    def norm(self, url: str, lang: str, *, any_lang: bool = False) -> str:
        """One target as seen from a page in `lang`; with `any_lang` the language it points to is dropped."""
        if url.startswith(("mailto:?", "sms:?")):  # a share by mail or message, to nobody yet: only words
            return url.partition("?")[0] + "?share"
        if url in {OWNER_HOME + f"{x}/" for x in ("de", "fr", "zh")}:  # his homepage per language is one target (ruling 306)
            return OWNER_HOME
        if (place := SET_PLACE.fullmatch(url)) and (place.group(1) or "en") == lang:
            return f"~set/{place.group(2)}"
        if (film := SHORTS_MEDIA.fullmatch(url)) and url.startswith("https://"):
            return f"~media/{film.group(2)}{film.group(3)}"
        site = url.startswith(SITE) and (len(url) == len(SITE) or url[len(SITE)] in "/#?")
        path = (url[len(SITE) :] or "/") if site else url
        if not path.startswith("/") or path.startswith("//"):
            return url
        mark = "@" if site else ""
        if picture := SHORTS_MEDIA.fullmatch(path.partition("?v=")[0]):  # the epoch after it is the same everywhere
            return f"{mark}~media/{picture.group(2)}{picture.group(3)}"
        if path.startswith(SHARED):
            return f"{mark}~{path}"
        if any_lang:
            return f"{mark}~{strip_lang(path)}"
        first = path.lstrip("/").split("/")[0].split("#")[0].split("?")[0]
        if lang == "en":
            return f"{mark}~{path}" if first in self.localised or first == "" else mark + path
        if first == lang:
            return f"{mark}~{strip_lang(path)}"
        return mark + path


MONTH_NAMES = {name: n for names in (*MONTHS.values(), *SHORT.values()) for n, name in enumerate(names, 1)}
MONTH = "(" + "|".join(sorted(map(re.escape, MONTH_NAMES), key=len, reverse=True)) + ")"
# A month's name counts next to a number only: "May you never run out of yarn" is not a date. Every language's
# names are read on every page, since a source's English title stays English on a German page.
DATED = re.compile(
    rf"(?<=\d[. ]){MONTH}\b|(?<=\d\. ){MONTH}\b|(?<![^\W\d_]){MONTH}(?=\.? \d{{4}})"
    r"|(?<=年)\s?(\d{1,2})\s?月|(\d{1,2})\s?月(?=\s?\d)|\d{1,2}\s?(月)"
)


def numbers(text: str) -> list[str]:
    """The dates and numbers of a text in one notation, sorted: months as M1 to M12, numbers as their digits.

    4.5, 4,5 and 1,234, 1.234, 1 234 differ by language, so only the digits count.
    """
    out = []

    def month(match: re.Match[str]) -> str:
        name, number = match.group(1) or match.group(2) or match.group(3), match.group(4) or match.group(5)
        if name or number:  # a Chinese month alone ("6月", a chart's label) is a name like "June", not a number
            out.append(f"M{MONTH_NAMES[name] if name else int(number)}")
        return " "

    text = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", lambda m: f"{m.group(1)} {int(m.group(2))}月 {m.group(3)}", text)
    text = DATED.sub(month, text)
    out += [str(int(re.sub(r"\D", "", raw))) for raw in NUMBER.findall(text)]
    return sorted(out)


def selects(selector: str, tag: str, classes: set[str]) -> bool:
    """Whether "tag.class", "tag" or ".class" names this element."""
    want_tag, _, want_class = selector.partition(".")
    return (not want_tag or want_tag == tag) and (not want_class or want_class in classes)


class Skeleton(HTMLParser):
    """A page without its words."""

    def __init__(self, lang: str, urls: Urls, allow: Allow, rest: str = "") -> None:
        """Set up for a page in `lang`; `rest` is its path without the language."""
        super().__init__(convert_charrefs=True)
        self.lang, self.urls, self.allow, self.rest = lang, urls, allow, rest
        self.nodes: list[dict[str, object]] = []
        self.stack: list[int] = []
        self.skipping: list[str] = []  # the open elements inside a dropped subtree
        self.ld = False
        self.ignored = allow.values("ignore_classes", "class")
        self.text_attrs = allow.values("text_attributes", "attribute")
        self.text_meta = allow.values("text_meta", "name")

    def attribute(self, tag: str, key: str, value: str, attrs: dict[str, str]) -> str | None:  # noqa: PLR0911, PLR0912, C901
        """One attribute as the skeleton keeps it, or nothing."""
        if key in {"class", "id", "lang", "xml:lang", "style"} or (key == "aria-current" and "hreflang" in attrs):
            return None
        if key == "data-lang" and value == self.lang:
            return None
        if key in self.text_attrs:
            self.allow.use("text_attributes", self.text_attrs[key])
            return f"{key}=*"
        if key == "alt":
            return "alt=*" if value.strip() else "alt="
        if key in PRESENCE:
            return f"{key}=*"
        if key == "content" and tag == "meta":
            name = attrs.get("name") or attrs.get("property") or attrs.get("http-equiv") or attrs.get("itemprop") or ""
            if name in self.text_meta:
                self.allow.use("text_meta", self.text_meta[name])
                return "content=*" if value.strip() else "content="
            if name == "refresh":
                head, _, url = value.partition("url=")
                return f"content={head}url={self.urls.norm(url, self.lang)}"
            return f"content={self.urls.norm(value, self.lang)}"
        if key == "href" and "data-share" in attrs:
            return f"href={share_target(value, attrs.get('data-article') or attrs.get('data-page', ''), self.lang)}"
        if key in URL_ATTRS or (key.startswith("data-") and value.startswith(("/", SITE))):
            return f"{key}={self.urls.norm(value, self.lang, any_lang='hreflang' in attrs)}"
        if key == "srcset":
            return "srcset=" + ",".join(self.urls.norm(p.strip().split(" ")[0], self.lang) for p in value.split(","))
        if key == "hreflang":
            return f"hreflang={value}"
        if value.startswith("{") and value.endswith("}"):
            return f"{key}={{{' '.join(sorted(json.loads(value)))}}}"  # texts for a script: the same keys
        if len(value) > MAX_VALUE:
            return f"{key}=#{zlib.crc32(value.encode()):08x}"
        return f"{key}={value}"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:  # noqa: C901
        """An element opens."""
        if self.skipping:
            if tag not in VOID:
                self.skipping.append(tag)
            return
        have = {k: v or "" for k, v in attrs}
        classes = set(have.get("class", "").split())
        for n, entry in self.allow.entries("drop_subtrees"):
            if self.lang in entry["langs"] and selects(str(entry["selector"]), tag, classes):
                self.allow.use("drop_subtrees", n)
                if self.stack:
                    self.nodes[self.stack[-1]]["emptied"] = True
                if tag not in VOID:
                    self.skipping.append(tag)
                return
        for name in classes & set(self.ignored):
            self.allow.use("ignore_classes", self.ignored[name])
        prose = bool(self.stack and self.nodes[self.stack[-1]]["prose"])
        for n, entry in self.allow.entries("prose"):
            here = re.fullmatch(str(entry.get("page", ".*")), self.rest)
            if here and selects(str(entry["selector"]), tag, classes) and entry.get("without") not in classes:
                self.allow.use("prose", n)
                prose = True
        label = tag + (f"#{have['id']}" if have.get("id") else "")
        label += "".join(f".{c}" for c in sorted(classes - set(self.ignored)))
        kept = [a for a in (self.attribute(tag, k, v, have) for k, v in sorted(have.items())) if a]
        if tag == "html" and have.get("lang") != HTML_LANG[self.lang]:
            kept.append(f"lang={have.get('lang')} (not {HTML_LANG[self.lang]})")
        node = {
            "depth": len(self.stack),
            "tag": tag,
            "classes": classes,
            "attrs": have,
            "label": label + (f" [{' '.join(kept)}]" if kept else ""),
            "tokens": [],
            "text": "",
            "prose": prose,
            "extra": [],
        }
        self.nodes.append(node)
        if tag not in VOID:
            self.stack.append(len(self.nodes) - 1)
        self.ld = tag == "script" and have.get("type") == "application/ld+json"

    def handle_endtag(self, tag: str) -> None:
        """An element closes."""
        if self.skipping:
            if tag in self.skipping:
                while self.skipping.pop() != tag:
                    pass
            return
        self.ld = False
        open_tags = [self.nodes[i]["tag"] for i in self.stack]
        if tag in open_tags:
            while self.nodes[self.stack.pop()]["tag"] != tag:
                pass

    def handle_data(self, data: str) -> None:
        """Text: only whether there is any, and outside running text its dates and numbers."""
        if self.skipping or not self.stack or not data.strip():
            return
        node = self.nodes[self.stack[-1]]
        if self.ld:
            node["extra"] = self.structured(json.loads(data))
            return
        if node["tag"] in {"script", "style"}:
            return
        node["text"] = str(node["text"]) + data
        if not node["prose"]:
            node["tokens"] = sorted([*node["tokens"], *numbers(data)])

    def structured(self, value: object, key: str = "") -> list[str]:
        """Structured data without its words: keys, kinds, lengths, addresses, dates, numbers."""
        if isinstance(value, dict):
            return (
                [f"{key}{{"]
                + [f"  {x}" for k, v in sorted(value.items()) for x in self.structured(v, f"{k}: ")]
                + ["}"]
            )
        if isinstance(value, list):
            return [f"{key}["] + [f"  {x}" for v in value for x in self.structured(v)] + ["]"]
        text = str(value)
        if isinstance(value, str) and key not in {"@type: ", "@context: "}:
            if key.startswith("duration"):  # a translated film ends on its end card: its own length
                text = "length"
            elif text.startswith(("http://", "https://", "/")):
                text = self.urls.norm(text, self.lang, any_lang=True)
            elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}(T[\d:+.Z-]+)?|P[\dTHMSD]+", text):
                text = "text" if text.strip() else "(empty)"
        return [f"{key}{text}"]

    def subtree(self, at: int) -> list[int]:
        """The positions of everything inside one element."""
        inside = []
        for i in range(at + 1, len(self.nodes)):
            if int(self.nodes[i]["depth"]) <= int(self.nodes[at]["depth"]):
                break
            inside.append(i)
        return inside

    def extra_items(self) -> set[int]:
        """The positions of what a translation may carry at the end of a list: its note that it is one."""
        gone: set[int] = set()
        for n, entry in self.allow.entries("extra_last_item"):
            if self.lang not in entry["langs"]:
                continue
            for at, node in enumerate(self.nodes):
                if not selects(str(entry["selector"]), str(node["tag"]), node["classes"]):
                    continue
                items = [i for i in self.subtree(at) if self.nodes[i]["tag"] == entry["item"]]
                top = [i for i in items if self.nodes[i]["depth"] == min(self.nodes[j]["depth"] for j in items)]
                if top:
                    self.allow.use("extra_last_item", n)
                    gone |= {top[-1], *self.subtree(top[-1])}
        return gone

    def lines(self) -> list[str]:
        """The skeleton, one element per line."""
        out = []
        gone = self.extra_items()
        for at, node in enumerate(self.nodes):
            if at in gone:
                continue
            last = at + 1 == len(self.nodes) or int(self.nodes[at + 1]["depth"]) <= int(node["depth"])
            if node.get("emptied") and last and not str(node["text"]).strip():
                continue  # a wrapper that held nothing but a dropped subtree
            pad = "  " * int(node["depth"])
            said = " …" if str(node["text"]).strip() else ""
            found = f" {{{' '.join(node['tokens'])}}}" if node["tokens"] else ""
            out.append(f"{pad}{node['label']}{said}{found}")
            out.extend(f"{pad}  | {x}" for x in node["extra"])
        return out


def skeleton(path: Path, lang: str, urls: Urls, allow: Allow, rest: str = "") -> Skeleton:
    """Read one built page."""
    parser = Skeleton(lang, urls, allow, rest)
    parser.feed(path.read_text(encoding="utf-8"))
    parser.close()
    return parser


COUNTED = (
    "p",
    "ul",
    "ol",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
    "img",
    "a",
    "sup",
    "time",
    "table",
    "figure",
    "button",
    "audio",
)


def counts(lines: list[str]) -> Counter[str]:
    """How many of each element that readers notice."""
    found = Counter()
    for line in lines:
        tag = re.match(r"[a-z0-9]+", line.strip())
        if tag and tag.group(0) in COUNTED:
            found[tag.group(0)] += 1
    return found


def difference(en: list[str], other: list[str], lang: str, limit: int) -> str:
    """How a page's skeleton differs from the English one: the counts that changed and the first places."""
    a, b = counts(en), counts(other)
    changed = [f"{tag} {a[tag]}→{b[tag]}" for tag in COUNTED if a[tag] != b[tag]]
    places = []
    matcher = difflib.SequenceMatcher(None, en, other, autojunk=False)
    opcodes = [op for op in matcher.get_opcodes() if op[0] != "equal"]
    for _, i1, i2, j1, j2 in opcodes[:limit]:
        was = " / ".join(x.strip() for x in en[i1 : min(i2, i1 + 2)]) or "nothing"
        now = " / ".join(x.strip() for x in other[j1 : min(j2, j1 + 2)]) or "nothing"
        places.append(f"line {i1 + 1}: en has «{was[:160]}», {lang} has «{now[:160]}»")
    more = f" (+{len(opcodes) - limit} more places)" if len(opcodes) > limit else ""
    return (f"counts {', '.join(changed)}; " if changed else "") + "; ".join(places) + more


def nav_of(parser: Skeleton, urls: Urls, lang: str) -> tuple[list[str], list[str]]:  # noqa: C901, PLR0912
    """What is wrong with a page's own navigation, and its items (target, current or not, short label or not)."""
    wrong, items = [], []
    nodes = parser.nodes
    bars = [i for i, n in enumerate(nodes) if n["tag"] == "div" and "sitebar" in n["classes"]]
    if len(bars) != 1:
        return [f"{len(bars)} .sitebar rows instead of one: the navigation that stays at the top"], []
    inside = []
    for node in nodes[bars[0] + 1 :]:
        if node["depth"] <= nodes[bars[0]]["depth"]:
            break
        inside.append(node)
    if not any(n["tag"] == "nav" and "sitenav" in n["classes"] for n in inside):
        wrong.append("no nav.sitenav in the .sitebar")
    links = [(i, n) for i, n in enumerate(inside) if n["tag"] == "a"]
    for at, (i, link) in enumerate(links):
        attrs = link["attrs"]
        own = [n for n in inside[i + 1 :] if n["depth"] > link["depth"]][:4]
        if not (str(link["text"]).strip() or any(str(n["text"]).strip() for n in own)):
            wrong.append(f"navigation item {at + 1} has no label")
        items.append(
            f"{urls.norm(attrs.get('href', ''), lang)}"
            f"{' current' if 'aria-current' in attrs else ''}{' short' if attrs.get('data-short') else ''}"
        )
        if at == 0:
            mark = [n for n in own if n["tag"] == "img" and "nav-mark" in n["classes"] and n["attrs"].get("src")]
            if "nav-home" not in link["classes"] or not attrs.get("aria-label", "").strip() or not mark:
                wrong.append(
                    "the first navigation item is not the .nav-home mark (a named link with the .nav-mark picture)"
                )
    if len(links) < 2:  # noqa: PLR2004
        wrong.append("the navigation has fewer than two items")
    switch = [i for i, n in enumerate(nodes) if n["tag"] == "nav" and "langs" in n["classes"]]
    if len(switch) != 1:
        wrong.append(f"{len(switch)} language switches instead of one")
    else:
        choices = []
        for node in nodes[switch[0] + 1 :]:
            if node["depth"] <= nodes[switch[0]]["depth"]:
                break
            if node["tag"] == "a":
                choices.append(node["attrs"])
        if sorted(c.get("hreflang", "") for c in choices) != sorted(HTML_LANG.values()):
            wrong.append("the language switch does not offer exactly en, de, fr and zh-Hans")
        if [c.get("hreflang") for c in choices if "aria-current" in c] != [HTML_LANG[lang]]:
            wrong.append("the language switch does not mark this page's own language")
    return wrong, items


def check_pages(  # noqa: C901, PLR0912
    root: Path, problems: Problems, allow: Allow, limit: int, only: str = ""
) -> dict[str, dict[str, Path]]:
    """The same pages in the four languages, each with the same skeleton and the same navigation."""
    pages = built(root)
    urls = Urls({rest.split("/")[0] for rest, have in pages.items() if set(have) - {"en"}})
    for rest, have in sorted(pages.items()):
        if allow.matches("english_only_pages", "path", rest):
            for lang in sorted(set(have) - {"en"}):
                problems.add(have[lang].relative_to(root).as_posix(), "stray", "listed as English only, yet it exists")
            if "en" in have and not is_stub(have["en"].read_text(encoding="utf-8")):
                wrong, _ = nav_of(skeleton(have["en"], "en", urls, allow), urls, "en")
                for problem in wrong:
                    problems.add(rest, "navigation", problem)
            continue
        missing = [lang for lang in LANGS if lang not in have]
        for lang in missing:
            where = rest if lang == "en" else f"{lang}/{rest}"
            problems.add(where, "missing-page", f"exists in {', '.join(sorted(have))} and not in {lang}")
        if missing or not rest.endswith(".html") or not re.search(only, rest):
            continue
        texts = {lang: have[lang].read_text(encoding="utf-8") for lang in LANGS}
        stubs = {lang for lang in LANGS if is_stub(texts[lang])}
        for lang in LANGS:  # a Short's picture or film is the page's own language's, never another's
            own = None if lang == "en" else lang
            for wrong in sorted({m.group(0) for m in SHORTS_MEDIA.finditer(texts[lang]) if m.group(1) != own}):
                where = have[lang].relative_to(root).as_posix()
                problems.add(where, "untranslated", f"shows {wrong}, not the {lang} picture or film")
        parsers = {lang: skeleton(have[lang], lang, urls, allow, rest) for lang in LANGS}
        lines = {lang: parsers[lang].lines() for lang in LANGS}
        for n, entry in allow.entries("ignore_lines"):
            if re.fullmatch(str(entry["page"]), rest):
                kept = {
                    lang: [x for x in lines[lang] if not re.fullmatch(str(entry["line"]), x.strip())] for lang in LANGS
                }
                if kept != lines:
                    allow.use("ignore_lines", n)
                lines = kept
        navs = {}
        for lang in LANGS:
            where = have[lang].relative_to(root).as_posix()
            if lang in stubs:
                if not stubs >= set(LANGS):
                    problems.add(where, "structure", "a redirect in some languages and a page in others")
                continue
            wrong, navs[lang] = nav_of(parsers[lang], urls, lang)
            for problem in wrong:
                problems.add(where, "navigation", problem)
        for lang in OTHERS:
            where = have[lang].relative_to(root).as_posix()
            if lang in navs and "en" in navs and navs[lang] != navs["en"]:
                problems.add(where, "navigation", f"items {navs[lang]} are not the English page's {navs['en']}")
            if lines[lang] != lines["en"]:
                problems.add(where, "structure", difference(lines["en"], lines[lang], lang, limit))
    return pages


def check_alternates(root: Path, pages: dict[str, dict[str, Path]], problems: Problems) -> None:  # noqa: C901, PLR0912
    """The sitemap and every page's head name the four language versions, and each of them exists."""
    want = [*HTML_LANG.values(), "x-default"]

    def exists(url: str) -> bool:
        path = url[len(SITE) :].split("#", maxsplit=1)[0].lstrip("/")
        return (root / path / "index.html").exists() if path.endswith("/") or not path else (root / path).exists()

    sitemap = (root / "sitemap.xml").read_text(encoding="utf-8")
    listed: dict[str, set[str]] = {}
    for block in re.findall(r"<url>(.*?)</url>", sitemap, re.DOTALL):
        loc = re.search(r"<loc>(.*?)</loc>", block)
        url = loc.group(1) if loc else ""
        lang, rest = split(url[len(SITE) :].lstrip("/") + "index.html")
        listed.setdefault(rest, set()).add(lang)
        found = dict(re.findall(r'hreflang="([^"]+)" href="([^"]+)"', block))
        if sorted(found) != sorted(want):
            problems.add(
                "sitemap.xml", "alternates", f"{url} names {sorted(found)}, not all four languages and x-default"
            )
        for target in [url, *found.values()]:
            if not target.startswith(SITE) or not exists(target):
                problems.add("sitemap.xml", "alternates", f"{url} names {target}, which is not a page of the site")
    for rest, langs in sorted(listed.items()):
        if langs != set(LANGS):
            problems.add("sitemap.xml", "alternates", f"/{rest} is listed for {sorted(langs)} only")
    for rest, have in sorted(pages.items()):
        for path in have.values():
            text = path.read_text(encoding="utf-8")
            if not rest.endswith(".html") or is_stub(text):
                continue
            found = dict(re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', text))
            where = path.relative_to(root).as_posix()
            if not found and set(have) == {"en"}:
                continue
            if sorted(found) != sorted(want):
                problems.add(
                    where, "alternates", f"its head names {sorted(found)}, not all four languages and x-default"
                )
            for code, target in found.items():
                expect = "en" if code == "x-default" else next((k for k, v in HTML_LANG.items() if v == code), "")
                page_rest = rest.removesuffix("index.html")
                if target != f"{SITE}{'' if expect == 'en' else '/' + expect}/{page_rest}" or not exists(target):
                    problems.add(where, "alternates", f"hreflang {code} points to {target}")


def check_feeds(root: Path, problems: Problems) -> None:  # noqa: C901
    """Every post is published in every language: its page and its feed entry, with the same dates and tags."""
    slugs = [p.name[11:-3] for p in sorted((root / "posts").glob("*.md"))]
    entries = {}
    days = {p.stem[11:]: p.stem[:10] for p in (root / "posts").glob("*.md")}
    to_come = {s for s in slugs if essay.of(s) and days.get(s, "") > essay.today().isoformat()}  # public, on no list before its day
    for lang in LANGS:
        pre = "" if lang == "en" else f"{lang}/"
        feed = root / f"{pre}feed.xml"
        if not feed.exists():
            continue  # reported with the pages
        text = feed.read_text(encoding="utf-8")
        if f'xml:lang="{HTML_LANG[lang]}"' not in text:
            problems.add(f"{pre}feed.xml", "structure", f"not marked as {HTML_LANG[lang]}")
        entries[lang] = []
        for block in re.findall(r"<entry>(.*?)</entry>", text, re.DOTALL):
            ident = re.search(r"<id>(.*?)</id>", block)
            rest = strip_lang(ident.group(1)[len(SITE) :]) if ident else "?"
            for part in ("title", "summary"):
                if not re.search(rf"<{part}[^>]*>\s*\S", block):
                    problems.add(f"{pre}feed.xml", "empty", f"the entry {rest} has no {part}")
            dates = re.findall(r"<(?:published|updated)>(.*?)<", block)
            terms = re.findall(r'<category term="([^"]+)"', block)
            entries[lang].append((rest, tuple(dates), tuple(terms), len(re.findall(r"<(p|li|h2|h3|img|sup)\b", block))))
        for slug in slugs:
            if not (root / f"{pre}{slug}/index.html").exists():
                problems.add(f"{pre}{slug}/index.html", "unpublished", f"the post {slug} has no {lang} page")
            listed = f"/{slug}/" in [e[0] for e in entries[lang]]
            if slug in to_come and listed:
                problems.add(f"{pre}feed.xml", "unpublished", f"the essay {slug} is in the {lang} feed before its day")
            if slug not in to_come and not listed:
                problems.add(f"{pre}feed.xml", "unpublished", f"the post {slug} is not in the {lang} feed")
    for lang in OTHERS:
        if lang in entries and "en" in entries and [e[:3] for e in entries[lang]] != [e[:3] for e in entries["en"]]:
            problems.add(f"{lang}/feed.xml", "structure", "other entries, order, dates or tags than the English feed")


def check(root: Path = ROOT, allow_file: Path = ALLOW, limit: int = 3, only: str = "") -> Problems:
    """Everything; the problems found. `only` compares the structure of the pages whose path it matches, no others."""
    problems = Problems()
    allow = Allow(allow_file, problems)
    check_chrome(root, problems, allow)
    check_tags(root, problems)
    check_data(root, problems, allow)
    check_files(root, problems)
    pages = check_pages(root, problems, allow, limit, only)
    check_alternates(root, pages, problems)
    check_feeds(root, problems)
    if not only:
        allow.stale(problems)
    return problems


def main() -> int:
    """Check the tree and print what is wrong."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="the built tree to check (default: this checkout)")
    parser.add_argument("--allow", type=Path, default=ALLOW, help="the list of differences that are meant")
    parser.add_argument("--places", type=int, default=3, help="how many differing places to print per page")
    parser.add_argument("--only", default="", metavar="REGEX", help="compare the structure of matching pages only")
    parser.add_argument("--dump", metavar="PAGE", help="print the skeleton of one built page and stop")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.dump:
        pages = built(root)
        urls = Urls({rest.split("/")[0] for rest, have in pages.items() if set(have) - {"en"}})
        lang, rest = split(args.dump)
        sys.stdout.write(
            "\n".join(skeleton(root / args.dump, lang, urls, Allow(args.allow, Problems()), rest).lines()) + "\n"
        )
        return 0
    problems = check(root, args.allow, args.places, args.only)
    for where, kind, problem in problems.lines:
        sys.stdout.write(f"{where}: [{kind}] {problem}\n")
    kinds = ", ".join(f"{kind} {n}" for kind, n in sorted(problems.kinds().items()))
    pages = sum(len(have) for have in built(root).values())
    found = f"{len(problems.lines)} problems" + (f" ({kinds})" if kinds else "")
    sys.stdout.write(f"languages: {pages} built files in {len(LANGS)} languages, {found}\n")
    return 1 if problems.lines else 0


if __name__ == "__main__":
    sys.exit(main())
