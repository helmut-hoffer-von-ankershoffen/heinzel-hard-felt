"""Import the team's researched events into the timeline: a directory of event files in, data/timeline.yaml out.

Run: uv run --with pyyaml==6.0.5 python tools/import_events.py <directory of event files>

Each event file is Markdown with YAML frontmatter (title, date, tags, and a list of facts, each with its date and
the source that was opened) and a body that opens with "# Title" and a paragraph on what happened. Only what may be
public is taken: the date, a neutral headline, one or two plain sentences, the source links of the facts, and one
to three tags: the file's `blog_tags` (slugs of tags.yaml), else its research tags mapped onto them. A fact marked "not verified" is never taken, nor anything in a block marked
private, nor any section after the first paragraph; an event whose facts are all unverified is left out.

Editorial decisions live in data/timeline-edits.json: `skip` (left out, with the reason) and `events` (a rewritten
headline, text, date, tags, sources, `source_titles` keyed by URL, or id). Both are keyed by the file's name
without `.md`, or, for a file whose name is not public, by `sha256:` and the first twelve hex digits of the
SHA-256 of that name. A file marked as parody is left out unless an edit gives it a plain news entry.

The script fails closed: an entry whose text still reads like a research note ("this file", "not verified", "see
the ...") stops it, so the entry gets an edit before it is published. data/timeline.yaml is JSON, which is valid
YAML, so the build reads it without a YAML library.

Every event also needs our translation into German, French and Chinese in data/timeline-i18n.yaml, keyed by its id:
{"en": {"headline", "text"} copied from the event, "de"/"fr"/"zh": {"headline", "text"}}. The script lists the events
that lack one or whose English changed since; the build fails until each has it.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import NoReturn
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "timeline.yaml"
EDITS = ROOT / "data" / "timeline-edits.json"
I18N = ROOT / "data" / "timeline-i18n.yaml"
START = date(2025, 6, 1)
MAX_TAGS = 3
MAX_SENTENCES = 2
MAX_TEXT = 420

# The research files' own tags, mapped onto the blog's controlled vocabulary (tags.yaml), first match first.
TAG_MAP = {
    "model": "frontier-models",
    "frontier-models": "frontier-models",
    "benchmark": "frontier-models",
    "reasoning": "frontier-models",
    "agents": "agents",
    "coding": "agents",
    "vibe-coding": "agents",
    "openclaw": "agents",
    "self-improvement": "self-improvement",
    "recursive-self-improvement": "self-improvement",
    "superintelligence": "self-improvement",
    "safety": "safety",
    "alignment": "safety",
    "interpretability": "safety",
    "incident": "incidents",
    "security": "incidents",
    "security-incident": "incidents",
    "cyber": "incidents",
    "supply-chain": "incidents",
    "scandal": "drama",
    "policy": "law-and-policy",
    "regulation": "law-and-policy",
    "lawsuit": "law-and-policy",
    "copyright": "law-and-policy",
    "export-controls": "law-and-policy",
    "governance": "law-and-policy",
    "money": "compute-and-money",
    "compute": "compute-and-money",
    "ipo": "compute-and-money",
    "stargate": "compute-and-money",
    "open-weights": "open-source",
    "open-source": "open-source",
    "mathematics": "breakthroughs",
    "proof": "breakthroughs",
    "album": "music",
    "band": "music",
}

# Sentences of a body that are commentary, not report.
COMMENTARY = re.compile(
    r"not verified|in the universe|the universe|singularity|it matters|this matters|matters because|this file|"
    r"heinzel|canon|it marks|marks the point|shows that|is the first time we|for the road",
    re.IGNORECASE,
)
PRIVATE = re.compile(r"<!--\s*hm:private:start\s*-->.*?<!--\s*hm:private:end\s*-->", re.DOTALL)
# Words that mark a research note rather than a public entry; an entry with any of them needs an edit. The band
# (tag music) may name the Heinzels.
RESIDUE = re.compile(
    r"not verified|not opened|could not be opened|this file|see the |the owner|universe|\bcanon\b|\bstory\b|"
    r"heinzel|in this folder|per the encyclopedia|internal_reference|hm:private",
    re.IGNORECASE,
)
UNVERIFIED = re.compile(
    r"not verified|search summary only|search summaries? only|\(search summary|not opened\)", re.IGNORECASE
)
LINK = re.compile(r"^- \[([^\]]+)\]\((https?://[^)\s]+)\)(?:,\s*([^,\n]+))?", re.MULTILINE)


def fail(problem: str) -> NoReturn:
    """Stop with a message.

    Raises:
        SystemExit: always.
    """
    sys.stderr.write(f"import_events: {problem}\n")
    raise SystemExit(1)


def hashed(stem: str) -> str:
    """The key of a file whose name must not be published."""
    return "sha256:" + hashlib.sha256(stem.encode()).hexdigest()[:12]


def split(path: Path) -> tuple[dict, str]:
    """Frontmatter and body of an event file, private blocks removed from the body."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}, ""
    _, head, body = text.split("---", 2)
    return yaml.safe_load(head) or {}, PRIVATE.sub("", body)


