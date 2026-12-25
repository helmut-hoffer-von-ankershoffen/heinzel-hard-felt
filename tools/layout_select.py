"""Which of the layout check's units a change can affect (check_layout.py --changed): for before a push.

The built pages are committed, so the diff says which pages changed (asset versions and dates aside). A change of
the style sheet or a script reaches pages without changing them: the changed rules' classes say which page types
and which sweeps. When in doubt it takes more. The full run still follows every push.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANGS = ("", "de", "fr", "zh")
MANY = 40  # more changed pages than this: one of each type and language
WIDE_WIDTHS = (375, 768, 1280)  # for a change that reaches every page
# What in a changed rule or script calls which sweep.
SWEEPS = {
    "listen": r"dock|sheet|otto|cue|\bcc\b|cc-|pl-|dk-|\beps?\b|ep-|listen|knots|consent|--vv",
    "declutter": r"otto|chip|byline|entry-by|post-head|stamp|wos|tl-scan|sheet-close|topbar-upd|listen",
    "shorts": r"short|stream",
    "nav": r"sitenav|nav-|sitebar",
    "bar": r"topbar|sitebar|greeting|theme-switch|\blangs\b|sitenav|nav-|dock|consent",
    "front": r"masthead|mast-|hero|panels|box-front|rolling|changed-when|updated-more|purpose",
    "newsletter": r"newsletter|colophon",
    "usage": r"meter|table-wrap|model-id",
    "order": r"post-body|endmatter|meter-box|\bbox\b",
    "friend": r"friend|heart|\bfw\b|fw-|post-who|brief|wordmark|post-more|post-text|post-head|consent",
}
# Scripts and what they reach; a script not named here means everything.
SCRIPTS = {
    "listen.js": (("listen", "declutter", "bar"), ("/", "/listen/", "/worry-or-sweep/", "/timeline/")),
    "shorts.js": (("shorts",), ()),
    "shop.js": ((), ("/shop/", "/shop/cart/", "/shop/*/")),
    "timeline.js": ((), ("/timeline/", "/timeline/tag/*/")),
    "theme.js": (("bar", "nav", "usage"), None),  # None: every page type
    "analytics.js": (("bar", "listen"), ("/", "/privacy/")),
    "stats.js": ((), ("/",)),
    "judges.js": ((), ("/", "/precision-and-recall/")),
    "friend.js": (("friend", "listen", "declutter"), ("/", "article")),
    "promoters.js": (("friend", "shorts"), ("/", "article")),
    "essay.js": (("friend", "order"), ("article",)),
    "share.js": (("friend",), ("article",)),
    "clip.js": (("order",), ("article",)),
    "cart-pill.js": (("bar", "nav"), None),  # the basket pill in the line of sections, every page type
}
# Never drawn: nothing to check for them by themselves (what they build shows in the built pages).
UNDRAWN = re.compile(
    r"^(infra|\.github|drafts|letters/private)/|^tools/(?!check_layout|layout_|fixtures/)|\.(md|ya?ml|py|xml|txt|built|toml)$"
    r"|^(\.gitignore|CNAME|stats-keys\.json|updated\.json|usage\.json|timeline\.json|shop/tags\.json|site\.webmanifest)$"
)


def git(*args: str) -> str:
    """Git, in the checkout."""
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout


def changes(ref: str) -> tuple[str, dict[str, str]]:
    """The base commit and {path: status} of everything that differs from it, committed or not."""
    base = git("merge-base", ref, "HEAD").strip()
    out: dict[str, str] = {}
    fields = git("diff", "--name-status", "--no-renames", "-z", base).split("\0")
    for status, path in zip(fields[::2], fields[1::2]):
        out[path] = status
    for path in git("ls-files", "-o", "--exclude-standard", "-z").split("\0"):
        if path:
            out[path] = "A"
    return base, out


def old(base: str, path: str) -> str:
    """A file as it was."""
    got = subprocess.run(["git", "-C", str(ROOT), "show", f"{base}:{path}"], capture_output=True, check=False)
    return got.stdout.decode("utf-8", "replace") if got.returncode == 0 else ""


def plain(html: str) -> list[str]:
    """A page without what changes on every build: asset versions and times."""
    html = re.sub(r"\?v=[0-9a-f]+", "", html)
    return re.sub(r"(<time\b[^>]*>).*?(</time>)", r"\1\2", html, flags=re.S).splitlines()


def url_of(path: str) -> str:
    """The address of a built file."""
    return "/" + path.removesuffix("index.html")


def split(url: str) -> tuple[str, str]:
    """A page's language prefix and its path without it."""
    first = url.split("/")[1]
    return (f"/{first}", url[len(first) + 1 :]) if first in LANGS[1:] else ("", url)


