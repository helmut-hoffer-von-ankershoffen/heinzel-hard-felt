"""Check that every internal link of the built site resolves to a file.

Run after the build:  python3 tools/check_links.py
It reads every built page under the repository root and follows each href, src and srcset that starts with "/"
(query and fragment dropped; a path ending in "/" means its index.html). It prints each broken link as
"page -> link" and exits 1 when there is one; external links are not fetched.

It also checks the player every page carries (README, "Listen"): a listen box names its reader, a page has exactly
one audio element, without the browser's controls and with the save menu off, and the front page has the reader's
tag on its teasers.
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {".git", "node_modules", "drafts", "posts", "pages", "parts", "infra", "tools", "data"}
LINK = re.compile(r'(?:href|src|srcset)="([^"]+)"')


def targets(value: str) -> list[str]:
    """The site paths in one attribute: one for href and src, one per candidate in a srcset."""
    out = []
    for part in value.split(","):
        url = html.unescape(part.strip().split(" ")[0])
        if url.startswith("/") and not url.startswith("//"):
            out.append(url)
    return out


def resolves(url: str) -> bool:
    """Whether a site path names a file of the built site."""
    path = url.split("#", maxsplit=1)[0].split("?", maxsplit=1)[0]
    target = ROOT / path.lstrip("/")
    return (target / "index.html").exists() if path.endswith("/") else target.exists()


FRONTS = {ROOT, ROOT / "de", ROOT / "fr", ROOT / "zh"}
AUDIO = re.compile(r"<audio\b([^>]*)>")


def listen_problems(page: str, *, front: bool) -> list[str]:
    """What is wrong with a page's player; a page without one (a redirect stub) has nothing to check."""
    problems = []
    if page.count('class="listen-by"') != page.count('data-listen="all"'):
        problems.append("listen index without its reader's credit")
    for gone in ("listen-box", "ringbtn", "otto-cap", "otto-by", "updated-line"):
        if re.search(rf'class="[^"]*\b{gone}\b', page):
            problems.append(f"{gone} is gone from the site: the tag is the one trigger and the top bar says when")
    page = re.sub(r'<section class="es-track".*?</section>', "", page, flags=re.DOTALL)  # an essay's own track (essay.py)
    players = AUDIO.findall(page)
    if 'class="dock"' not in page and not players:
        return problems
    if len(players) != 1 or page.count('class="dock"') != 1 or page.count('<dialog class="sheet"') != 1:
        problems.append("not exactly one audio element, bar and player")
    elif re.search(r"\scontrols(?!list)", players[0]) or "nodownload" not in players[0] or 'preload="none"' not in players[0]:
        problems.append("the audio element shows the browser's controls, offers to save or preloads")
    if front and page.count('data-listen-tag="episode"') != 1:
        problems.append("front page without exactly one episode entry (the hero tag; no box, no voice line)")
    if front and page.count("data-listen-tag=") < 3:
        problems.append("front page without the reader's tag on its teasers")
    if "data-listen-tag=" in page and page.count("data-listen-tag=") != len(re.findall(r'class="otto-slot[ "][^>]*data-listen-tag=', page)):
        problems.append("a reader's tag that is not hidden until there is audio")
    return problems


def main() -> int:
    """Check every page; print the broken links and how many were checked."""
    checked = broken = 0
    for page in sorted(ROOT.rglob("*.html")):
        if SKIP & set(page.relative_to(ROOT).parts):
            continue
        for match in LINK.finditer(page.read_text(encoding="utf-8")):
            for url in targets(match.group(1)):
                checked += 1
                if not resolves(url):
                    broken += 1
                    sys.stdout.write(f"{page.relative_to(ROOT)} -> {url}\n")
    for page in sorted(ROOT.rglob("index.html")):
        if SKIP & set(page.relative_to(ROOT).parts):
            continue
        for problem in listen_problems(page.read_text(encoding="utf-8"), front=page.parent in FRONTS):
            broken += 1
            sys.stdout.write(f"{problem}: {page.relative_to(ROOT)}\n")
    sys.stdout.write(f"links: {checked} internal links, {broken} broken\n")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