def first_paragraph(body: str) -> str:
    """The first paragraph after the `# Title` heading, before any `##` section; quotes skipped."""
    lines = body.split("\n## ", 1)[0].splitlines()
    paragraphs, current = [], []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(("#", ">", "|")):
            continue
        if not stripped:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        current.append(stripped)
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs[0] if paragraphs else ""


def sentences(paragraph: str) -> list[str]:
    """A paragraph cut into sentences, keeping abbreviations and decimals whole."""
    marked = re.sub(r"(?<=[.!?])\s+(?=[A-Z\"'(])", "\n", paragraph)
    out: list[str] = []
    for piece in marked.split("\n"):
        if out and re.search(r"\b(?:[A-Z]|U\.S|Mr|Dr|St|No|vs|Rep|Reps|Gov|Sen|Inc|Co|Jr)\.$", out[-1]):
            out[-1] += " " + piece
        else:
            out.append(piece)
    return [s.strip() for s in out if s.strip()]


def plain_text(body: str) -> str:
    """One or two plain sentences of what happened, from the body's first paragraph."""
    kept = [s for s in sentences(first_paragraph(body)) if not COMMENTARY.search(s)]
    text = ""
    for s in kept[:MAX_SENTENCES]:
        if text and len(text) + len(s) > MAX_TEXT:
            break
        text = f"{text} {s}".strip()
    return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)


def source_titles(body: str) -> dict[str, str]:
    """URL to "title, publisher" from the body's `## Sources` list."""
    section = body.split("\n## Sources", 1)
    if len(section) < 2:  # noqa: PLR2004
        return {}
    titles = {}
    for title, url, publisher in LINK.findall(section[1]):
        name = title.strip()
        pub = (publisher or "").strip()
        if pub and not re.match(r"\d{4}-\d{2}-\d{2}", pub) and pub.lower() not in name.lower():
            name = f"{name}, {pub}"
        titles[url.rstrip("/")] = name
    return titles


def host(url: str) -> str:
    """The site a URL is on, without www."""
    return urlparse(url).netloc.removeprefix("www.")


def mapped_tags(tags: list[str]) -> list[str]:
    """The file's own tags mapped onto the vocabulary, first three, no duplicates."""
    out: list[str] = []
    for tag in tags or []:
        slug = TAG_MAP.get(str(tag).lower())
        if slug and slug not in out:
            out.append(slug)
    return out[:MAX_TAGS]


def as_date(value: object) -> date:
    """A frontmatter date, whether YAML read it as a date or a string."""
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def event(path: Path, edit: dict) -> tuple[dict | None, str]:
    """One public timeline entry from one file, or None and the reason it was left out."""
    meta, body = split(path)
    if not meta:
        return None, "no frontmatter"
    facts = [f for f in meta.get("real_world") or [] if isinstance(f, dict)]
    verified = [f for f in facts if not UNVERIFIED.search(str(f.get("fact", "")))]
    if not verified and "sources" not in edit:
        return None, "every fact is marked not verified"
    titles = source_titles(body)
    sources, seen = [], set()
    for f in verified:
        url = str(f.get("source", "")).strip()
        if not url.startswith("http") or url.rstrip("/") in seen:
            continue
        seen.add(url.rstrip("/"))
        sources.append({"title": titles.get(url.rstrip("/"), host(url)), "url": url})
    renamed = edit.get("source_titles", {})
    sources = [{**src, "title": renamed.get(src["url"], src["title"])} for src in sources]
    stem = path.stem
    slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", stem)
    entry = {
        "id": slug,
        "date": as_date(meta.get("date")).isoformat(),
        "headline": str(meta.get("title", "")).strip(),
        "text": plain_text(body),
        "tags": mapped_tags(meta.get("tags")),
        "sources": sources,
    }
    entry.update({k: v for k, v in edit.items() if k in entry})
    if meta.get("blog_tags"):  # the team's own choice from tags.yaml, recorded in the event file, wins
        entry["tags"] = [str(t) for t in meta["blog_tags"]]
    problems = [k for k in ("headline", "text", "tags", "sources") if not entry[k]]
    if problems:
        return None, "no " + ", ".join(problems) + " (needs an edit)"
    if date.fromisoformat(entry["date"]) < START:
        return None, f"dated {entry['date']}, before the timeline starts"
    return entry, ""