def type_of(path: str, posts: set[str]) -> str:
    """The type of a page: pages of one type are drawn by one template."""
    parts = [p for p in path.split("/") if p]
    if len(parts) == 1 and parts[0] in posts:
        return "article"
    if parts[:1] == ["shorts"] and len(parts) > 1:
        return "/shorts/*/"
    if parts[:1] == ["shop"] and len(parts) > 1 and parts[1] != "cart":
        return "/shop/*/"
    if parts[:1] in (["tags"], ["team"]) and len(parts) > 1:
        return f"/{parts[0]}/*/"
    if parts[:2] == ["timeline", "tag"]:
        return "/timeline/tag/*/"
    return path


def css_rules(css: str) -> set[tuple[str, str]]:
    """A style sheet as (at-rules and selector, declarations)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules: set[tuple[str, str]] = set()
    stack: list[str] = []
    head = ""
    for piece in re.split(r"([{}])", css):
        if piece == "{":
            stack.append(head.split(";")[-1].strip())
            head = ""
        elif piece == "}":
            if head.strip():
                rules.add((" | ".join(stack), " ".join(head.split())))
            if stack:
                stack.pop()
            head = ""
        else:
            head = piece
    return rules


def css_reach(before: str, after: str) -> tuple[set[str], bool]:
    """The classes and ids of the rules that changed, and whether a change reaches every page (a bare element,
    :root or a custom property, a font)."""
    names: set[str] = set()
    everywhere = False
    for head, body in css_rules(before) ^ css_rules(after):
        selector = head.split(" | ")[-1]
        if selector.startswith("@") or head.startswith(("@font-face", "@keyframes")):
            everywhere = True
            continue
        for one in selector.split(","):
            found = re.findall(r"[.#]([A-Za-z_][\w-]*)", one)
            names.update(found)
            everywhere = everywhere or not found
    return names, everywhere


def units(check: object, ref: str) -> list[dict]:  # noqa: C901, PLR0912
    """The units for the change against ref."""
    base, changed = changes(ref)
    posts = {p.stem[11:] for p in (ROOT / "posts").glob("*.md")}
    sweeps: set[str] = set()
    pages: dict[str, int] = {}  # changed page -> how much of it changed
    new_pages: set[str] = set()
    wanted: set[str] = set()  # types to check, in every language
    everywhere = False

    def full(why: str) -> list[dict]:
        sys.stdout.write(f"changed: everything ({why})\n")
        import argparse

        return check.build_units(argparse.Namespace(quick=False, shots=None, only=None, lang=None, listen=False, declutter=False))

    built = {p: s for p, s in changed.items() if p.endswith(".html") and not p.startswith(("pages/", "tools/", "drafts/", "infra/", "parts/"))}
    for path, status in built.items():
        if status == "D":
            continue
        now = plain((ROOT / path).read_text(encoding="utf-8"))
        was = plain(old(base, path))
        if now != was:
            url = url_of(path)
            pages[url] = len(set(now) ^ set(was))
            if status == "A":
                new_pages.add(url)

    for path, status in changed.items():
        if path in built:
            continue
        if path.startswith("posts/") and path.endswith(".md"):
            slug = Path(path).stem[11:]
            new_pages.update(f"{'/' + lang if lang else ''}/{slug}/" for lang in LANGS)
            sweeps.update(("order", "usage"))
        elif path == "meter.py":
            sweeps.add("usage")
        elif path.startswith("tools/check_layout") or path.startswith("tools/layout_"):
            return full(f"{path} is the check itself")
        elif path.startswith("tools/fixtures/"):
            sweeps.add("listen")
        elif path == "style.css":
            names, reaches = css_reach(old(base, path), (ROOT / path).read_text(encoding="utf-8"))
            everywhere = everywhere or reaches
            text = " ".join(sorted(names))
            sweeps.update(k for k, pattern in SWEEPS.items() if re.search(pattern, text))
            if reaches:
                sweeps.update(("bar", "nav", "usage"))
            if names:
                uses = re.compile(r'(?:class|id)="(?:[^"]*\s)?(?:' + "|".join(map(re.escape, names)) + r')(?:\s[^"]*)?"')
                for page in [*check.page_paths(), "/shorts/"]:
                    file = ROOT / page.lstrip("/") / "index.html"
                    if file.is_file() and uses.search(file.read_text(encoding="utf-8")):
                        wanted.add(type_of(page, posts))
            sys.stdout.write(f"changed: style rules for {len(names)} classes{', and ones that reach every page' if reaches else ''}\n")
        elif path == "i18n.json":
            sweeps.update(("listen", "declutter", "nav", "front", "usage", "friend"))
        elif path.endswith(".js") and "/" not in path:
            if path not in SCRIPTS:
                return full(f"{path} is a script this selection does not know")
            more, types = SCRIPTS[path]
            sweeps.update(more)
            if types is None:
                everywhere = True
            else:
                wanted.update(types)
        elif path.endswith((".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".ico", ".woff2", ".mp4", ".webm")):
            name = path.split("/")[-1]
            if "/" not in path and name in (ROOT / "style.css").read_text(encoding="utf-8"):
                everywhere = True
            for page in [*check.page_paths(), "/shorts/"]:
                file = ROOT / page.lstrip("/") / "index.html"
                if file.is_file() and name in file.read_text(encoding="utf-8"):
                    wanted.add(type_of(page, posts))
        elif not UNDRAWN.search(path):
            return full(f"{path} is a file this selection does not know")

    # The changed pages: all when few; else the most changed one of each type and language, and every new one.
    chosen = set(pages)
    if len(chosen) > MANY:
        best: dict[tuple[str, str], str] = {}
        for url in sorted(pages, key=lambda u: (-pages[u], u)):
            lang, path = split(url)
            best.setdefault((lang, type_of(path, posts)), url)
        chosen = set(best.values())
    chosen |= {u for u in new_pages if (ROOT / u.lstrip("/") / "index.html").is_file()}
    types = {type_of(split(u)[1], posts) for u in chosen}
    if "/shorts/*/" in types or "/shorts/" in types:
        sweeps.add("shorts")
    if "article" in types:
        sweeps.update(("order", "friend"))
    if "/" in types:
        sweeps.add("front")
    if "shorts" in wanted or "/shorts/" in wanted:
        sweeps.add("shorts")

    # What the matrix and the top bar look at (the Shorts stream has sweeps of its own).
    urls = {u for u in chosen if not split(u)[1].startswith("/shorts/") and u.endswith(("/", ".html"))}
    every = check.all_urls(("", "/de", "/fr", "/zh"))
    seen: set[tuple[str, str]] = set()
    for url in every:
        lang, path = split(url)
        kind = type_of(path, posts)
        if kind in wanted and (lang, kind) not in seen:
            seen.add((lang, kind))
            urls.add(url)
    matrix = sorted(urls)
    wide: list[str] = []
    if everywhere:
        for url in every:
            lang, path = split(url)
            if (lang, type_of(path, posts)) not in seen:
                seen.add((lang, type_of(path, posts)))
                wide.append(url)
        wide = sorted(set(wide) - urls)

    out: list[dict] = []
    if "listen" in sweeps:
        out += [check.unit("listen", part=part) for part in check.LISTEN_PARTS]
    if "declutter" in sweeps:
        out += [check.unit("declutter", lang=lang, part=part) for lang in check.LANGS for part in check.DECLUTTER_PARTS]
        out += [check.unit("player_open", config=i) for i in range(3)]
    if "shorts" in sweeps:
        out += check.shorts_units()
    if "nav" in sweeps:
        out += [check.unit("nav", lang=lang) for lang in check.LANGS]
    for name in ("front", "order", "friend", "newsletter"):
        if name in sweeps:
            out += [check.unit(name, lang=lang) for lang in check.LANGS]
    if "usage" in sweeps:
        out += [check.unit("usage", lang=lang, theme=theme) for lang in check.LANGS for theme in check.THEMES]
    if "bar" in sweeps or matrix:
        # On the pages chosen; with no change to the bar itself, at one phone and one wide screen.
        on = matrix or ["/", "/de/", "/fr/", "/zh/", "/about/"]
        viewports = check.BAR_VIEWPORTS if "bar" in sweeps else ((375, 812), (1280, 800))
        out += check.bar_units(on, viewports=viewports)
    if matrix:
        out += check.matrix_units(matrix, check.WIDTHS, check.THEMES)
    if wide:
        out += check.matrix_units(wide, WIDE_WIDTHS, check.THEMES)
    if out:
        out.append(check.unit("voice_model"))
    sys.stdout.write(
        f"changed: {len(changed)} files; {len(pages)} pages differ, {len(matrix)} checked at all widths"
        + (f" and {len(wide)} more at {len(WIDE_WIDTHS)}" if wide else "")
        + f"; sweeps: {', '.join(sorted(sweeps)) or 'none'}\n"
    )
    return out
