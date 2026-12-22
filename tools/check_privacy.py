"""Check that the privacy notice names every service that handles a reader's data, in the four languages.

Run after the build:  python3 tools/check_privacy.py  (`--root DIR` for another tree). The build runs it too and
fails on a problem. Standard library only, no network. It prints each problem and exits 1 when there is one.

The list of services is `tools/privacy_services.json`. The check holds the notice against it and against the code:

- every service of the list is named in the notice's own text (not its frame: the footer names channels anyway);
  one marked `shop` only while the shop is open (`data/shop.json`); one with `as` in the words given there per language;
- every other host that the site may load from (its content policy), really loads from (`src`, `poster`, style
  sheets, frames), links in its footer, or that a script or a Worker of ours calls, belongs to a service of the
  list, or to `no_service` with the reason;
- every entry that a script of ours keeps in the browser (`hardfelt-...`) is named in the notice.

What code cannot show (who reads the letters, whose mailbox it is) is only as true as the list: change the list and
the notice in the same commit as the system.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST = Path("tools/privacy_services.json")
PAGES = {"en": "privacy", "de": "de/privacy", "fr": "fr/privacy", "zh": "zh/privacy"}
NOT_SITE = {".git", "node_modules", "drafts", "posts", "pages", "parts", "infra", "tools", "data", "images", "http:"}
HOST = r"https?://([A-Za-z0-9.*-]+)"
POLICY = re.compile(r'http-equiv="Content-Security-Policy" content="([^"]*)"')
LOADS = re.compile(r"<(?:script|img|source|audio|video|iframe|embed|object|track|input)\b[^>]*>", re.I)
LOADED = re.compile(r'\b(?:src|srcset|poster|data)="([^"]*)"', re.I)
LINKS = re.compile(r"<link\b[^>]*>", re.I)
FETCHED = re.compile(r'\brel="[^"]*\b(?:stylesheet|preload|prefetch|preconnect|dns-prefetch|modulepreload|icon)\b', re.I)
KEPT = re.compile(r"""["'`](hardfelt-[a-z-]+)["'`]""")


def notice(page: str) -> str:
    """The notice's own words: what stands in <main>, without tags."""
    found = re.search(r"<main\b[^>]*>(.*)</main>", page, re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", found.group(1))) if found else ""


def hosts_of_page(page: str) -> set[str]:
    """Every host a built page may load from, loads from, or links in its footer."""
    found = {h for policy in POLICY.findall(page) for h in re.findall(HOST, html.unescape(policy))}
    tags = LOADS.findall(page) + [tag for tag in LINKS.findall(page) if FETCHED.search(tag)]
    for tag in tags:
        values = LOADED.findall(tag) + (re.findall(r'\bhref="([^"]*)"', tag) if tag[:5].lower() == "<link" else [])
        found |= {h for value in values for h in re.findall(HOST, value)}
    footer = page[page.rfind("<footer") :] if "<footer" in page else ""
    return found | set(re.findall(rf'href="{HOST}', footer))


def uncommented(code: str) -> str:
    """A script without its comment lines and trailing comments; an address inside a string stays."""
    return re.sub(r"(?m)(^|\s)//.*$", r"\1", re.sub(r"/\*.*?\*/", "", code, flags=re.S))


def problems(root: Path = ROOT) -> list[str]:
    """Everything the notice does not say, or the list does not know."""
    known = json.loads((root / LIST).read_text(encoding="utf-8"))
    shop = json.loads((root / "data/shop.json").read_text(encoding="utf-8")) if (root / "data/shop.json").is_file() else {}
    services = [s for s in known["services"] if shop.get("open") or not s.get("shop")]
    out = []

    texts = {}
    for lang, folder in PAGES.items():
        path = root / folder / "index.html"
        texts[lang] = notice(path.read_text(encoding="utf-8")) if path.is_file() else ""
        if not texts[lang]:
            out.append(f"{folder}/index.html: no notice found")
        out += [
            f"{folder}/index.html: does not name {s['name']} ({s['does']})"
            for s in services
            if texts[lang] and s.get("as", {}).get(lang, s["name"]) not in texts[lang]
        ]

    mapped = {h for s in known["services"] for h in s.get("hosts", [])} | set(known["no_service"])
    seen: dict[str, str] = {}
    for path in sorted(root.rglob("*.html")):
        where = path.relative_to(root)
        if where.parts[0] not in NOT_SITE:
            for host in hosts_of_page(path.read_text(encoding="utf-8")):
                seen.setdefault(host, str(where))
    scripts = sorted(root.glob("*.js"))
    workers = [p for p in sorted((root / "infra").rglob("*.mjs")) if "node_modules" not in p.parts and "test" not in p.name]
    for path in scripts + workers:
        for host in re.findall(HOST, uncommented(path.read_text(encoding="utf-8"))):
            seen.setdefault(host, str(path.relative_to(root)))
    out += [
        f"{where}: {host} belongs to no service in {LIST}: name who runs it in the notice, then there"
        for host, where in sorted(seen.items())
        if host not in mapped
    ]

    for path in scripts:
        for key in sorted(set(KEPT.findall(path.read_text(encoding="utf-8")))):
            out += [
                f"{PAGES[lang]}/index.html: does not name {key}, which {path.name} keeps in the browser"
                for lang, text in texts.items()
                if text and not re.search(rf"{key}(?![a-z-])", text)
            ]
    return out


def main() -> int:
    """Print the problems; 1 when there is one."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT)
    found = problems(parser.parse_args().root)
    sys.stdout.write("".join(f"{p}\n" for p in found) + f"privacy: {len(found)} problems\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