def collect(files: list[Path], skips: dict, changes: dict, vocabulary: set[str]) -> tuple[list, list]:
    """The public entries and the files left out, with the reason for each."""
    events, left_out = [], []
    for path in files:
        meta, _ = split(path)
        key = hashed(path.stem) if hashed(path.stem) in {*skips, *changes} else path.stem
        tags = [str(t).lower() for t in (meta or {}).get("tags") or []]
        if key in skips:
            left_out.append((key, skips[key]))
        elif "parody" in tags and key not in changes:
            left_out.append((hashed(path.stem), "a parody file without a plain news edit"))
        else:
            entry, reason = event(path, changes.get(key, {}))
            if entry is None:
                left_out.append((key, reason))
                continue
            if any(t not in vocabulary for t in entry["tags"]) or not 1 <= len(entry["tags"]) <= MAX_TAGS:
                fail(f"{key}: tags {entry['tags']} must be 1 to {MAX_TAGS} of tags.yaml")
            events.append(entry)
    for entry in events:
        words = " ".join([entry["headline"], entry["text"], *(src["title"] for src in entry["sources"])])
        found = RESIDUE.search(words)
        if found and not (found.group(0).lower() == "heinzel" and "music" in entry["tags"]):
            fail(f"{entry['id']}: reads like a research note ({found.group(0)!r}); give it an edit")
    events.sort(key=lambda e: (e["date"], e["id"]))
    ids = [e["id"] for e in events]
    if len(set(ids)) != len(ids):
        fail("two events share an id: " + ", ".join(sorted({i for i in ids if ids.count(i) > 1})))
    return events, left_out


def main() -> None:
    """Read the directory, apply the rules and the edits, write data/timeline.yaml."""
    if len(sys.argv) != 2:  # noqa: PLR2004
        fail("usage: import_events.py <directory of event files>")
    source = Path(sys.argv[1])
    if not source.is_dir():
        fail(f"{source} is not a directory")
    edits = json.loads(EDITS.read_text(encoding="utf-8")) if EDITS.exists() else {}
    skips, changes = edits.get("skip", {}), edits.get("events", {})
    vocabulary = set(re.findall(r"^- slug: (\S+)", (ROOT / "tags.yaml").read_text(encoding="utf-8"), re.MULTILINE))
    files = sorted(p for p in source.glob("*.md") if p.name != "index.md")
    keys = {p.stem for p in files} | {hashed(p.stem) for p in files}
    unknown = sorted(k for k in {*skips, *changes} if k not in keys)
    if unknown:
        fail(f"edits name files that are not in {source}: {', '.join(unknown)}")
    events, left_out = collect(files, skips, changes, vocabulary)
    data = {
        "title": "Hard Felt: a timeline of the journey to the singularity",
        "licence": "CC BY 4.0, https://creativecommons.org/licenses/by/4.0/",
        "about": (
            "Events researched by the Hard Felt team; every entry links the sources that were opened. "
            "Facts that could not be verified are left out."
        ),
        "events": events,
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sys.stdout.write(f"wrote {len(events)} events to {OUT.relative_to(ROOT)}; left out {len(left_out)}:\n")
    for key, reason in left_out:
        sys.stdout.write(f"  {key}: {reason}\n")
    untranslated = needs_translation(events)
    if untranslated:
        sys.stdout.write(
            f"{len(untranslated)} events need translations in {I18N.relative_to(ROOT)} before the build passes "
            "(per id: en with the headline and text copied, and de, fr, zh each with headline and text):\n"
        )
        for key in untranslated:
            sys.stdout.write(f"  {key}\n")


def needs_translation(events: list[dict]) -> list[str]:
    """The events whose translations are missing or were made from an English text that has since changed."""
    done = json.loads(I18N.read_text(encoding="utf-8")) if I18N.exists() else {}
    return [
        e["id"]
        for e in events
        if done.get(e["id"], {}).get("en") != {"headline": e["headline"], "text": e["text"]}
        or not all(done[e["id"]].get(lang) for lang in ("de", "fr", "zh"))
    ]


if __name__ == "__main__":
    main()
