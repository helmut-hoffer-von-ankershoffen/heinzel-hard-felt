"""Check that every internal link of the built site resolves to a file.

Run after the build:  python3 tools/check_links.py
It reads every built page under the repository root and follows each href, src and srcset that starts with "/"
(query and fragment dropped; a path ending in "/" means its index.html). It prints each broken link as
"page -> link" and exits 1 when there is one; external links are not fetched.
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
    unread = [
        page
        for page in ROOT.rglob("index.html")
        if 'class="listen-box"' in (html := page.read_text(encoding="utf-8"))
        and html.count('class="listen-by"') != html.count('class="listen-box"')
    ]
    for page in unread:
        sys.stdout.write(f"listen box without its reader's credit: {page.relative_to(ROOT)}\n")
    broken += len(unread)
    sys.stdout.write(f"links: {checked} internal links, {broken} broken\n")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
