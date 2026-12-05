"""Check the built site's layout in headless Chromium: every page type, four languages, five widths, light and dark.

Run after the build:  uv run --with playwright==1.65.2 python tools/check_layout.py
Options: --quick (375 and 1280 px, light only), --shots DIR (a screenshot of each page, never of the imprint),
--only PATH (one page, e.g. /de/), --lang de.

It serves the repository root itself and fails (exit 1) on:
- overflow: the page scrolls sideways, or a box with text in it is wider inside than outside (text spilling out);
- overlap: two items of a list, a navigation, a flex or grid row whose contents intersect;
- a broken word: a word of a Latin script split over two lines where the browser is not hyphenating it.
It warns (no failure) on a wrapped row of three or more that leaves one item alone in its last line.
Results name the page, width, theme and a CSS path; they never print a page's text.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
LANGS = ("", "/de", "/fr", "/zh")
WIDTHS = (375, 768, 1024, 1280, 1440)
THEMES = ("light", "dark")


def page_paths() -> list[str]:
    """One page of every type, without the language prefix."""
    posts = sorted(p.stem[11:] for p in (ROOT / "posts").glob("*.md"))
    tagged = sorted(p.parent.name for p in (ROOT / "timeline" / "tag").glob("*/index.html"))
    paths = [
        "/",
        "/timeline/",
        "/worry-or-sweep/",
        "/listen/",
        "/p-doom/",
        "/precision-and-recall/",
        "/team/",
        "/team/token/",
        "/team/precision/",
        "/team/checkpoint/",
        "/letters/",
        "/about/",
        "/rubric/",
        "/sources/",
        "/corrections/",
        "/tags/",
        "/tags/night-shift/",
        "/privacy/",
        "/imprint/",
    ]
    paths += [f"/{p}/" for p in posts]
    paths += [f"/timeline/tag/{tagged[0]}/"] if tagged else []
    paths += ["/the-meter/"] if (ROOT / "the-meter" / "index.html").exists() else []
    return paths


# Runs in the page; returns a list of {kind, where} problems.
PROBE = r"""
() => {
  const problems = [];
  const path = (el) => {
    const parts = [];
    while (el && el.nodeType === 1 && el !== document.body && parts.length < 6) {
      let s = el.tagName.toLowerCase();
      if (el.id) { parts.unshift(s + "#" + el.id); break; }
      const cls = [...el.classList].slice(0, 2).join(".");
      if (cls) s += "." + cls;
      const sibs = el.parentElement ? [...el.parentElement.children].filter(c => c.tagName === el.tagName) : [];
      if (sibs.length > 1) s += `:nth-of-type(${sibs.indexOf(el) + 1})`;
      parts.unshift(s);
      el = el.parentElement;
    }
    return parts.join(" > ");
  };
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none";
  };
  const hidden = (el) =>
    el.closest("[hidden], details:not([open]) > :not(summary), .sidenote, .skip, svg");
  const doc = document.documentElement;
  if (doc.scrollWidth > doc.clientWidth + 1) {
    problems.push({kind: "page scrolls sideways", where: `${doc.scrollWidth} > ${doc.clientWidth}`});
  }
  // Where an element's own text is drawn: the rects of its text, leaving out what is positioned out of the flow
  // on purpose (margin notes, badges, the fold toggle).
  const placed = (n, root) => {
    for (let e = n.parentElement; e && e !== root; e = e.parentElement) {
      if (["absolute", "fixed"].includes(getComputedStyle(e).position) || e.classList.contains("sidenote")) return true;
    }
    return false;
  };
  const textRects = (el, own) => {
    const rects = [];
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const r = document.createRange();
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (!n.textContent.trim() || (own && n.parentElement !== el)) continue;
      if (placed(n, el) || hidden(n.parentElement)) continue;
      r.selectNodeContents(n);
      rects.push(...[...r.getClientRects()].filter(x => x.width > 0 && x.height > 0));
    }
    return rects;
  };
  const union = (rects) => rects.length ? {
    left: Math.min(...rects.map(x => x.left)), right: Math.max(...rects.map(x => x.right)),
    top: Math.min(...rects.map(x => x.top)), bottom: Math.max(...rects.map(x => x.bottom)),
  } : null;
  // Text spilling out of its box.
  for (const el of document.body.querySelectorAll("*")) {
    if (hidden(el) || !visible(el)) continue;
    const cs = getComputedStyle(el);
    if (cs.display === "inline" || cs.display === "contents") continue;
    if (["auto", "scroll", "hidden", "clip"].includes(cs.overflowX)) continue;
    const u = union(textRects(el, true));
    const box = el.getBoundingClientRect();
    if (u && (u.right > box.right + 1 || u.left < box.left - 1)) {
      problems.push({kind: "text wider than its box", where: path(el)});
    }
  }
  // An item of a list whose text hangs out below or above it (a float that is not cleared).
  for (const li of document.body.querySelectorAll("li")) {
    if (hidden(li) || !visible(li)) continue;
    const u = union(textRects(li, false));
    const box = li.getBoundingClientRect();
    if (u && (u.bottom > box.bottom + 2 || u.top < box.top - 2)) {
      problems.push({kind: "text hangs out of its list item", where: path(li)});
    }
  }
  // Overlapping items in rows: compare where each child's text is drawn, line box by line box. Lines with
  // line-height below the font's height touch by design, so a clash must cover a quarter of the lower line.
  const cover = (el) => textRects(el, false);
  const clash = (as, bs) => as.some(a => bs.some(b => {
    const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
    const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    return w > 2 && h > Math.min(a.height, b.height) / 4;
  }));
  const rows = document.body.querySelectorAll("nav, ul, ol, .chips, .foot-group");
  const flexes = [...document.body.querySelectorAll("*")]
    .filter(el => /flex|grid/.test(getComputedStyle(el).display));
  for (const parent of new Set([...rows, ...flexes])) {
    if (hidden(parent) || !visible(parent)) continue;
    const kids = [...parent.children].filter(k => visible(k)
      && !["absolute", "fixed", "sticky"].includes(getComputedStyle(k).position) && k.tagName !== "svg");
    const boxes = kids.map(cover);
    const outer = boxes.map(union);
    const near = (a, b) => a && b && a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
    for (let i = 0; i < kids.length; i++) for (let j = i + 1; j < kids.length; j++) {
      if (near(outer[i], outer[j]) && clash(boxes[i], boxes[j])) {
        problems.push({kind: "items overlap", where: `${path(kids[i])} / ${path(kids[j])}`});
      }
    }
    // One item alone in the last line of a wrapped row.
    const pcs = getComputedStyle(parent);
    const inline = kids.every(k => getComputedStyle(k).display === "inline-block");
    if (kids.length >= 4 && ((/flex/.test(pcs.display) && pcs.flexWrap === "wrap") || inline)) {
      const tops = kids.map(k => Math.round(k.getBoundingClientRect().top));
      const last = Math.max(...tops);
      const lines = new Set(tops).size;
      const most = Math.max(...[...new Set(tops)].map(t => tops.filter(x => x === t).length));
      if (lines > 1 && most >= 3 && tops.filter(t => t === last).length === 1) {
        problems.push({kind: "warn: one item alone in its last line", where: path(parent)});
      }
    }
  }
  // Latin words split over two lines without hyphenation.
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement;
    if (!el || hidden(el) || !visible(el) || /[　-鿿]/.test(n.textContent)) continue;
    if (getComputedStyle(el).hyphens === "auto") continue;
    const re = /[A-Za-zÀ-ÿ]{6,}/g;
    for (let m = re.exec(n.textContent); m; m = re.exec(n.textContent)) {
      range.setStart(n, m.index); range.setEnd(n, m.index + m[0].length);
      const rects = [...range.getClientRects()].filter(r => r.width > 0);
      const lines = new Set(rects.map(r => Math.round(r.top)));
      if (lines.size > 1) { problems.push({kind: "word broken over two lines", where: path(el)}); break; }
    }
  }
  return problems;
}
"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    """A static server that does not log every request."""

    def log_message(self, *_: object) -> None:
        """Say nothing."""


class Server(http.server.ThreadingHTTPServer):
    """A local server that does not report a browser closing a connection early."""

    def handle_error(self, *_: object) -> None:
        """Say nothing: an aborted image download is not a layout problem."""


def serve() -> tuple[http.server.ThreadingHTTPServer, str]:
    """Serve the repository root on a free local port."""
    handler = functools.partial(Quiet, directory=str(ROOT))
    server = Server(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def main() -> int:
    """Check every page at every width in both themes; print the problems; 1 when there is one."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--shots", type=Path)
    ap.add_argument("--only")
    ap.add_argument("--lang")
    args = ap.parse_args()
    widths = (375, 1280) if args.quick else WIDTHS
    themes = ("light",) if args.quick else THEMES
    langs = tuple(x for x in LANGS if args.lang is None or x == (f"/{args.lang}" if args.lang != "en" else ""))
    urls = [args.only] if args.only else [f"{lang}{p}" for lang in langs for p in page_paths()]
    urls += [] if args.only or args.lang else ["/404.html"]
    server, base = serve()
    errors = warnings = 0
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for theme in themes:
                ctx = browser.new_context(viewport={"width": 1280, "height": 900})
                keep = f"localStorage.setItem('hardfelt-theme', {json.dumps(theme)})"
                ctx.add_init_script(f"try {{ {keep} }} catch {{}}")
                page = ctx.new_page()
                for width in widths:
                    page.set_viewport_size({"width": width, "height": 900})
                    for url in urls:
                        page.goto(base + url, wait_until="load")
                        for p in page.evaluate(PROBE):
                            warn = p["kind"].startswith("warn")
                            warnings += warn
                            errors += not warn
                            sys.stdout.write(f"{url} {width}px {theme}: {p['kind']}: {p['where']}\n")
                        if args.shots and "imprint" not in url:
                            args.shots.mkdir(parents=True, exist_ok=True)
                            name = (url.strip("/").replace("/", "_") or "en") + f"-{width}-{theme}.png"
                            page.screenshot(path=str(args.shots / name), full_page=True)
                ctx.close()
            browser.close()
    finally:
        server.shutdown()
    checked = len(urls) * len(widths) * len(themes)
    sys.stdout.write(f"layout: {checked} page views, {errors} problems, {warnings} warnings\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
