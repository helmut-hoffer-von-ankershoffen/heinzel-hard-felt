"""Check the built site's layout in headless Chromium: every page type, four languages, five widths, light and dark.

Run after the build:  uv run --with playwright==1.65.2 python tools/check_layout.py --parallel
Before a push:        ... tools/check_layout.py --changed --parallel   (only what the change can affect; the
full run follows right after the push). --parallel splits the same checks over processes on this Mac and on the
ssh hosts of --hosts (tools/layout_parallel.py); --changed picks them from the diff (tools/layout_select.py).
Options: --quick (375 and 1280 px, light only), --shots DIR (a screenshot of each page, never of the imprint),
--only PATH (one page, e.g. /de/), --lang de, --listen (only the player's sweep, below).

It serves the repository root itself and fails (exit 1) on:
- overflow: the page scrolls sideways, or a box with text in it is wider inside than outside (text spilling out);
- overlap: two items of a list, a navigation, a flex or grid row whose contents intersect;
- a broken word: a word of a Latin script split over two lines where the browser is not hyphenating it.
- a model id of the usage box broken inside, or one that is not a token of its own (`.model-id`).
It warns (no failure) on a wrapped row of three or more that leaves one item alone in its last line.

The usage box under an article lists the model ids of each phase, and how many there are depends on the day's runs.
So every run also renders that table (meter.phase_table, the build's own) with four ids in every phase, puts it into
an article's usage box in each language at 320, 375, 768 and 1280 px, light and dark, and fails when an id breaks,
when the page scrolls sideways or when the table leaves its box (on 6 December 2026 three ids in a cell broke
inside a word on the Chinese page at 375 px and stopped the morning press).
Results name the page, width, theme and a CSS path; they never print a page's text.

The audio is not in this repository, so the server here stands in for /audio/ with a small manifest and silence.
With it the player's sweep runs on a phone layout (390 px, touch) in Chromium and WebKit, light and dark, and on a
wide screen: every teaser's tag plays in place, one thing plays at a time, the bar's states, the full player as a
dialog, speed and place remembered across pages, a part stopping at its end, 48 px targets, text contrast of 4.5,
no console errors under the site's CSP, and nothing to press with JavaScript off. On a wide screen the strip shows
whenever something is in the player. The text as it is read runs against the caption fixtures in
tools/fixtures/listen: the toggle, the panel keeping up with jumps and speed, a tap on a cue, Follow, the sheet's
height, the bar's one line, an episode's parts, a missing file, and all of it in the four languages. One kept
place is walked through the four languages and the front and article pages (listen_same_place): the same piece,
translated, the same seconds into it, every label in the page's language, and a visit moves nothing. On an iPhone
in WebKit and a phone in Chromium nothing fixed to the foot reaches below what the browser draws, also when the
visual viewport is shorter than the layout viewport.
The Shorts stream (shorts_sweep): on phones tall and short, on its side and on a desktop, the band at a Short's foot
never covers a word of its card, and nothing of it leaves the screen.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import itertools
import json
import re
import struct
import sys
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Browser, BrowserContext, ConsoleMessage, Page, Playwright, Route, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import meter  # noqa: E402  (the site's own module, beside build.py)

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
    if (ROOT / "shop" / "index.html").exists():  # the shop, its basket and one product page
        product = sorted(p.parent.name for p in (ROOT / "shop").glob("*/index.html") if p.parent.name != "cart")
        paths += ["/shop/", "/shop/cart/", f"/shop/{product[0]}/"]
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
      // What a scrolling box inside the element has scrolled out of sight, or an ellipsis has cut off, is not drawn.
      let clip = null;
      for (let e = n.parentElement; e; e = e.parentElement) {
        const cs = getComputedStyle(e);
        if (["hidden", "clip"].includes(cs.overflowX) && cs.textOverflow === "ellipsis") { clip = e.getBoundingClientRect(); break; }
        if (e === el) break;
        if (["auto", "scroll"].includes(cs.overflowY)) { clip = e.getBoundingClientRect(); break; }
      }
      const cut = (x) => {
        if (!clip) return x;
        const top = Math.max(x.top, clip.top), bottom = Math.min(x.bottom, clip.bottom);
        const left = Math.max(x.left, clip.left), right = Math.min(x.right, clip.right);
        return {left, right, top, bottom, width: right - left, height: bottom - top};
      };
      rects.push(...[...r.getClientRects()].map(cut).filter(x => x.width > 0 && x.height > 0));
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
  // The usage box: a model id is one token and never breaks inside, whatever the hyphenation of its surroundings.
  for (const cell of document.body.querySelectorAll(".model-ids")) {
    if (hidden(cell) || !visible(cell) || !cell.textContent.trim()) continue;
    if (!cell.querySelector(".model-id") || [...cell.childNodes].some(n => n.nodeType === 3 && /[A-Za-z0-9]/.test(n.textContent))) {
      problems.push({kind: "model ids not marked as tokens", where: path(cell)});
    }
    for (const id of cell.querySelectorAll(".model-id")) {
      const lines = new Set([...id.getClientRects()].filter(r => r.width > 0).map(r => Math.round(r.top)));
      if (lines.size > 1) { problems.push({kind: "model id broken over two lines", where: path(cell)}); break; }
    }
  }
  return problems;
}
"""

# The usage box with more model ids than any day has had: four in every phase an article can have.
FIXTURE_MODELS = ("claude-fable-5-2", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-sonnet-5-5-20261101")
FIXTURE_PHASES = ("writing", "judging", "desk", "translation", "publishing")
FIXTURE_WIDTHS = (320, 375, 768, 1280)
# Runs in the page: puts the table into the article's usage box and says what is wrong with it there.
USAGE_PROBE = r"""
(table) => {
  const problems = [];
  const box = document.querySelector("section.meter-box");
  if (!box) return ["no usage box on the article page"];
  for (const old of box.querySelectorAll(".table-wrap, .meter-none")) old.remove();
  box.querySelector(".frame-head").insertAdjacentHTML("afterend", table);
  const wrap = box.querySelector(".table-wrap");
  const cells = [...box.querySelectorAll("td.model-ids")].filter(c => c.textContent.trim());
  const ids = box.querySelectorAll("td.model-ids .model-id");
  if (!wrap || !cells.length || !ids.length) return ["the usage table has no model ids to check"];
  for (const id of ids) {
    const lines = new Set([...id.getClientRects()].filter(r => r.width > 0).map(r => Math.round(r.top)));
    if (lines.size !== 1) { problems.push("a model id is not on one line"); break; }
  }
  const outer = box.getBoundingClientRect(), inner = wrap.getBoundingClientRect();
  if (inner.right > outer.right + 1 || inner.left < outer.left - 1) problems.push("the table leaves its box");
  if (wrap.scrollWidth > wrap.clientWidth + 1 && !["auto", "scroll"].includes(getComputedStyle(wrap).overflowX)) {
    problems.push("the table is wider than its frame and cannot be scrolled");
  }
  return problems;
}
"""


def usage_fixture(lang: str) -> tuple[str, int]:
    """The build's own usage table for an invented article with four models in every phase, and its number of ids."""
    strings = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))[lang]
    phases = [
        meter.Phase(phase, model, 1_234_567, 89_012, 60_041_726, 345_678, rounds=12 if phase == "judging" else 0)
        for phase in FIXTURE_PHASES
        for model in FIXTURE_MODELS
    ]
    entry = meter.Entry(date=meter.date(2026, 12, 6), run="evening-desk", article="a-fixture", recorded=True, phases=phases)
    return meter.phase_table([entry], strings, lang), len(phases)


ORDER = (".post-body", ".endmatter .terms", ".endmatter .previously", ".endmatter .timeline", ".endmatter .sources", ".post > .box", ".post > .meter-box")


# The small buttons at the foot, the player among them, are always there (the owner, 25 December 2026), but while the question at the end
# is on the screen a silent player steps aside with them (friend.js, html.stay). That rule is friend_sweep's. The sweeps of the player
# test what it does wherever they have scrolled to, so they hold it there.
HELD = """(() => {
  const hold = () => { const root = document.documentElement; if (root && !root.classList.contains("stay")) root.classList.add("stay"); };
  const start = () => { hold(); new MutationObserver(hold).observe(document.documentElement, { attributes: true, attributeFilter: ["class"] }); };
  if (document.documentElement) start(); else addEventListener("DOMContentLoaded", start);
})()"""


def held(ctx: BrowserContext) -> BrowserContext:
    """A context in which the small buttons at the foot always stand."""
    ctx.add_init_script(HELD)
    return ctx


def order_sweep(pw: Playwright, base: str, langs: tuple[str, ...]) -> int:
    """On every article, in every language: the body, terms, previously, timeline entries, sources, the box, the meter, in that order."""
    posts = sorted(p.stem[11:] for p in (ROOT / "posts").glob("*.md"))
    browser = pw.chromium.launch()
    page = browser.new_page()
    problems = 0
    script = (
        "sels => sels.map(s => { const e = document.querySelector(s); "
        "return e ? e.getBoundingClientRect().top + scrollY : null; })"
    )
    for lang in langs:
        for post in posts:
            url = f"{lang}/{post}/"
            page.goto(base + url, wait_until="domcontentloaded")
            tops = page.evaluate(script, list(ORDER))
            optional = {".endmatter .previously"}
            if page.locator(".post.essay").count():  # an essay explains its terms where it uses them and tells no event (essay.py)
                optional |= {".endmatter .terms", ".endmatter .timeline"}
            missing = [s for s, t in zip(ORDER, tops, strict=True) if t is None and s not in optional]
            seen = [t for t in tops if t is not None]
            if missing or seen != sorted(seen):
                problems += 1
                sys.stdout.write(f"{url}: block order wrong or block missing: {missing or tops}\n")
    browser.close()
    return problems


def own_piece_sweep(pw: Playwright, base: str) -> int:
    """On an article page the bar offers that article, whatever was heard last elsewhere (one tap on play)."""
    posts = sorted(p.stem[11:] for p in (ROOT / "posts").glob("*.md"))
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 390, "height": 800})  # a phone: a wide screen's fresh load shows no bar
    # Before every page's scripts: a page that is left writes what it keeps, so a place set from a page would be lost.
    page.add_init_script("try { localStorage.setItem('hardfelt-listen', JSON.stringify({key: '2026-11-29/worry-or-sweep', t: 30, o: 1})) } catch {}")
    problems = 0
    for number, post in enumerate(posts, start=1):  # the stand-in manifest titles each article by its place
        page.goto(base + f"/{post}/", wait_until="load")
        try:
            page.wait_for_selector(".dk-txt b", state="attached", timeout=5000)
        except Exception:  # no audio for this article yet: no bar to check
            continue
        title = page.locator(".dk-txt b").inner_text().strip().rstrip("…")
        if f"number {number}".startswith(title.split(", ")[-1]) is False and not title.endswith(f"number {number}"):
            problems += 1
            sys.stdout.write(f"/{post}/: the bar shows {title!r}, not this article (number {number})\n")
    browser.close()
    return problems


def voice_model_sweep() -> int:
    """The voice's model (Qwen) is in the built pages of About and Otto only: the player sheets, the bar, the
    teasers and the lists are in the HTML or in listen.js and i18n.json, so a text scan covers what no page shows
    until a sheet is open."""
    problems = 0
    allowed = {"about", "team/otto"}
    for path in ROOT.rglob("*.html"):
        rel = path.relative_to(ROOT).as_posix()
        if any(rel.startswith(x) for x in ("node_modules/", ".git/")):
            continue
        page = re.sub(r"^(de|fr|zh)/", "", rel).removesuffix("/index.html")
        if page not in allowed and "Qwen" in path.read_text(encoding="utf-8"):
            problems += 1
            sys.stdout.write(f"{rel}: names the voice's model outside About and Otto's page\n")
    for name in ("listen.js",):
        if "Qwen" in (ROOT / name).read_text(encoding="utf-8"):
            problems += 1
            sys.stdout.write(f"{name}: names the voice's model\n")
    strings = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))
    for lang, table in strings.items():
        if "Qwen" in table.get("listen_by", ""):
            problems += 1
            sys.stdout.write(f"i18n.json {lang}: listen_by (the player's credit) names the model\n")
    return problems


def usage_sweep(pw: Playwright, base: str, langs: tuple[str, ...], themes: tuple[str, ...]) -> tuple[int, int]:
    """The usage box with four model ids in a cell, on an article in each language: the views checked, the problems."""
    posts = sorted(p.stem[11:] for p in (ROOT / "posts").glob("*.md"))
    if not posts:
        sys.stdout.write("usage box: no article to check it on\n")
        return 0, 1
    views = problems = 0
    browser = pw.chromium.launch()
    for theme in themes:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        ctx.add_init_script(f"try {{ localStorage.setItem('hardfelt-theme', {json.dumps(theme)}) }} catch {{}}")
        page = ctx.new_page()
        for lang in langs:
            table, count = usage_fixture(lang[1:] or "en")
            url = f"{lang}/{posts[-1]}/"
            for width in FIXTURE_WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                page.goto(base + url, wait_until="load")
                found = list(page.evaluate(USAGE_PROBE, table))
                if page.locator("section.meter-box td.model-ids .model-id").count() != count:
                    found.append(f"expected {count} model ids in the table")
                found += [f"{p['kind']}: {p['where']}" for p in page.evaluate(PROBE) if not p["kind"].startswith("warn")]
                views += 1
                problems += len(found)
                for problem in found:
                    sys.stdout.write(f"usage box with {len(FIXTURE_MODELS)} model ids, {url} {width}px {theme}: {problem}\n")
        ctx.close()
    browser.close()
    sys.stdout.write(f"usage box: {len(FIXTURE_MODELS)} model ids in a cell, {views} page views, {problems} problems\n")
    return views, problems


LANG_CODES = ("en", "de", "fr", "zh")


def wav(seconds: int) -> bytes:
    """Silence of a given length: 8 kHz, 8 bit, mono."""
    n = seconds * 8000
    head = b"RIFF" + struct.pack("<I", 36 + n) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 8000, 1, 8)
    return head + b"data" + struct.pack("<I", n) + b"\x80" * n


FIXTURES = Path(__file__).resolve().parent / "fixtures" / "listen"
# The older day of the stand-in manifest: how fast each language reads it, and its titles (invented).
OLDER_PACE = {"en": 1.0, "de": 1.12, "fr": 1.04, "zh": 0.97}
OLDER_TITLES = {
    "opening": {"en": "Opening", "de": "Auftakt", "fr": "Ouverture", "zh": "开场"},
    "closing": {"en": "Closing", "de": "Schluss", "fr": "Fin", "zh": "结尾"},
    "timeline": {"en": "Timeline", "de": "Zeitleiste", "fr": "Chronologie", "zh": "时间线"},
    "article": {
        "en": "An article with a rather long title, number {n}",
        "de": "Ein Artikel mit einem recht langen Titel, Nummer {n}",
        "fr": "Un article au titre plutôt long, numéro {n}",
        "zh": "一篇标题相当长的文章，第 {n} 篇",
    },
}


def audio_manifest() -> dict[str, object]:
    """A stand-in for /audio/latest.json (the audio is not in this repository): two days, the older with articles.

    The newer day has captions (tools/fixtures/listen: invented lines, timed against the silence) for the episode,
    with the exact starts of its parts, and for both updates. The older day's episode names a caption file that
    does not exist, and its parts have none. The older day is read at another pace in each language, as the real
    episodes are (OLDER_PACE), with every title in that language; English has no starts (they come from the parts'
    lengths), the other languages have theirs.
    """
    posts = sorted(p.stem[11:] for p in (ROOT / "posts").glob("*.md"))

    def captions(name: str) -> dict[str, object]:
        return {lang: f"/audio/fixture/{name}.{lang}.captions.json" for lang in LANG_CODES}

    def per_lang(value: object) -> dict[str, object]:
        return dict.fromkeys(LANG_CODES, value)

    def part(pid: str, kind: str, title: str, seconds: int) -> dict[str, object]:
        src = f"/audio/fixture/{seconds}.wav?part={pid}"
        return {"id": pid, "kind": kind, "title": per_lang(title), "seconds": per_lang(seconds), "src": per_lang(src)}

    def edition(day: str, parts: list[dict[str, object]], extra: dict[str, object]) -> dict[str, object]:
        seconds = sum(int(p["seconds"]["en"]) for p in parts) + 2  # type: ignore[index]
        return {
            "date": day,
            "src": per_lang(f"/audio/fixture/{seconds}.wav?episode={day}"),
            "seconds": per_lang(seconds),
            "parts": parts,
            "text": {p["id"]: per_lang("A line read aloud.\nAnother line.") for p in parts},
        } | extra

    frame = [part("opening", "opening", "Opening", 2), part("closing", "closing", "Closing", 2)]
    updates = [part("worry-or-sweep", "wos", "Worry or Sweep", 140), part("timeline", "timeline", "Timeline", 58)]
    articles = [part(slug, "article", f"An article with a rather long title, number {i + 1}", 240) for i, slug in enumerate(posts)]

    def paced(p: dict[str, object], number: int) -> dict[str, object]:
        seconds = {lang: round(int(p["seconds"]["en"]) * pace) for lang, pace in OLDER_PACE.items()}  # type: ignore[index]
        names = OLDER_TITLES.get(str(p["kind"]))
        title = {lang: names[lang].format(n=number) for lang in LANG_CODES} if names else p["title"]
        src = {lang: f"/audio/fixture/{seconds[lang]}.wav?part={p['id']}" for lang in LANG_CODES}
        return p | {"title": title, "seconds": seconds, "src": src}

    older = [paced(p, i - 2) for i, p in enumerate([frame[0], *updates, *articles, frame[1]])]
    lengths = {lang: [int(p["seconds"][lang]) for p in older] for lang in LANG_CODES}  # type: ignore[index]
    total = {lang: sum(lengths[lang]) + 2 for lang in LANG_CODES}
    older_extra = {
        "captions": captions("missing"),
        "seconds": total,
        "src": {lang: f"/audio/fixture/{total[lang]}.wav?episode=2026-11-29" for lang in LANG_CODES},
        "starts": {lang: [sum(lengths[lang][:i]) for i in range(len(older))] for lang in LANG_CODES if lang != "en"},
    }
    spoken = [p | {"captions": captions(str(p["id"]))} for p in updates]
    starts = [p["s"] for p in json.loads((FIXTURES / "episode.en.json").read_text(encoding="utf-8"))["parts"]]
    return {
        "voice": "AI-generated",
        "editions": [
            edition("2026-12-05", [frame[0], *spoken, frame[1]], {"captions": captions("episode"), "starts": per_lang(starts)}),
            edition("2026-11-29", older, older_extra),
        ],
    }


class Quiet(http.server.SimpleHTTPRequestHandler):
    """A static server that does not log every request, and that stands in for the audio Worker under /audio/."""

    def log_message(self, *_: object) -> None:
        """Say nothing."""

    def page(self, path: str) -> Path | None:
        """The built page a path names, if it names one."""
        target = Path(self.translate_path(path))
        target = target / "index.html" if target.is_dir() else target
        return target if target.suffix == ".html" and target.is_file() else None

    def do_GET(self) -> None:
        """Serve the stand-in manifest and silent audio with Range requests (WebKit needs them); else the files."""
        path = self.path.split("?", maxsplit=1)[0]
        if path == "/audio/latest.json":
            body, kind = json.dumps(audio_manifest()).encode(), "application/json"
        elif path == "/likes":
            body, kind = b'{"likes": {}}', "application/json"
        elif m := re.fullmatch(r"/audio/fixture/(\d{1,4})\.wav", path):
            body, kind = wav(int(m.group(1))), "audio/wav"
        elif m := re.fullmatch(r"/audio/fixture/([a-z-]+\.[a-z]{2})\.captions\.json", path):
            fixture = FIXTURES / f"{m.group(1)}.json"
            if not fixture.is_file():
                self.send_error(404)
                return
            body, kind = fixture.read_bytes(), "application/json"
        elif (page := self.page(path)) is not None:
            # WebKit applies upgrade-insecure-requests to a local http server too; the rest of the CSP stays in force.
            body, kind = page.read_bytes().replace(b"; upgrade-insecure-requests", b""), "text/html; charset=utf-8"
        else:
            super().do_GET()
            return
        start, end = 0, len(body) - 1
        if span := re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "")):
            if span.group(1):
                start, end = int(span.group(1)), min(int(span.group(2) or end), end)
            elif span.group(2):
                start = max(0, len(body) - int(span.group(2)))
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(body)}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        self.wfile.write(body[start : end + 1])


class Server(http.server.ThreadingHTTPServer):
    """A local server that does not report a browser closing a connection early."""

    def handle_error(self, *_: object) -> None:
        """Say nothing: an aborted image download is not a layout problem."""


# Runs in the page: the player's controls that are too small to touch, and its text that is too faint to read.
LISTEN_PROBE = r"""
() => {
  const problems = [];
  const shown = (el) => {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && !el.closest("[hidden], details:not([open]) > :not(summary)");
  };
  const name = (el) => el.tagName.toLowerCase() + "." + [...el.classList].join(".");
  const scope = ".otto-slot, .listen-index, .dock, dialog.sheet[open], .eps";
  for (const root of document.querySelectorAll(scope)) {
    for (const el of root.querySelectorAll("button, select, input, summary, .sheet-foot > a")) {
      if (!shown(el) || el.getAttribute("aria-hidden") === "true") continue;
      const r = el.getBoundingClientRect();
      if (r.height < 47.5 || r.width < 47.5) problems.push(`target ${Math.round(r.width)}x${Math.round(r.height)}: ${name(el)}`);
      if (el.tagName === "BUTTON" && !(el.getAttribute("aria-label") || el.textContent.trim())) problems.push(`no name: ${name(el)}`);
    }
    const lum = (c) => {
      const [r, g, b] = c.map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const rgb = (text) => {
      const probe = document.createElement("canvas").getContext("2d");
      probe.fillStyle = "#000"; probe.fillStyle = text; probe.fillRect(0, 0, 1, 1);
      return [...probe.getImageData(0, 0, 1, 1).data];
    };
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      const el = n.parentElement;
      if (!n.textContent.trim() || !shown(el) || el.closest(".vh, option")) continue;
      const ink = rgb(getComputedStyle(el).color);
      let under = null;
      for (let e = el; e && !under; e = e.parentElement) {
        const c = rgb(getComputedStyle(e).backgroundColor);
        if (c[3] === 255) under = c;
      }
      under = under || rgb(getComputedStyle(document.documentElement).backgroundColor);
      const a = lum(ink), b = lum(under);
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      if (ratio < 4.5) problems.push(`contrast ${ratio.toFixed(2)}: ${name(el)}`);
    }
  }
  // The collapse button keeps clear of the sheet's top edge and right edge (the rounded corner never clips it).
  const sheet = document.querySelector("dialog.sheet[open]"), close = sheet && sheet.querySelector(".sheet-close");
  if (close) {
    const s = sheet.getBoundingClientRect(), b = close.getBoundingClientRect();
    if (b.top - s.top < 10) problems.push(`the collapse button is ${Math.round(b.top - s.top)} px under the sheet's top edge`);
    if (s.right - b.right < 10) problems.push(`the collapse button is ${Math.round(s.right - b.right)} px from the sheet's right edge`);
    if (b.width < 47.5 || b.height < 47.5) problems.push("the collapse button is under 48 px");
  }
  return [...new Set(problems)];
}
"""
AUDIO = "document.querySelector('.dock audio')"
PLAYING = f"() => !{AUDIO}.paused && {AUDIO}.currentTime > 0.2"


def listen_phone(page: Page, base: str, say: Callable[[str], None]) -> None:  # noqa: C901, PLR0915
    """The player on a phone: the tags, the bar, the sheet, one thing at a time, the place and speed remembered."""

    def expect(what: str, ok: object) -> None:
        if not ok:
            say(what)

    def probe(where: str) -> None:
        for problem in page.evaluate(LISTEN_PROBE):
            say(f"{where}: {problem}")

    page.goto(base + "/", wait_until="load")
    page.wait_for_selector(".dock:not([hidden])")
    tags = page.locator(".otto-slot:not([hidden]) .otto-tag")
    expect("home: a tag on the lead, a card, Worry or Sweep and the timeline", tags.count() >= 4)
    expect("home: the idle bar offers today's episode", page.locator(".dock").get_attribute("data-state") == "idle")
    banner, bar = page.locator(".consent").bounding_box(), page.locator(".dock").bounding_box()
    expect("home: the small player sits just above the consent banner", banner and bar and 0 <= banner["y"] - bar["y"] - bar["height"] <= 16)
    room = page.evaluate("parseFloat(getComputedStyle(document.querySelector('.colophon')).paddingBottom)")
    expect("home: the page ends with room for the bar", bar and room >= bar["height"] - 1)
    probe("home idle")
    wos, line = page.locator("[data-listen-tag='worry-or-sweep'] .otto-tag"), page.locator("[data-listen-tag='timeline'] .otto-tag")
    start = page.url

    def fold() -> None:
        """A phone's play opens the full player; put it away to reach the page again."""
        page.wait_for_selector("dialog.sheet[open]")
        page.keyboard.press("Escape")
        page.wait_for_selector("dialog.sheet:not([open])", state="attached")

    wos.tap()
    page.wait_for_function(PLAYING)
    expect("tag: a tap plays in place, no navigation, and opens the full player", page.url == start and page.evaluate("document.querySelector('dialog.sheet').open"))
    fold()
    page.wait_for_function("() => document.querySelector('.dock').dataset.state === 'playing'")
    expect("tag: Pause while playing", wos.get_attribute("data-state") == "playing" and wos.get_attribute("aria-label"))
    expect("bar: the mini-player while playing", page.locator(".dock").get_attribute("data-state") == "playing")
    probe("home playing")
    page.wait_for_function(f"() => {AUDIO}.currentTime > 1.3")
    line.tap()
    fold()
    page.wait_for_function(f"() => {AUDIO}.currentSrc.includes('episode=2026-12-05') && !{AUDIO}.paused && {AUDIO}.currentTime > {TIMELINE_AT}")
    expect("one at a time: the second tag plays its part of the same episode, the first is idle", line.get_attribute("data-state") == "playing" and wos.get_attribute("data-state") == "idle")
    expect("one at a time: one audio element, without controls", page.evaluate("document.querySelectorAll('audio').length === 1 && !document.querySelector('audio').controls"))
    wos.tap()
    fold()
    page.wait_for_function(f"() => {AUDIO}.currentSrc.includes('episode=2026-12-05') && !{AUDIO}.paused && {AUDIO}.currentTime < {TIMELINE_AT}")
    expect("one at a time: the first tag plays from its part's start, the second stopped in turn", line.get_attribute("data-state") != "playing" and wos.get_attribute("data-state") == "playing")
    # The full player: a dialog from the foot.
    page.locator(".dk-main").tap()
    page.wait_for_selector("dialog.sheet[open]")
    expect("sheet: the focus moves in", page.evaluate("document.querySelector('dialog.sheet').contains(document.activeElement)"))
    probe("sheet")
    before = page.evaluate(f"{AUDIO}.currentTime")
    page.keyboard.press("l")
    page.wait_for_function(f"() => {AUDIO}.currentTime > {before + 25}")
    page.keyboard.press("j")
    page.wait_for_function(f"() => {AUDIO}.currentTime < {before + 25}")
    page.keyboard.press("k")
    page.wait_for_function(f"() => {AUDIO}.paused")
    page.keyboard.press("k")
    page.wait_for_function(f"() => !{AUDIO}.paused")
    page.locator("dialog.sheet select").select_option("1.5")
    expect("sheet: the speed is set", page.evaluate(f"{AUDIO}.playbackRate") == 1.5)
    page.locator("dialog.sheet input").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.sheet:not([open])", state="attached")
    page.wait_for_function("() => document.activeElement.classList.contains('dk-main')")  # the focus is back
    expect("sheet: closing leaves the audio alone", not page.evaluate(f"{AUDIO}.paused"))
    page.keyboard.press("k")
    page.wait_for_function(f"() => {AUDIO}.paused")
    place = page.evaluate(f"{AUDIO}.currentTime")
    expect("bar: Resume with the place when paused", page.locator(".dk-play").get_attribute("data-state") == "paused")
    # Another page: stopped, back in the bar, one tap from going on, at the same speed.
    page.goto(base + "/listen/", wait_until="load")
    page.wait_for_selector(".dock:not([hidden])")
    expect("page change: the bar comes back paused", page.locator(".dock").get_attribute("data-state") == "paused" and page.evaluate(f"{AUDIO}.paused"))
    probe("listen page")
    page.locator(".dk-main").tap()
    page.wait_for_function(PLAYING)
    now = page.evaluate(f"[{AUDIO}.currentTime, {AUDIO}.playbackRate]")
    expect("page change: it goes on where it was, at the kept speed", abs(now[0] - place) < 4 and now[1] == 1.5)
    fold()
    # /listen/: the newest episode open, the older folded; what is inside; every part a trigger that plays the episode from there.
    folds = page.evaluate("[...document.querySelectorAll('.ep')].map(e => e.querySelector('details').open)")
    expect("listen: the newest episode open, the older folded", folds == [True, False])
    expect("listen: no chips, no Read along", not page.locator(".ep-chip, .ep-inside, .listen-fold:not(:has(.ep-toc))").count())
    row = page.locator(".ep-toc button").nth(1)
    row.tap()
    page.wait_for_function(f"() => {AUDIO}.currentSrc.includes('episode=2026-12-05') && !{AUDIO}.paused && {AUDIO}.currentTime > {TIMELINE_AT}")
    expect("a part's row plays the episode from the part's start", row.get_attribute("data-state") == "playing")
    fold()
    page.evaluate(f"{AUDIO}.currentTime = {TIMELINE_AT + 40}")
    page.wait_for_function("() => document.querySelector('.dk-txt b').textContent !== ''")
    page.evaluate(f"{AUDIO}.currentTime = {AUDIO}.duration - 0.6")
    page.wait_for_function("() => document.querySelector('.dock').dataset.state === 'idle'")
    expect("the end of the episode, not of the part, stops it and the row is idle again", page.evaluate(f"{AUDIO}.ended") and row.get_attribute("data-state") == "idle")
    episode = page.locator(".ep .ep-top .fb").first
    episode.tap()
    page.wait_for_function(f"() => {AUDIO}.currentSrc.includes('episode=') && !{AUDIO}.paused && {AUDIO}.currentTime > 0.2")
    fold()
    first = page.locator(".dk-txt b").inner_text()
    page.evaluate(f"{AUDIO}.currentTime = {AUDIO}.duration / 2")
    page.wait_for_function(f"() => document.querySelector('.dk-txt b').textContent !== {json.dumps(first)}")
    probe("listen page playing")
    episode.tap()
    page.wait_for_function(f"() => {AUDIO}.paused")


def listen_wide(page: Page, base: str, say: Callable[[str], None]) -> None:
    """The player on a wide screen: no idle bar; a strip whenever something plays or is paused with its place kept,
    also beside the page's own listen box, whichever trigger started it; gone again at the end."""
    strip = page.locator(".dock")

    def shown(what: str, state: str) -> None:
        page.wait_for_function(f"() => document.querySelector('.dock').dataset.state === {json.dumps(state)}")
        box = strip.bounding_box() if strip.is_visible() else None
        if not box or box["width"] > 640 or box["y"] + box["height"] > 900:
            say(f"wide: no strip the width of the text after {what} ({box}, sheet open: {page.evaluate('document.querySelector(\"dialog.sheet\").open')})")

    page.goto(base + "/", wait_until="load")
    page.wait_for_selector(".otto-slot:not([hidden])")
    if strip.is_visible():
        say("wide: an idle bar")
    # The front page's one episode entry, the hero tag: the strip shows although the tag is in view, and covers none of it.
    ring = page.locator("[data-listen-tag='episode'] .otto-tag")
    ring.click()
    page.wait_for_function(PLAYING)
    shown("play on the front page's hero tag", "playing")
    apart = """() => {
      const a = document.querySelector('.dock').getBoundingClientRect();
      const b = document.querySelector("[data-listen-tag='episode']").getBoundingClientRect();
      return b.bottom > 0 && b.top < innerHeight && (a.top >= b.bottom || b.top >= a.bottom);
    }"""
    if not page.evaluate(apart):
        say("wide: the strip covers the hero tag that started it")
    page.wait_for_function(f"() => {AUDIO}.currentTime > 1.3")
    ring.click()
    page.wait_for_function(f"() => {AUDIO}.paused")
    shown("pausing on the hero tag", "paused")
    page.locator("[data-listen-tag='worry-or-sweep'] .otto-tag").click()
    page.wait_for_function(f"() => {AUDIO}.currentSrc.includes('episode=2026-12-05') && !{AUDIO}.paused && {AUDIO}.currentTime > 2.5")
    shown("play on a teaser's tag", "playing")
    page.locator(".dk-main").click()
    page.wait_for_selector("dialog.sheet[open]")
    if strip.is_visible():
        say("wide: the strip under the open player")
    for problem in page.evaluate(LISTEN_PROBE):
        say(f"wide player: {problem}")
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.sheet:not([open])", state="attached")
    page.wait_for_function("() => document.activeElement.classList.contains('dk-main')")  # the focus is back
    # The focus is back at once, the dialog's close event only a frame later: leave when the collapse is kept.
    page.wait_for_function("() => JSON.parse(localStorage.getItem('hardfelt-listen') || '{}').o === 0")
    # Another page, whose own tag is what was playing: the strip is back at once, paused with the place.
    page.wait_for_function(f"() => {AUDIO}.currentTime > 2.3")
    page.goto(base + "/worry-or-sweep/", wait_until="load")
    page.wait_for_selector(".otto-slot:not([hidden])")
    shown("a page change, beside the page's own tag", "paused")
    page.locator("[data-listen-tag='worry-or-sweep']:not([hidden]) .otto-tag").first.click()
    page.wait_for_function(PLAYING)
    shown("play on a page's own tag", "playing")
    # A part's row on /listen/, and the end of it: no strip when nothing is in the player.
    page.goto(base + "/listen/", wait_until="load")
    page.wait_for_selector(".ep-toc button")
    page.locator(".ep-toc button").nth(1).click()
    page.wait_for_function(f"() => {AUDIO}.currentSrc.includes('episode=2026-12-05') && !{AUDIO}.paused && {AUDIO}.currentTime > {TIMELINE_AT}")
    shown("play on a part's row", "playing")
    page.evaluate(f"{AUDIO}.currentTime = {AUDIO}.duration - 0.6")
    page.wait_for_function("() => document.querySelector('.dock').dataset.state === 'idle'")
    if strip.is_visible():
        say("wide: a strip after the end, with nothing in the player")


# The text as it is read. In the page: is the one cue marked the one the audio is in, with all before it dimmed?
IN_STEP = f"""() => {{
  const t = {AUDIO}.currentTime, cues = [...document.querySelectorAll('.cue')];
  const now = document.querySelectorAll('.cue[aria-current]');
  if (now.length !== 1) return false;
  const i = cues.indexOf(now[0]), next = cues[i + 1] ? Number(cues[i + 1].dataset.s) : Infinity;
  return Number(cues[i].dataset.s) <= t + 0.05 && t < next + 0.35 && cues.every((c, n) => c.classList.contains('past') === (n < i));
}}"""
# Is the cue being read in the middle of the panel (or the panel at an end of its list)?
CENTRED = """() => {
  const box = document.querySelector('.cc-scroll'), cue = document.querySelector('.cue[aria-current]');
  if (!box || !cue) return false;
  const middle = cue.offsetTop - (box.clientHeight - cue.offsetHeight) / 2;
  const want = Math.max(0, Math.min(box.scrollHeight - box.clientHeight, middle));
  return Math.abs(box.scrollTop - want) < 6;
}"""
# The bar's one line: shown, on one line, and a piece of the cue being read.
BAR_LINE = f"""() => {{
  const line = document.querySelector('.dk-cc'), cues = [...document.querySelectorAll('.cue')];
  if (!line || line.hidden || !line.textContent.trim() || line.scrollWidth > line.clientWidth + 1) return false;
  if (line.getBoundingClientRect().height > 2 * parseFloat(getComputedStyle(line).fontSize)) return false;
  const t = {AUDIO}.currentTime, read = cues.filter(c => Number(c.dataset.s) <= t + 0.05).pop();
  return !!read && read.textContent.includes(line.textContent.trim());
}}"""
# The older flows below start from a collapsed player and the captions off; listen_defaults checks the defaults.
COLLAPSED = (
    "try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1');"
    " localStorage.setItem('hardfelt-listen', '{\"key\":\"-\",\"t\":0,\"o\":0}'); localStorage.setItem('hardfelt-listen-text', '0') } } catch {}"
)
TIMELINE_AT = 143  # where the timeline starts in the newer day's episode (tools/fixtures/listen/episode.en.json)
SHEET = "(() => { const r = document.querySelector('dialog.sheet').getBoundingClientRect(); return [r.top, r.height, r.bottom]; })()"
PAGE_HELD = "getComputedStyle(document.documentElement).overflowY === 'hidden'"


def listen_text(page: Page, base: str, say: Callable[[str], None], *, phone: bool) -> None:  # noqa: C901, PLR0915
    """The text as it is read: the toggle, the panel that follows the audio, a tap on a cue, Follow, the bar's line."""
    press = (lambda target: target.tap()) if phone else (lambda target: target.click())
    asked: list[str] = []
    page.on("request", lambda r: asked.append(r.url) if "captions.json" in r.url else None)

    def expect(what: str, ok: object) -> None:
        if not ok:
            say(f"text: {what}")

    def soon(what: str, script: str) -> None:
        try:
            page.wait_for_function(script, timeout=6000)
        except PlaywrightError:
            say(f"text: {what}")

    def show() -> None:
        """The full player: open already when a phone's play opened it, else from the bar."""
        if not page.locator("dialog.sheet[open]").count():
            press(page.locator(".dk-main"))
        page.wait_for_selector("dialog.sheet[open]")

    def seek(seconds: float) -> None:
        page.evaluate(f"{AUDIO}.currentTime = {seconds}")

    # The page being left would write what it plays into the store as it goes: mute it first.
    page.evaluate("addEventListener('pagehide', (e) => e.stopImmediatePropagation(), true)")
    page.evaluate("localStorage.setItem('hardfelt-listen', '{\"key\":\"-\",\"t\":0,\"o\":0}'); localStorage.setItem('hardfelt-listen-text', '0'); localStorage.removeItem('hardfelt-listen-rate')")
    page.goto(base + "/", wait_until="load")
    page.wait_for_selector(".otto-slot:not([hidden])")
    press(page.locator("[data-listen-tag='worry-or-sweep'] .otto-tag"))
    page.wait_for_function(PLAYING)
    height = page.viewport_size["height"]  # type: ignore[index]
    if phone:  # a phone's play opens the player; fold it to see the bar on its own
        page.wait_for_selector("dialog.sheet[open]")
        page.keyboard.press("Escape")
        page.wait_for_selector("dialog.sheet:not([open])", state="attached")
    # Off until asked for: nothing fetched, nothing on the bar.
    expect("no line on the bar and no file fetched before it is asked for", not asked and not page.locator(".dk-cc").is_visible())
    show()
    toggle = page.locator(".cc-btn")
    expect("the toggle shows for what has captions, not pressed", toggle.is_visible() and toggle.get_attribute("aria-pressed") == "false")
    expect("no panel before it is asked for", not page.locator(".cc").is_visible())
    plain = page.evaluate(SHEET)
    press(toggle)
    page.wait_for_selector(".cue[aria-current]")
    expect("the toggle is pressed and remembered", toggle.get_attribute("aria-pressed") == "true" and page.evaluate("localStorage.getItem('hardfelt-listen-text')") is None)
    expect("one caption file fetched, of the episode that plays", len(asked) == 1 and "episode.en" in asked[0])
    tall = page.evaluate(SHEET)
    expect("the player grows for the panel", phone or tall[1] > plain[1] + 90)
    expect("the player stays on the screen", tall[0] >= 0 and tall[2] <= height + 1)
    if phone:
        expect("the sheet takes 90% of a phone's screen at least", tall[1] >= 0.9 * height)
        expect("the page behind the sheet does not scroll", page.evaluate(PAGE_HELD))
    else:
        expect("the panel takes at most 40% of a wide screen", page.evaluate("document.querySelector('.cc-scroll').clientHeight") <= 0.4 * height + 1)
        expect("the page stays scrollable beside the player", not page.evaluate(PAGE_HELD))
    expect("the panel scrolls, the player does not", page.evaluate("(() => { const b = document.querySelector('.cc-scroll'), s = document.querySelector('dialog.sheet'); return b.scrollHeight > b.clientHeight + 40 && s.scrollHeight <= s.clientHeight + 1; })()"))
    expect("cues are buttons in a list, not announced one by one", page.evaluate("document.querySelectorAll('ol.cc-list > li > button.cue').length > 10 && !document.querySelector('.cc [aria-live], .dk-cc[aria-live]') && document.querySelector('.dk-cc').getAttribute('aria-hidden') === 'true'"))
    for problem in page.evaluate(LISTEN_PROBE):
        say(f"text: {problem}")
    # The marked cue keeps up: playing, after a jump, at double speed, after J, and paused.
    scrolled = page.evaluate("scrollY")
    soon("the cue being read is marked", IN_STEP)
    seek(70)
    soon("the mark follows a jump", IN_STEP)
    soon("the cue being read comes to the middle", CENTRED)
    page.locator("dialog.sheet select").select_option("2")
    page.wait_for_function(f"() => {AUDIO}.currentTime > 76")
    soon("the mark keeps up at double speed", IN_STEP)
    soon("the panel keeps up at double speed", CENTRED)
    page.locator("dialog.sheet select").select_option("1")
    page.keyboard.press("j")
    soon("the mark follows J", IN_STEP)
    expect("following the audio scrolls the panel, never the page", page.evaluate("scrollY") == scrolled)
    # A tap on a cue plays from there.
    target = page.evaluate("[...document.querySelectorAll('.cue')].indexOf(document.querySelector('.cue[aria-current]')) + 4")
    cue = page.locator(".cue").nth(target)
    at = float(cue.get_attribute("data-s") or 0)
    press(cue)
    soon("a tap on a cue plays from that cue", f"() => {{ const t = {AUDIO}.currentTime; return t >= {at} && t < {at + 2} && !{AUDIO}.paused && document.querySelectorAll('.cue')[{target}].getAttribute('aria-current') === 'true'; }}")
    press(page.locator(".pl-play"))
    page.wait_for_function(f"() => {AUDIO}.paused")
    first = page.locator(".cue").nth(2)
    press(first)
    soon("a tap on a cue while paused moves the mark and stays paused", f"() => {AUDIO}.paused && document.querySelectorAll('.cue')[2].getAttribute('aria-current') === 'true' && document.querySelectorAll('.cue.past').length === 2")
    press(page.locator(".pl-play"))
    page.wait_for_function(f"() => !{AUDIO}.paused")
    # The reader scrolls: the panel stops following and offers Follow; Follow takes it back.
    pill = page.locator(".cc-follow")
    expect("no Follow while the panel follows", not pill.is_visible())
    # One Tab stop for the whole text, at the cue being read; the arrows walk the cues, Enter plays from one.
    soon("one Tab stop in the text, at the cue being read", "() => { const all = document.querySelectorAll('.cue[tabindex=\"0\"]'); return all.length === 1 && all[0].getAttribute('aria-current') === 'true'; }")
    if not phone:
        page.locator(".cue[aria-current]").focus()
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")
        walked = page.evaluate("(() => { const cues = [...document.querySelectorAll('.cue')], a = document.activeElement; return [cues.indexOf(a), Number(a.dataset.s || -1), a.tabIndex]; })()")
        expect("Down walks the cues and holds the panel", walked[0] >= 2 and walked[2] == 0 and pill.is_visible())
        page.keyboard.press("Enter")
        soon("Enter on a cue plays from it and follows again", f"() => {{ const t = {AUDIO}.currentTime; return t >= {walked[1]} && t < {walked[1] + 2} && document.querySelector('.cc-follow').hidden; }}")
    seek(100)
    soon("the mark follows a jump", IN_STEP)
    soon("the cue being read comes to the middle", CENTRED)
    page.evaluate("(() => { const b = document.querySelector('.cc-scroll'); b.dispatchEvent(new WheelEvent('wheel', {deltaY: -400, bubbles: true})); b.scrollTop = 0; })()")
    expect("Follow shows once the reader scrolls the panel", pill.is_visible())
    seek(120)
    soon("the mark goes on while the panel is held", IN_STEP)
    page.wait_for_timeout(500)
    expect("a held panel stays where the reader put it", page.evaluate("document.querySelector('.cc-scroll').scrollTop") < 4)
    for problem in page.evaluate(LISTEN_PROBE):
        say(f"text, held: {problem}")
    press(pill)
    soon("Follow takes the panel back to the cue being read", CENTRED)
    expect("Follow goes away once followed", not pill.is_visible())
    # A reader who asked for less motion: the panel jumps, it does not glide.
    page.emulate_media(reduced_motion="reduce")
    seek(30)
    page.wait_for_function(IN_STEP)
    page.wait_for_timeout(60)
    expect("less motion: the panel jumps to the cue", page.evaluate(CENTRED))
    page.emulate_media(reduced_motion="no-preference")
    # Closed: the page scrolls again, and the bar says the line being read.
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.sheet:not([open])", state="attached")
    expect("the page scrolls again once the player is closed", not page.evaluate(PAGE_HELD))
    soon("the bar shows one line of the cue being read", BAR_LINE)
    seek(64)
    soon("the bar's line follows a jump", BAR_LINE)
    for problem in page.evaluate(LISTEN_PROBE):
        say(f"text, bar: {problem}")
    room = page.evaluate("[parseFloat(getComputedStyle(document.querySelector('.colophon')).paddingBottom), document.querySelector('.dock').offsetHeight]")
    expect("the page ends with room for the taller bar", room[0] >= room[1] - 1)
    # Another page: remembered, and fetched again only once it plays. An episode: its parts as sewn labels.
    page.goto(base + "/listen/", wait_until="load")
    page.wait_for_selector(".ep-toc button")
    asked.clear()
    expect("after a page change nothing is fetched while paused", not asked and not page.locator(".dk-cc").is_visible())
    press(page.locator(".ep .ep-top .fb").first)
    page.wait_for_function(f"() => {AUDIO}.currentSrc.includes('episode=2026-12-05') && !{AUDIO}.paused && {AUDIO}.currentTime > 0.2")
    soon("remembered: the bar's line comes with the next thing played", BAR_LINE)
    expect("the episode's own caption file", len(asked) == 1 and "episode.en" in asked[0])
    show()
    soon("an episode's text opens at the cue being read", IN_STEP)
    labels = page.evaluate("[...document.querySelectorAll('.cc-part .pl-tag')].map(e => e.textContent)")
    expect("an episode's text names its parts", labels == ["Opening", "Worry or Sweep", "Timeline", "Closing"])
    seek(150)
    soon("the mark follows into the next part", IN_STEP)
    soon("the player names the part the cue is in", "() => document.querySelector('.pl-part b').textContent === 'Timeline' && document.querySelector('.cue[aria-current]').parentElement.previousElementSibling !== null")
    knots = page.evaluate("[...document.querySelectorAll('.knots i')].map(i => parseFloat(i.style.getPropertyValue('--at')))")
    expect("the knots sit at the parts' exact starts", len(knots) == 3 and abs(knots[1] - 143 / 204 * 100) < 0.2)
    for problem in page.evaluate(LISTEN_PROBE):
        say(f"text, episode: {problem}")
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.sheet:not([open])", state="attached")
    # A caption file that is not there: nothing shows, no error, and the audio plays on.
    press(page.locator(".ep .ep-top .fb").nth(1))
    page.wait_for_function(f"() => {AUDIO}.currentSrc.includes('episode=2026-11-29') && !{AUDIO}.paused && {AUDIO}.currentTime > 0.2")
    show()
    soon("a missing file is said nowhere: no toggle, panel or note", "() => document.querySelectorAll('.cc-btn:not([hidden]), .cc:not([hidden])').length === 0")
    expect("a missing file leaves the audio playing and the bar without a line", not page.evaluate(f"{AUDIO}.paused") and not page.locator(".dk-cc").is_visible())
    for problem in page.evaluate(LISTEN_PROBE):
        say(f"text, missing: {problem}")
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.sheet:not([open])", state="attached")
    # What has no captions has no toggle.
    page.locator(".ep").nth(1).locator("details summary").first.click()
    press(page.locator(".ep").nth(1).locator(".ep-toc button").last)
    page.wait_for_function(f"() => {AUDIO}.currentSrc.includes('episode=2026-11-29') && !{AUDIO}.paused && {AUDIO}.currentTime > 0.2")
    show()
    expect("no toggle, panel or line for what has no captions", not page.locator(".cc-btn, .cc, .dk-cc").filter(visible=True).count())
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.sheet:not([open])", state="attached")
    # Off again: the panel and the bar's line go, the player is its old size.
    press(page.locator(".ep-toc button").first)
    page.wait_for_function(f"() => {AUDIO}.currentSrc.includes('episode=2026-12-05') && !{AUDIO}.paused && {AUDIO}.currentTime > 0.2")
    show()
    page.wait_for_selector(".cue[aria-current]")
    press(toggle)
    small = page.evaluate(SHEET)
    expect("off: no panel, the player its old size, the choice kept", not page.locator(".cc").is_visible() and abs(small[1] - plain[1]) < 2 and page.evaluate("localStorage.getItem('hardfelt-listen-text')") == "0")
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.sheet:not([open])", state="attached")
    expect("off: no line on the bar", not page.locator(".dk-cc").is_visible())
    press(page.locator(".dk-play"))
    page.wait_for_function(f"() => {AUDIO}.paused")


def stuck(error: BaseException) -> str:
    """The line of this file a step of the sweep did not get past."""
    lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == __file__]
    return "line " + ", from ".join(str(n) for n in reversed(lines[-2:])) if lines else "an unknown line"


def console_error(message: ConsoleMessage) -> bool:
    """An error in the console that is the site's: the browser's own line for the caption file left out on purpose is not."""
    return message.type == "error" and "missing." not in str(message.location.get("url", ""))


# In the page: what is fixed to the foot and shows, with its bottom edge and the bottom of what the browser draws.
FOOT = """() => {
  const view = window.visualViewport, drawn = view.offsetTop + view.height;
  const out = {drawn, lift: getComputedStyle(document.documentElement).getPropertyValue('--vv-lift').trim(), low: [], odd: []};
  for (const el of document.querySelectorAll('.dock, .consent, dialog.sheet[open], .dk-play, .dk-main, .pl-play')) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0 && r.bottom > drawn + 0.5) out.low.push(el.className + ' ' + Math.round(r.bottom - drawn));
  }
  // Fixed means fixed to the viewport only while no ancestor makes itself the containing block.
  const dock = document.querySelector('.dock');
  if (dock.parentElement !== document.body) out.odd.push('the bar is not a child of body');
  for (const el of [document.body, document.documentElement]) {
    const cs = getComputedStyle(el);
    for (const name of ['transform', 'filter', 'backdropFilter', 'perspective', 'contain', 'willChange', 'containerType']) {
      if (cs[name] && !['none', 'auto', 'normal'].includes(cs[name])) out.odd.push(el.tagName + ' ' + name + ' ' + cs[name]);
    }
  }
  return out;
}"""
# Before the page's scripts: a visual viewport the test can make shorter than the layout viewport, as a phone's
# browser does when it draws less than it lays out (window.__short pixels less), zoomed (__scale) or not.
SHORT_VIEW = """(() => {
  const real = window.visualViewport, fake = new EventTarget();
  window.__short = window.__atStart || 0; window.__scale = 1;
  for (const name of ['offsetLeft', 'offsetTop', 'pageLeft', 'pageTop', 'width']) Object.defineProperty(fake, name, {get: () => real[name]});
  Object.defineProperty(fake, 'height', {get: () => real.height - window.__short});
  Object.defineProperty(fake, 'scale', {get: () => window.__scale});
  Object.defineProperty(window, 'visualViewport', {get: () => fake, configurable: true});
  window.__view = (short, scale) => { window.__short = short; window.__scale = scale || 1; fake.dispatchEvent(new Event('resize')); };
})()"""
LIFT = "() => getComputedStyle(document.documentElement).getPropertyValue('--vv-lift').trim()"


def listen_foot(pw: Playwright, base: str, say: Callable[[str], None], only: str | None = None) -> None:
    """The bar, the full player and the consent banner stay above the browser's own bars.

    On an iPhone in WebKit and a phone in Chromium: nothing fixed to the foot reaches below what the browser draws,
    idle, playing and with the full player open, and nothing makes the bar's "fixed" mean anything but the viewport.
    Then with a visual viewport 37 px shorter than the layout viewport (Safari on iOS 26 cutting fixed content off
    at its bottom toolbar): everything is raised by those 37 px, and not while zoomed in or with a keyboard up.
    """
    for engine, device in (("webkit", "iPhone 15 Pro"), ("chromium", "Pixel 7")):
        if only not in (None, engine):
            continue
        browser = getattr(pw, engine).launch()
        for short in (False, True) if engine == "webkit" else (False,):  # only Safari is ever lifted (listen.js)
            where = f"foot {engine} {device}{', a short visual viewport' if short else ''}"
            ctx = held(browser.new_context(**pw.devices[device]))
            if short:
                ctx.add_init_script(SHORT_VIEW)
            page = ctx.new_page()
            page.set_default_timeout(15000)
            page.on("pageerror", lambda e, where=where: say(f"{where}: script error: {str(e)[:200]}"))

            def check(when: str, lift: str, page: Page = page, where: str = where, *, left: bool = False) -> None:
                page.wait_for_function(f"() => ({LIFT})() === {json.dumps(lift)}")
                page.wait_for_timeout(100)
                foot = page.evaluate(FOOT)
                for low in [] if left else foot["low"]:
                    say(f"{where}, {when}: below what the browser draws: {low}")
                for odd in foot["odd"]:
                    say(f"{where}, {when}: {odd}")

            try:
                page.goto(base + "/", wait_until="load")
                page.wait_for_selector(".dock:not([hidden])")
                if short:
                    page.evaluate("window.__view(37)")
                lift = "37px" if short else "0px"
                check("idle, with the consent banner", lift)
                page.locator(".consent button").last.tap()
                page.wait_for_selector(".consent", state="hidden")
                check("idle", lift)
                page.locator("[data-listen-tag='worry-or-sweep'] .otto-tag").tap()
                page.wait_for_function(PLAYING)
                page.wait_for_selector("dialog.sheet[open]")
                check("the full player", lift)
                page.keyboard.press("Escape")
                page.wait_for_selector("dialog.sheet:not([open])", state="attached")
                page.evaluate("window.scrollTo(0, 600)")
                check("playing, scrolled", lift)
                if short:
                    page.evaluate("window.__view(37, 2)")
                    check("zoomed in", "0px", left=True)  # the visual viewport is then a part of the page: left alone
                    page.evaluate("window.__view(300)")
                    check("a keyboard up", "0px", left=True)
                    page.evaluate("window.__view(0)")
                    check("the viewports agree again", "0px")
            except PlaywrightError as error:
                say(f"{where}: stuck at {stuck(error)}: {str(error).splitlines()[0][:200]}")
            ctx.close()
        if engine == "webkit":
            foot_while_opening(browser, pw.devices[device], base, say)
        browser.close()


CHROME_IOS = "Mozilla/5.0 (iPhone; CPU iPhone OS 27_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/143.0.7499.92 Mobile/15E148 Safari/604.1"
# Every value --vv-lift takes from the first moment on.
LIFTS = """(() => {
  window.__lifts = [];
  const note = () => { const v = document.documentElement.style.getPropertyValue('--vv-lift').trim(); if (v && v !== window.__lifts.at(-1)) window.__lifts.push(v); };
  new MutationObserver(note).observe(document, {attributes: true, subtree: true, attributeFilter: ['style']});
})()"""
SETTLES = "document.addEventListener('DOMContentLoaded', () => setTimeout(() => { window.__short = 0; }, 100))"


def foot_while_opening(browser: Browser, device: dict, base: str, say: Callable[[str], None]) -> None:
    """The bars stand at the foot from the first picture on (the owner's iPhone, Chrome, 24 December 2026).

    An iPhone's browser lays the page out 130 px below what it draws while the page opens, and corrects that without an
    event. Chrome: never a lift. Safari: a gap that goes by itself is none; one that stays raises the bars, and when it
    goes without an event they come down again."""
    for name, agent in (("Chrome on an iPhone", CHROME_IOS), ("Safari", device["user_agent"])):
        ctx = held(browser.new_context(**(device | {"user_agent": agent})))
        ctx.add_init_script("window.__atStart = 130;" + SHORT_VIEW + ";" + LIFTS + ";" + SETTLES)
        page = ctx.new_page()
        page.set_default_timeout(15000)
        try:
            page.goto(base + "/", wait_until="domcontentloaded")
            page.wait_for_selector(".dock:not([hidden])")
            page.wait_for_timeout(900)
            if (seen := page.evaluate("window.__lifts")) != ["0px"]:
                say(f"foot {name}, opening: the bars were lifted: {seen}")
            page.evaluate("window.__view(37)")
            page.wait_for_timeout(700)
            want = "37px" if name == "Safari" else "0px"
            if (now := page.evaluate(LIFT)) != want:
                say(f"foot {name}, a gap that stays: lifted by {now}, not {want}")
            page.evaluate("window.__short = 0")
            page.wait_for_function(f"() => ({LIFT})() === '0px'")
        except PlaywrightError as error:
            say(f"foot {name}, opening: stuck at {stuck(error)}: {str(error).splitlines()[0][:200]}")
        ctx.close()


CC_LISTEN = {"": "Listen", "/de": "Anhören", "/fr": "Écouter", "/zh": "收听"}
CC_NAMES = {"": "Captions", "/de": "Untertitel", "/fr": "Sous-titres", "/zh": "字幕"}


def listen_defaults(pw: Playwright, base: str, problems: list[str], only: int | None = None) -> None:  # noqa: C901, PLR0915
    """Fresh storage: the first play opens the full player with the captions running; collapsing and switching the
    captions off are remembered; the toggle is a CC badge named in the page's language, 44 px at least."""
    configs = [
        ("chromium", None, "", "desktop 1280"),
        ("chromium", {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}, "/de", "390 de"),
        ("chromium", {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}, "/zh", "390 zh"),
        ("chromium", {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}, "/fr", "390 fr"),
        ("webkit", "iPhone 15 Pro", "", "iPhone 15 Pro"),
    ]
    for engine, device, lang, name in configs if only is None else configs[only : only + 1]:
        browser = getattr(pw, engine).launch()
        if device is None:
            ctx = held(browser.new_context(viewport={"width": 1280, "height": 900}))
        elif isinstance(device, str):
            ctx = held(browser.new_context(**pw.devices[device]))
        else:
            ctx = held(browser.new_context(**device))
        page = ctx.new_page()
        page.set_default_timeout(15000)
        where = f"defaults {engine} {name}"
        touch = device is not None
        press = (lambda target: target.tap()) if touch else (lambda target: target.click())

        def say(text: str, where: str = where) -> None:
            problems.append(f"{where}: {text}")

        def expect(what: str, ok: object, say: Callable[[str], None] = say) -> None:
            if not ok:
                say(what)

        page.on("console", lambda m, say=say: say(f"console: {m.text[:200]}") if console_error(m) else None)
        page.on("pageerror", lambda e, say=say: say(f"script error: {str(e)[:200]}"))
        try:
            page.goto(f"{base}{lang}/", wait_until="load")
            page.wait_for_selector(".otto-slot:not([hidden])")
            expect("the front page's hero has no update line, no voice line and no jump", not page.locator(".updated-line, .otto-cap, .otto-by").count() and not page.locator("main :text('Qwen3')").count())
            nav = page.locator("nav.sitenav a").filter(has_text=CC_LISTEN[lang])
            expect("the main navigation links to the all-episodes page", nav.count() >= 1 and (nav.first.get_attribute("href") or "").endswith("/listen/"))
            press(page.locator("[data-listen-tag='worry-or-sweep'] .otto-tag"))
            page.wait_for_function(PLAYING)
            page.wait_for_selector("dialog.sheet[open]")
            page.wait_for_selector(".cue[aria-current]")
            page.wait_for_function(IN_STEP)
            toggle = page.locator(".cc-btn")
            box = toggle.bounding_box()
            expect("the first play opens the full player with the captions on", toggle.get_attribute("aria-pressed") == "true" and page.locator(".cc").is_visible())
            expect("the toggle is a CC badge named in the page's language, 44 px at least", box and box["width"] >= 44 and box["height"] >= 44 and toggle.inner_text().strip() == "CC" and toggle.get_attribute("aria-label") == CC_NAMES[lang] and toggle.get_attribute("title") == CC_NAMES[lang])
            expect("the voice is disclosed as AI in the full player", "AI" in page.locator(".sheet-foot span").inner_text() or "KI" in page.locator(".sheet-foot span").inner_text() or "IA" in page.locator(".sheet-foot span").inner_text() or "人工智能" in page.locator(".sheet-foot span").inner_text())
            expect("the panel header word is the same term", page.locator(".cc-list").get_attribute("aria-label") == CC_NAMES[lang])
            page.evaluate(f"{AUDIO}.currentTime = 40")
            page.wait_for_function(IN_STEP)
            expect("episode, from the part's start", page.evaluate(f"{AUDIO}.currentSrc.includes('episode=2026-12-05')"))
            if touch:
                expect("the page behind the sheet does not scroll", page.evaluate(PAGE_HELD))
                sheet = page.evaluate(SHEET)
                expect("the sheet stays on the screen", sheet[0] >= 0 and sheet[2] <= page.viewport_size["height"] + 1)  # type: ignore[index]
            for problem in page.evaluate(LISTEN_PROBE):
                say(f"open: {problem}")
            # The dialog's close event is queued after its attribute goes, and the player keeps the collapse in it:
            # read the store only once that event was handled (reading at once was a race: 7 December 2026). This
            # listener is added after the player's own, so it runs after it.
            page.evaluate("document.querySelector('dialog.sheet').addEventListener('close', () => { window.collapsedSeen = true; }, { once: true })")
            page.keyboard.press("Escape")
            page.wait_for_selector("dialog.sheet:not([open])", state="attached")
            page.wait_for_function(BAR_LINE)
            page.wait_for_function("() => window.collapsedSeen === true")
            expect("collapsed: kept", '"o":0' in page.evaluate("localStorage.getItem('hardfelt-listen')"))
            for problem in page.evaluate(LISTEN_PROBE):
                say(f"collapsed: {problem}")
            page.goto(f"{base}{lang}/", wait_until="load")
            page.wait_for_selector(".otto-slot:not([hidden])")
            expect("another page: the bar comes back paused", page.locator(".dock").get_attribute("data-state") == "paused" and not page.locator("dialog.sheet[open]").count())
            press(page.locator(".dk-main"))
            page.wait_for_function(PLAYING)
            if touch:
                page.wait_for_selector("dialog.sheet[open]")
                expect("a phone's play opens the player, also after a collapse", True)
                page.keyboard.press("Escape")
                page.wait_for_selector("dialog.sheet:not([open])", state="attached")
            else:
                expect("a collapsed player stays collapsed", not page.locator("dialog.sheet[open]").count())
            press(page.locator(".dk-main"))
            page.wait_for_selector("dialog.sheet[open]")
            expect("opened again: kept", '"o":1' in page.evaluate("localStorage.getItem('hardfelt-listen')"))
            press(page.locator(".cc-btn"))
            expect("captions off: kept", page.evaluate("localStorage.getItem('hardfelt-listen-text')") == "0" and not page.locator(".cc").is_visible())
            page.goto(f"{base}{lang}/", wait_until="load")
            page.wait_for_selector(".otto-slot:not([hidden])")
            press(page.locator("[data-listen-tag='timeline'] .otto-tag"))
            page.wait_for_selector("dialog.sheet[open]")
            page.wait_for_function(f"() => {AUDIO}.currentTime > 140")
            expect("the player opens, the captions stay off", page.locator(".cc-btn").get_attribute("aria-pressed") == "false" and not page.locator(".cc").is_visible())
        except PlaywrightError as error:
            say(f"stuck at {stuck(error)}: {str(error).splitlines()[0][:200]}")
        ctx.close()
        browser.close()


def clock(seconds: float) -> str:
    """Minutes and seconds as the player writes them."""
    whole = max(0, int(seconds))
    return f"{whole // 60}:{whole % 60:02d}"


SAME_BAR = """() => ({
  title: document.querySelector('.dk-txt b').textContent, sub: document.querySelector('.dk-txt span').textContent,
  state: document.querySelector('.dock').dataset.state, play: document.querySelector('.dk-play').getAttribute('aria-label'),
  open: document.querySelector('.dk-open').getAttribute('aria-label'),
})"""
SAME_SHEET = """() => {
  const sheet = document.querySelector('dialog.sheet'), label = s => sheet.querySelector(s).getAttribute('aria-label');
  return {
    open: sheet.open, when: sheet.querySelector('.pl-when').textContent, part: sheet.querySelector('.pl-part b').textContent,
    cur: sheet.querySelector('.pl-cur').textContent, knots: sheet.querySelectorAll('.knots i').length,
    back: label('[data-skip="-15"]'), forward: label('[data-skip="30"]'), position: label('input[type=range]'),
    close: label('.sheet-close'), cc: label('.cc-btn'), play: label('.pl-play'), speed: sheet.querySelector('select').value,
  };
}"""
SAME_KEPT = "() => { const k = JSON.parse(localStorage.getItem('hardfelt-listen') || '{}'); delete k.o; return k; }"


def listen_same_place(pw: Playwright, base: str, problems: list[str], only: str | None = None) -> None:  # noqa: C901, PLR0915
    """One kept place shows as the same thing in the four languages and on every kind of page.

    The owner's case of 6 December 2026: a place kept as seconds into a file ({key, t: 742}) was "Corrections ·
    Resume 12:22" on the English front page and another piece on a German article page, because every language's
    episode has its pieces at other times. Here the same record is walked through /, /de/, /fr/ and /zh/ in one
    browser (they share the store): the bar names the same piece, translated, with the state word of the page's
    language and the time that piece's start in that language gives; the full player and the teaser's tag agree;
    the article page of that piece shows the same bar as the front page; another article's page offers its own
    piece in every language and leaves the kept place alone; and a place kept in German resumes in English.
    """
    i18n = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))
    edition = next(e for e in audio_manifest()["editions"] if e["date"] == "2026-11-29")  # type: ignore[union-attr, index]
    parts: list[dict[str, dict[str, object]]] = edition["parts"]
    ids = [str(p["id"]) for p in parts]

    def begins(code: str) -> list[float]:
        """Where each part starts in a language's file, as listen.js works it out."""
        if code in edition.get("starts", {}):
            return [float(x) for x in edition["starts"][code]]
        lengths = [int(p["seconds"][code]) for p in parts]  # type: ignore[call-overload]
        return [sum(lengths[:i]) / sum(lengths) * int(edition["seconds"][code]) for i in range(len(parts))]

    for engine in ("chromium", "webkit") if only is None else (only,):
        browser = getattr(pw, engine).launch()
        ctx = held(browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True))
        page = ctx.new_page()
        page.set_default_timeout(15000)

        def say(text: str, engine: str = engine) -> None:
            problems.append(f"same place {engine}: {text}")

        def bar(url: str, page: Page = page) -> dict[str, str]:
            page.goto(base + url, wait_until="load")
            page.wait_for_selector(".dock:not([hidden])")
            return page.evaluate(SAME_BAR)

        page.on("console", lambda m, say=say: say(f"console: {m.text[:200]}") if console_error(m) else None)
        page.on("pageerror", lambda e, say=say: say(f"script error: {str(e)[:200]}"))
        try:
            # The record as it was kept before places were kept by piece, first met on the English front page.
            # Seeded before the first page's scripts: a page that is left writes what it keeps.
            ctx.add_init_script(
                "try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1');"
                " localStorage.setItem('hardfelt-listen', JSON.stringify({key: '2026-11-29/episode', t: 742, o: 0})) } } catch {}"
            )
            first = bar("/")
            titles = [str(p["title"]["en"]) for p in parts]
            at = titles.index(first["title"]) if first["title"] in titles else -1
            kept = page.evaluate(SAME_KEPT)
            if at < 0:
                say(f"the English front page does not name a piece of the kept episode: {first['title']!r}")
                continue
            piece, other = ids[at], ids[at - 1]  # both are articles, each with a page of its own
            into = kept.get("s")
            if kept.get("p") != piece or kept.get("l") != "en" or not isinstance(into, (int, float)):
                say(f"the place is not kept as a piece, the seconds into it and the language: {sorted(kept)}")
                into = 742 - begins("en")[at]
            tags, sheets = {}, {}
            for lang, code in zip(LANGS, LANG_CODES, strict=True):
                t = i18n[code]
                want = {
                    "title": str(parts[at]["title"][code]),
                    "sub": f"{t['listen_resume']} · {clock(begins(code)[at] + into)}",
                    "state": "paused",
                    "play": f"{t['listen_resume']} · {clock(begins(code)[at] + into)}",
                    "open": t["listen_open"],
                }
                front = bar(f"{lang}/")
                if front != want:
                    say(f"{lang}/: the bar shows {front}, not {want}")
                # The teaser of that piece on the front page: the state word, and the time into the piece.
                tag = page.locator(f"[data-listen-tag='{piece}'] .otto-tag")
                tags[code] = (tag.locator("b").text_content() == t["listen_resume"], (tag.locator(".otto-meta").text_content() or "").strip())
                # The full player: the same piece and time, every label in the page's language.
                page.evaluate("document.querySelector('.dk-open').click()")  # the small button would play: only open it
                page.wait_for_selector("dialog.sheet[open]")
                sheet = page.evaluate(SAME_SHEET)
                labels = {
                    "part": want["title"], "cur": clock(begins(code)[at] + into), "back": t["listen_back"], "forward": t["listen_forward"],
                    "position": t["listen_position"], "close": t["listen_close"], "cc": t["listen_cc_label"], "play": t["listen_play"],
                }
                wrong = {k: sheet[k] for k, v in labels.items() if sheet[k] != v}
                if wrong or not sheet["when"].startswith(t["listen_episode_name"] + " · "):
                    say(f"{lang}/: the full player shows {wrong or sheet['when']}, not {labels}")
                sheets[code] = (sheet["knots"], sheet["speed"])
                page.keyboard.press("Escape")
                page.wait_for_selector("dialog.sheet:not([open])", state="attached")
                # The page of that piece: the same bar as the front page. The page of another: its own piece, offered.
                own = bar(f"{lang}/{piece}/")
                if own != front:
                    say(f"{lang}/{piece}/: the bar shows {own}, the front page {front}")
                offered = bar(f"{lang}/{other}/")
                idle = {"title": str(parts[at - 1]["title"][code]), "sub": t["listen_part"], "state": "idle"}
                if {k: offered[k] for k in idle} != idle:
                    say(f"{lang}/{other}/: the bar shows {offered}, not this page's piece offered ({idle})")
                page.goto(base + f"{lang}/", wait_until="load")  # leaving the page writes what it keeps
                if page.evaluate(SAME_KEPT) != kept:
                    say(f"{lang}/: visiting pages changed the kept place from {kept} to {page.evaluate(SAME_KEPT)}")
            if len(set(tags.values())) != 1 or not next(iter(tags.values()))[0]:
                say(f"the teaser's tag differs between languages or does not say resume: {tags}")
            if len(set(sheets.values())) != 1:
                say(f"the full player's knots or speed differ between languages: {sheets}")
            # Another article's page: one tap on the bar plays that piece inside the episode, the clock running.
            page.goto(base + f"/fr/{other}/", wait_until="load")
            page.wait_for_selector(".dock:not([hidden])")
            page.locator(".dk-main").tap()
            page.wait_for_function(PLAYING)
            page.wait_for_function(f"() => {AUDIO}.currentTime > 1.2")
            page.wait_for_selector("dialog.sheet[open]")  # a phone's player opens on a play
            page.keyboard.press("Escape")
            page.wait_for_selector("dialog.sheet:not([open])", state="attached")
            page.locator(".dk-play").tap()
            page.wait_for_function(f"() => {AUDIO}.paused")
            src, now = page.evaluate(f"{AUDIO}.src"), page.evaluate(f"{AUDIO}.currentTime")
            played = page.evaluate(SAME_BAR)
            page.goto(base + "/fr/", wait_until="load")  # the page that is left writes the place once more
            stored = page.evaluate(SAME_KEPT)
            if "episode=2026-11-29" not in src or not begins("fr")[at - 1] <= now < begins("fr")[at]:
                say(f"/fr/{other}/: the bar's play did not play this page's piece inside its episode ({src.rsplit('/', 1)[-1]} at {now:.0f} s)")
            if played["title"] != parts[at - 1]["title"]["fr"] or played["sub"] != f"{i18n['fr']['listen_resume']} · {clock(now)}":
                say(f"/fr/{other}/: paused after a tap on play, the bar shows {played}")
            if stored.get("key") != "2026-11-29/episode" or stored.get("p") != other or stored.get("l") != "fr":
                say(f"/fr/{other}/: the place kept after playing is {stored}")
            # A place kept in French, resumed in each other language: the same piece, the same seconds into it.
            for lang, code in zip(LANGS, LANG_CODES, strict=True):
                there = bar(f"{lang}/")
                want = {"title": str(parts[at - 1]["title"][code]), "sub": f"{i18n[code]['listen_resume']} · {clock(begins(code)[at - 1] + float(stored.get('s', 0)))}"}
                if {k: there[k] for k in want} != want:
                    say(f"{lang}/: a place kept in French shows as {there}, not {want}")
            # What article pages wrote before: the piece's own file, at 0 when only visited (no place), else played.
            for t, title, sub in ((0, None, None), (70, str(parts[at]["title"]["en"]), f"{i18n['en']['listen_resume']} · {clock(begins('en')[at] + 70)}")):
                old = held(browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True))
                old.add_init_script(
                    "try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1');"
                    f" localStorage.setItem('hardfelt-listen', JSON.stringify({{key: '2026-11-29/{piece}', t: {t}, o: 0}})) }} }} catch {{}}"
                )
                was = bar("/", old.new_page())
                if (was["state"] != "idle" or i18n["en"]["listen_resume"] in was["sub"]) if title is None else (was["title"], was["sub"]) != (title, sub):
                    say(f"/: a record of the piece's own file at {t} s shows as {was}")
                old.close()
        except PlaywrightError as error:
            say(f"stuck at {stuck(error)}: {str(error).splitlines()[0][:200]}")
        finally:
            ctx.close()
            browser.close()


LISTEN_PARTS = (
    [f"phone:{e}:{t}" for e in ("chromium", "webkit") for t in THEMES]
    + ["wide", "nojs", "foot:webkit", "foot:chromium"]
    + [f"defaults:{i}" for i in range(5)]
    + ["same:chromium", "same:webkit"]
)


def listen_phones(pw: Playwright, base: str, problems: list[str], engines: tuple[str, ...], themes: tuple[str, ...]) -> None:
    """The phone flows of the player, in the engines and themes given."""
    for engine in engines:
        browser = getattr(pw, engine).launch()
        for theme in themes:
            where = f"listen {engine} {theme}"

            def say(text: str, where: str = where) -> None:
                problems.append(f"{where}: {text}")

            ctx = held(browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True))
            ctx.add_init_script(COLLAPSED)
            ctx.add_init_script(f"try {{ localStorage.setItem('hardfelt-theme', {json.dumps(theme)}) }} catch {{}}")
            page = ctx.new_page()
            page.set_default_timeout(15000)
            page.on("console", lambda m, say=say: say(f"console: {m.text[:200]}") if console_error(m) else None)
            page.on("pageerror", lambda e, say=say: say(f"script error: {str(e)[:200]}"))
            try:
                listen_phone(page, base, say)
                listen_text(page, base, say, phone=True)
                for lang in LANGS[1:]:
                    page.goto(f"{base}{lang}/", wait_until="load")
                    page.wait_for_selector(".dock:not([hidden])")
                    page.locator(".otto-slot:not([hidden]) .otto-tag").first.tap()
                    page.wait_for_function(PLAYING)
                    for problem in page.evaluate(LISTEN_PROBE) + page.evaluate(PROBE):
                        say(f"{lang}/: {problem}")
                    page.wait_for_selector("dialog.sheet[open]")
                    page.keyboard.press("Escape")
                    page.wait_for_selector("dialog.sheet:not([open])", state="attached")
                    page.locator(".dk-play").tap()
                    # The text in this language: the panel in the sheet, then the bar's line.
                    page.evaluate("localStorage.setItem('hardfelt-listen-text', '1')")
                    page.reload(wait_until="load")
                    page.wait_for_selector(".dock:not([hidden])")
                    page.locator("[data-listen-tag='worry-or-sweep'] .otto-tag").tap()
                    page.wait_for_function(PLAYING)
                    page.evaluate(f"{AUDIO}.currentTime = 40")
                    page.wait_for_selector("dialog.sheet[open]")
                    page.wait_for_selector(".cue[aria-current]")
                    page.wait_for_function(IN_STEP)
                    for problem in page.evaluate(LISTEN_PROBE) + page.evaluate(PROBE):
                        say(f"{lang}/ text: {problem}")
                    page.keyboard.press("Escape")
                    page.wait_for_function(BAR_LINE)
                    for problem in page.evaluate(LISTEN_PROBE) + page.evaluate(PROBE):
                        say(f"{lang}/ text on the bar: {problem}")
                    page.locator(".dk-play").tap()
                    page.evaluate("localStorage.removeItem('hardfelt-listen-text')")
            except PlaywrightError as error:
                say(f"stuck at {stuck(error)}: {str(error).splitlines()[0][:200]}")
            ctx.close()
        browser.close()


def listen_wide_all(pw: Playwright, base: str, problems: list[str]) -> None:
    """The wide-screen flows of the player."""
    browser = pw.chromium.launch()

    def wide(text: str) -> None:
        problems.append(f"listen chromium 1280px: {text}")

    ctx = held(browser.new_context(viewport={"width": 1280, "height": 900}))
    ctx.add_init_script(COLLAPSED)
    page = ctx.new_page()
    page.set_default_timeout(15000)
    page.on("console", lambda m: wide(f"console: {m.text[:200]}") if console_error(m) else None)
    page.on("pageerror", lambda e: wide(f"script error: {str(e)[:200]}"))
    try:
        listen_wide(page, base, wide)
        for theme in THEMES:
            page.evaluate(f"localStorage.setItem('hardfelt-theme', {json.dumps(theme)})")
            listen_text(page, base, wide, phone=False)
    except PlaywrightError as error:
        wide(f"stuck at {stuck(error)}: {str(error).splitlines()[0][:200]}")
    ctx.close()
    browser.close()


def listen_nojs(pw: Playwright, base: str, problems: list[str]) -> None:
    """Without JavaScript nothing of the player shows."""
    browser = pw.chromium.launch()
    # Without JavaScript nothing offers to play: the triggers are in the page, hidden.
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, java_script_enabled=False)
    page = ctx.new_page()
    for url in ("/", "/listen/", "/worry-or-sweep/", "/timeline/", "/no-lock-named/"):
        page.goto(base + url, wait_until="load")
        if page.locator(".otto-tag:visible, .dock:visible, dialog.sheet:visible, .cc-btn:visible, .cue:visible").count():
            problems.append(f"listen without JavaScript: a control shows on {url}")
    ctx.close()
    browser.close()


def listen_sweep(pw: Playwright, base: str, parts: tuple[str, ...] = tuple(LISTEN_PARTS)) -> int:
    """The player in Chromium and WebKit on a phone, light and dark, in every language, then wide and without JS."""
    problems: list[str] = []
    for part in parts:
        kind, _, rest = part.partition(":")
        if kind == "phone":
            engine, theme = rest.split(":")
            listen_phones(pw, base, problems, (engine,), (theme,))
        elif kind == "wide":
            listen_wide_all(pw, base, problems)
        elif kind == "nojs":
            listen_nojs(pw, base, problems)
        elif kind == "foot":
            listen_foot(pw, base, problems.append, rest)
        elif kind == "defaults":
            listen_defaults(pw, base, problems, int(rest))
        elif kind == "same":
            listen_same_place(pw, base, problems, rest)
    for problem in problems:
        sys.stdout.write(problem + "\n")
    sys.stdout.write(f"listen: the player's sweep ({', '.join(parts)}), {len(problems)} problems\n")
    return len(problems)


AI_WORD = {"": "AI", "/de": "KI", "/fr": "IA", "/zh": "AI"}
SWEEP_WIDTHS = (320, 375, 768, 1280, 1600)
# Runs in the page: the front page's hero, the change list and the box band (wide).
FRONT_PROBE = r"""
([wide, phone]) => {
  const out = [];
  const hero = document.querySelector(".masthead");
  const slot = hero && hero.querySelector(".otto-slot:not([hidden])");
  if (!slot || !slot.querySelector(".otto-tag")) return ["no Listen tag in the hero"];
  // One episode entry: the hero's tag; no box, no caption, no voice line, no update line, no All episodes link.
  if (document.querySelector(".listen-box, [data-listen='episode'], .otto-cap, .otto-by, .otto-more, .updated-line")) out.push("the front page still has an episode box, caption, voice line or update line");
  if (document.querySelectorAll("[data-listen-tag='episode']").length !== 1) out.push("not exactly one episode tag on the front page");
  if (!/Latest|Neueste|Dernier|最新/.test(slot.textContent)) out.push("the hero tag does not say it plays the latest episode: " + slot.textContent.trim());
  if (/Today|Heute|aujourd|今天/i.test(hero.querySelector(".mast-text").textContent)) out.push("the hero says 'today' (the hero tag is the episode line)");
  slot.scrollIntoView({block: "start"});
  const tagEl = slot.querySelector(".otto-tag");
  const t = tagEl.getBoundingClientRect(), topEl = document.elementFromPoint(t.left + t.width / 2, t.top + t.height / 2);
  if (!topEl || !tagEl.contains(topEl)) out.push("the hero's Listen tag button is covered");
  if (t.right > innerWidth + 0.5 || t.left < -0.5) out.push("the hero's tag runs off the screen");
  const r = slot.getBoundingClientRect(), purpose = hero.querySelector(".purpose").getBoundingClientRect();
  if (r.width < 40 || r.height < 36) out.push("the hero's Listen tag is too small");
  if (r.top < purpose.bottom - 1) out.push("the hero's tag is not under the purpose");
  if (hero.querySelector("details, .updated-more")) out.push("the change list is in the hero");
  const foot = document.querySelector("main #changed-when");
  const details = foot && foot.querySelector("details.updated-more");
  if (!details) out.push("no change list at the foot of the page");
  else if (details.open) out.push("the change list is open by default");
  else if (!details.querySelector("li")) out.push("the change list is empty");
  if (foot && document.querySelector("main").lastElementChild !== foot) out.push("the change list is not the last section of the front page");
  const stamp = document.querySelector(".topbar-upd");
  if (!stamp || stamp.tagName !== "A" || stamp.getAttribute("href") !== "#changed-when") out.push("the top bar's stamp is not the link to the change list");
  const box = document.querySelector(".panels .box-front");
  if (wide) {
    const b = box.getBoundingClientRect(), p = document.querySelector(".panels").getBoundingClientRect();
    if (b.width < p.width - 2) out.push("the box is not a band across the page");
    const cols = [...document.querySelectorAll(".panels > .rolling")].map(e => e.getBoundingClientRect());
    if (cols.length !== 2 || Math.abs(cols[0].top - cols[1].top) > 2 || cols[1].right < p.right - 40) {
      out.push("Letters and Corrections do not fill the row under the box");
    }
    const fig = box.querySelector(".figure").getBoundingClientRect();
    if (fig.width < 480) out.push("the box's chart is narrow");
  }
  return out;
}
"""


def front_sweep(pw: Playwright, base: str, langs: tuple[str, ...] = LANGS) -> int:
    """The front page's hero Listen tag and change list, the box band, the letters sentence, widths 320 to 1600."""
    problems: list[str] = []
    i18n = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))
    for lang, word in ((k, AI_WORD[k]) for k in langs):
        table = i18n[lang.strip("/") or "en"]
        for key in ("letters_empty", "letters_intro"):
            if word not in table[key]:
                problems.append(f"{lang or '/'}: {key} does not say the answering Heinzel is an AI")
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    page.set_default_timeout(15000)
    try:
        for lang, word in ((k, AI_WORD[k]) for k in langs):
            for width in SWEEP_WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                for path in ("/", "/precision-and-recall/"):
                    page.goto(f"{base}{lang}{path}", wait_until="load")
                    if page.evaluate("() => document.documentElement.scrollWidth > innerWidth + 1"):
                        problems.append(f"{lang}{path} {width}px: the page scrolls sideways")
                    if path == "/":
                        page.wait_for_selector(".masthead .otto-slot:not([hidden])")
                        for p in page.evaluate(FRONT_PROBE, [width >= 1000, width <= 640]):
                            problems.append(f"{lang}/ {width}px: {p}")
                        if word not in page.locator(".panels .rolling").first.inner_text():
                            problems.append(f"{lang}/ {width}px: the Letters block does not say AI")
            page.goto(f"{base}{lang}/letters/", wait_until="load")
            if word not in page.locator("main").inner_text():
                problems.append(f"{lang}/letters/: the page does not say the answering Heinzel is an AI")
    except PlaywrightError as error:
        problems.append(f"front sweep stuck: {str(error).splitlines()[0][:200]}")
    ctx.close()
    browser.close()
    for problem in problems:
        sys.stdout.write(problem + "\n")
    sys.stdout.write(f"front: hero Listen, change list, box band, letters, {len(problems)} problems\n")
    return len(problems)


# Runs in the page after scrolling: the top bar (greeting, languages, theme switch) stays at the top, holds the
# language links and the theme switch, has touch-sized targets, does not wrap and never meets what is fixed to the foot.
BAR = """(mobile) => {
  const out = [];
  const bar = document.querySelector(innerWidth < 600 || innerHeight > 520 ? '.sitebar' : mobile ? '.topbar-tools' : '.topbar'); // the one line that stays is the navigation, at every width
  const tools = document.querySelector('.topbar-tools');
  const langs = [...document.querySelectorAll('.topbar-tools .langs a')];
  const toggle = document.querySelector('.topbar-tools .theme-switch');
  if (!bar || !tools) return ['no top bar'];
  if (langs.length !== 4) out.push('language links: ' + langs.length);
  if (langs.filter(a => a.getAttribute('aria-current') === 'page').length !== 1) out.push('aria-current on the language links');
  const upd = [...document.querySelectorAll('.topbar-upd time span')].find(e => getComputedStyle(e).display !== 'none');
  if (!upd || !/\\d/.test(upd.textContent)) out.push('last updated missing');
  if (!toggle || getComputedStyle(toggle).display === 'none') out.push('theme switch missing');
  const short = innerHeight <= 520;
  const top = Math.round(bar.getBoundingClientRect().top);
  if (document.documentElement.scrollHeight > innerHeight + 400) {
    if (short ? top >= 0 : top !== 0) out.push((short ? 'short window: the bar should scroll away, top ' : 'the bar left the top: ') + top);
  }
  if (innerWidth >= 600 && !short && document.documentElement.scrollHeight > innerHeight + 400) { // the sections have pushed the top strip out
    const strip = document.querySelector('.topbar').getBoundingClientRect(), mark = document.querySelector('.nav-home .nav-mark');
    if (strip.bottom > 1) out.push('two lines stay: the top strip ends at ' + Math.round(strip.bottom));
    if (!mark || !mark.offsetWidth) out.push('the line that stays has no H');
  }
  if (innerWidth < 600 && innerHeight > 520 && bar.getBoundingClientRect().height < 43.5) out.push('the stuck navigation is under 44px: ' + bar.getBoundingClientRect().height);
  const room = {de: 375, fr: 420}[document.documentElement.lang] || 360;
  if (innerWidth >= room && innerWidth < 600 && innerHeight > 520) {
    const home = document.querySelector('.nav-home'), nav = document.querySelector('.sitenav');
    const hr = home && home.getBoundingClientRect();
    if (!hr || hr.width < 43.5 || hr.height < 43.5) out.push('the mark at the left of the stuck navigation is not a 44px target');
    if (home && !home.querySelector('.nav-mark')) out.push('no mark in the front-page link');
    if (home && !home.getAttribute('aria-label')) out.push('the mark link has no name');
  }
  const need = mobile ? 44 : 40;
  for (const el of [...langs, toggle]) {
    if (!el) continue;
    const r = el.getBoundingClientRect();
    if (r.width < need - 0.5 || r.height < need - 0.5) out.push('small target ' + (el.textContent.trim() || 'theme') + ' ' + r.width + 'x' + r.height);
  }
  const tops = new Set([...langs, toggle].filter(Boolean).map(el => Math.round(el.getBoundingClientRect().top)));
  if (tops.size > 1) out.push('the tools wrap');
  const link = [...document.querySelectorAll('.sitenav a')].find(a => a.offsetWidth);
  const mark = link && link.querySelector('.nav-mark');
  const text = mark && mark.offsetWidth ? mark.getBoundingClientRect().left : link ? link.getBoundingClientRect().left + parseFloat(getComputedStyle(link).paddingLeft) : 99;
  if (document.querySelector('.sitenav').scrollLeft === 0 && text < 7.5) out.push('the navigation is flush with the left edge: ' + Math.round(text));
  const hello = document.querySelector('.greeting');
  if (hello && hello.getBoundingClientRect().height > 40) out.push('the greeting is not one line: ' + hello.getBoundingClientRect().height);
  if (hello && hello.scrollWidth > hello.clientWidth + 1) out.push('the greeting is cut off');
  if (langs.map(a => a.getAttribute('hreflang')).join() !== 'en,zh-Hans,fr,de') out.push('the languages are not in the order en, zh, fr, de');
  if (document.querySelector('.topbar-upd time') && document.querySelector('.topbar-upd time').getBoundingClientRect().height > 20) out.push('the updated stamp wraps');
  if (tools.getBoundingClientRect().right > innerWidth + 0.5) out.push('the tools run off the right edge');
  if (document.documentElement.scrollWidth > innerWidth) out.push('sideways scroll');
  const b = bar.getBoundingClientRect();
  for (const sel of ['.dock', '.consent']) {
    const f = document.querySelector(sel);
    if (!f || f.hidden || getComputedStyle(f).display === 'none') continue;
    const r = f.getBoundingClientRect();
    if (getComputedStyle(bar).position === 'sticky' && r.top < b.bottom && r.bottom > b.top && r.width > 0) out.push('the bar meets ' + sel);
  }
  return out;
}"""

# What an article asks of its reader, and when (owner, 25 December 2026). Runs in the page.
FRIEND = """(phone) => {
  const out = [];
  const seen = e => { const r = e.getBoundingClientRect(), c = getComputedStyle(e); return r.width > 0 && r.height > 0 && c.visibility !== "hidden" && c.opacity !== "0"; };
  const at = sel => [...document.querySelectorAll(sel)].filter(seen);
  const article = document.querySelector("article.post");
  if (!article) return out;
  const body = article.querySelector(".post-body"), end = article.querySelector(".friend-end");
  if (!end || body.nextElementSibling !== end) out.push("the question does not stand directly after the text");
  else if (end.getBoundingClientRect().top - body.getBoundingClientRect().bottom > 70) out.push("a gap between the last sentence and the question");
  const ways = [...end.querySelectorAll("[data-friend]")].map(e => e.dataset.friend).join();
  if (ways !== "newsletter,x,instagram,youtube,share") out.push("the ways at the end: " + ways);
  const keep = [...article.querySelectorAll(".keep-row > [data-friend]")];
  if (keep.map(e => e.dataset.friend + seen(e)).join() !== (phone ? "sharetrue,newslettertrue" : "sharefalse,newsletterfalse")) out.push("the two quiet ways under the facts");
  if (phone && keep.some(e => e.offsetHeight < 44 || e.scrollWidth > e.clientWidth + 1)) out.push("a quiet way under the facts is too small or cut off");
  if (document.querySelector("iframe")) out.push("a frame before anybody pressed");
  const listen = at(".otto-tag, .es-button").filter(e => e.getBoundingClientRect().top < innerHeight).length;
  if (phone && listen > 1) out.push("more than one way to listen in the first screen, beside the player at the foot: " + listen);
  if (phone) {
    if (at(".post-who").length !== 1 || !/\\d/.test(at(".post-who")[0].textContent)) out.push("no line on who writes, how long and from how many sources");
    if (at(".byline, .affiliation, .article-grid > .standfirst, .article-grid > .facts, .post-head .post-more").length) out.push("something stands between the title and the text that belongs after it");
    const brief = article.querySelector(".brief");
    if (!brief || !seen(brief) || !brief.open) out.push("abstract and key facts do not stand open in the text for a reader from outside");
    if (innerWidth >= 390 && body.getBoundingClientRect().top + 30 > innerHeight) out.push("the text does not begin in the first screen: " + Math.round(body.getBoundingClientRect().top));
    const date = at(".post-meta time")[0];
    if (!date || date.getBoundingClientRect().top < body.getBoundingClientRect().bottom) out.push("the date does not stand after the text");
  } else {
    if (at(".post-who, .brief").length) out.push("a wide screen shows what is for a phone");
    if (at(".standfirst").length !== 1) out.push("a wide screen has no abstract beside the text");
  }
  return out;
}"""
FRIEND_ROW = """() => {
  const seen = e => { const r = e.getBoundingClientRect(), c = getComputedStyle(e); return r.width > 0 && r.height > 0 && c.visibility !== "hidden" && c.opacity !== "0"; };
  return [...document.querySelectorAll(".dock, .heart-foot, .friend > summary")].filter(seen).map(e => { const r = e.getBoundingClientRect(); return [e.className || "friend", r.left, r.right]; }).sort((a, b) => a[1] - b[1]);
}"""
FRIEND_SCREENS = (("webkit", 390, 664), ("chromium", 320, 568), ("chromium", 1280, 800))


def stand_in(asked: list[str]) -> Callable[[Route], None]:
    """Answers for Substack's form and notes that it was asked."""

    def answer(route: Route) -> None:
        asked.append(route.request.url)
        route.fulfill(status=200, content_type="text/html", body="<input>")

    return answer


def friend_row(page: Page, want: int) -> list:
    """The small buttons that are there, once they are `want` in number, or after three seconds (they fade, and a Mac may be busy)."""
    row = page.evaluate(FRIEND_ROW)
    for _ in range(20):
        if len(row) == want:
            break
        page.wait_for_timeout(150)
        row = page.evaluate(FRIEND_ROW)
    return row


def friend_sweep(pw: Playwright, base: str, langs: tuple[str, ...]) -> int:  # noqa: C901, PLR0915
    """An article's first screen on a phone, the small buttons that step aside only for it, and the question at the end: its place, its ways, the
    heart, the letter's form where the page has one (a stand-in: nothing is asked of Substack) and copying where nothing can be shared."""
    strings = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))
    problems: list[str] = []
    for engine, width, height in FRIEND_SCREENS:
        browser = getattr(pw, engine).launch()
        phone = width < 700
        for lang in langs:
            t = strings[lang.strip("/") or "en"]
            for path in ("/no-lock-named/", "/will-2027-be-ten-years-long/", "/"):
                where = f"{lang}{path} {width}x{height} {engine}: friend"
                ctx = browser.new_context(viewport={"width": width, "height": height}, has_touch=phone)
                asked: list[str] = []
                ctx.route("https://hardfelt.substack.com/**", stand_in(asked))
                ctx.add_init_script("delete Navigator.prototype.share; Object.defineProperty(navigator, 'clipboard', {value: {writeText: t => (window.copied = t, Promise.resolve())}});")
                page = ctx.new_page()
                page.set_default_timeout(15000)
                page.on("pageerror", lambda e, where=where: problems.append(f"{where}: script error: {str(e)[:200]}"))
                page.goto(base + lang + path, wait_until="load")
                page.wait_for_selector(".dock:not([hidden])", state="attached")
                page.wait_for_timeout(350)
                problems += [f"{where}, asking: {x}" for x in page.evaluate(FRIEND, phone)]
                high = 113 if lang == "/fr" else 97  # the French words are a line longer
                if width == 390 and page.locator(".consent").bounding_box()["height"] > high:  # noqa: PLR2004
                    problems.append(f"{where}: the consent question is higher than it may be: {page.locator('.consent').bounding_box()['height']}")
                reader = "() => { const b = document.querySelector('.post-body'); window.scrollTo(0, b ? b.getBoundingClientRect().top + scrollY + b.offsetHeight * .45 : innerHeight * 2); }"
                if path != "/":  # the box over the page steps aside while the question at the end is on the screen, and comes back
                    middle = """() => { const e = document.querySelector('.friend-end'); window.scrollTo(0, e.getBoundingClientRect().top + scrollY - 60); }"""
                    page.evaluate(middle)
                    page.wait_for_timeout(500)
                    hit = page.evaluate("""async () => { const out = [];
                      for (const e of document.querySelectorAll('.heart-end, .friend-end .fw > [data-friend]')) {
                        e.scrollIntoView({block: "center", behavior: "instant"});
                        await new Promise(done => setTimeout(done, 350));
                        const r = e.getBoundingClientRect(), t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                        if (!t || !e.contains(t)) out.push(e.textContent.trim());
                      }
                      return out; }""")
                    if hit:
                        problems.append(f"{where}: something lies on the question at the end while the consent question is open: {hit}")
                    page.evaluate(reader)
                    page.wait_for_timeout(500)
                    if not page.locator(".consent").is_visible():
                        problems.append(f"{where}: the consent question does not come back")
                want = 1 + (path != "/") + phone
                for when in ("first screen, asking", "reading, asking", "reading"):  # always there, going down and with the question open
                    if when == "reading":
                        page.locator(".consent-decline").click()
                    if when != "first screen, asking":
                        page.evaluate(reader)
                    else:
                        page.evaluate("window.scrollTo(0, 0)")
                    row = friend_row(page, want)
                    if len(row) != want or any(a[2] > b[1] + 0.5 for a, b in itertools.pairwise(row)) or (row and (row[0][1] < 0 or row[-1][2] > width)):
                        problems.append(f"{where}, {when}: the small buttons: {want} beside each other, not {row}")
                    if page.evaluate("(() => { const c = document.querySelector('.consent'); if (c.hidden) return false; const t = c.getBoundingClientRect().top; return [...document.querySelectorAll('.dock, .heart-foot, .friend > summary')].some(e => e.offsetWidth && e.getBoundingClientRect().bottom > t + 1); })()"):
                        problems.append(f"{where}, {when}: a small button lies on the consent question")
                if path == "/":
                    ctx.close()
                    continue
                page.evaluate("() => { const e = document.querySelector('.friend-end'); window.scrollTo(0, e.getBoundingClientRect().top + scrollY - innerHeight * .2); }")
                page.wait_for_timeout(450)
                if row := friend_row(page, 0):
                    problems.append(f"{where}: the small buttons stand beside the question at the end: {row}")
                end = page.locator(".friend-end")
                low = page.evaluate("[...document.querySelectorAll('.friend-end .fw > [data-friend], .heart-end')].filter(e => { const b = e.querySelector('b'), r = document.createRange(); r.selectNodeContents(b); return e.offsetHeight < 44 || r.getClientRects().length !== 1 || b.getBoundingClientRect().right > e.getBoundingClientRect().right - 3; }).map(e => e.textContent.trim())")
                if low:
                    problems.append(f"{where}: too small, cut off or over two lines: {low}")
                end.locator("[data-friend='share']").click()
                page.wait_for_timeout(150)
                if end.locator("[data-friend='share']").inner_text().strip() != t["friend_copied"] or base.split("//")[1] in str(page.evaluate("window.copied")) or path not in str(page.evaluate("window.copied")):
                    problems.append(f"{where}: sending without a share sheet does not say it was copied")
                heart = end.locator(".heart-end")
                heart.click()
                if heart.get_attribute("aria-pressed") != "true" or end.locator("h2").inner_text() != t["friend_thanks"]:
                    problems.append(f"{where}: a heart is not kept or not thanked for")
                if asked:
                    problems.append(f"{where}: Substack was asked before a press")
                if not page.locator("[data-form]").count():  # the letter is a link to Substack's page
                    if not str(end.locator(".fw-letter").get_attribute("href")).startswith(NEWSLETTER_URL):
                        problems.append(f"{where}: the letter leads nowhere")
                    ctx.close()
                    continue
                end.locator(".fw-letter").click()
                page.wait_for_timeout(500)
                frame = end.locator("iframe")
                if frame.count() != 1 or not asked or frame.bounding_box()["height"] < 440 or not end.locator(".fw-form a").is_visible():  # noqa: PLR2004
                    problems.append(f"{where}: the letter's form does not open in place")
                if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
                    problems.append(f"{where}: sideways scroll")
                ctx.close()
        browser.close()
    sys.stdout.write("".join(f"{p}\n" for p in problems))
    return len(problems)


# The newsletter link: a plain outbound link to Substack (no form, the CSP has form-action 'none') on the home page,
# an article, About and in every footer, one line, a touch target on a phone, and it never scrolls the page sideways.
NEWSLETTER_URL = "https://hardfelt.substack.com/subscribe"
NEWSLETTER_PROBE = """(args) => {
  const [url, phone, needLine] = args;
  const out = [];
  const links = [...document.querySelectorAll('a[href="' + url + '"]')].filter(a => a.closest('.colophon, .newsletter-line'));
  const foot = links.filter(a => a.closest('.colophon'));
  const line = links.filter(a => a.closest('.newsletter-line'));
  if (foot.length !== 1) out.push('footer newsletter links: ' + foot.length);
  if (needLine && line.length !== 1) out.push('newsletter line links: ' + line.length);
  for (const a of links) {
    if (!(a.getAttribute('rel') || '').split(' ').includes('noopener')) out.push('no rel noopener');
    if (!/Substack/.test(a.textContent) || !a.textContent.includes('\u2197')) out.push('label does not say Substack and that it leaves the site');
    const r = a.getBoundingClientRect();
    if (r.width === 0) out.push('newsletter link not shown');
    const lh = parseFloat(getComputedStyle(a).lineHeight) || 20;
    if (a.closest('.newsletter-line') && phone && r.height < 44 - 0.5) out.push('small target ' + r.width + 'x' + r.height);
    if (a.closest('.newsletter-line') && r.height > 2 * lh + 24) out.push('the newsletter link wraps: ' + r.height);
  }
  const row = line[0] && line[0].closest('.newsletter-line');
  if (row && row.scrollWidth > row.clientWidth + 1) out.push('the newsletter line overflows');
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push('sideways scroll');
  if (document.querySelector('form')) out.push('a form on the page');
  return out;
}"""


def newsletter_sweep(pw: Playwright, base: str, langs: tuple[str, ...]) -> int:
    """The newsletter link on the home page, an article, About and every footer: phone 390 and desktop 1280."""
    problems: list[str] = []
    article = next(p for p in page_paths() if p.count("/") == 2 and p.strip("/") in {q.stem[11:] for q in (ROOT / "posts").glob("*.md")})
    browser = pw.chromium.launch()
    try:
        for width, phone in ((390, True), (1280, False)):
            ctx = browser.new_context(viewport={"width": width, "height": 900}, has_touch=phone)
            page = ctx.new_page()
            for lang in langs:
                for path, needs_line in (("/", True), (article, True), ("/about/", True), ("/team/", False), ("/privacy/", False)):
                    page.goto(f"{base}{lang}{path}", wait_until="load")
                    for found in page.evaluate(NEWSLETTER_PROBE, [NEWSLETTER_URL, phone, needs_line]):
                        problems.append(f"{lang}{path} {width}px: {found}")
            ctx.close()
    except PlaywrightError as error:
        problems.append(f"newsletter sweep stuck: {str(error).splitlines()[0][:200]}")
    browser.close()
    for problem in problems:
        sys.stdout.write(problem + "\n")
    sys.stdout.write(f"newsletter: home, article, About, footer, {len(problems)} problems\n")
    return len(problems)


# The URLs on which anchors are checked: the target must land below the bar, not under it.
ANCHORS = ("/timeline/#2026-07", "/#main", "/#changed-when")


BAR_VIEWPORTS = ((375, 812), (390, 844), (430, 932), (1280, 800), (844, 390))


def bar_sweep(
    pw: Playwright, base: str, urls: list[str], themes: tuple[str, ...] = THEMES,
    viewports: tuple[tuple[int, int], ...] = BAR_VIEWPORTS, anchors: bool = True,
) -> int:
    """The fixed top bar on every page at 390 and 1280 px, light and dark, and on a short window; returns problems."""
    errors = 0
    browser = pw.chromium.launch()
    try:
        for theme in themes:
            for width, height in viewports:
                ctx = browser.new_context(viewport={"width": width, "height": height}, has_touch=width < 700)
                ctx.add_init_script(f"try {{ localStorage.setItem('hardfelt-theme', {json.dumps(theme)}) }} catch {{}}")
                page = ctx.new_page()
                for url in urls:
                    page.goto(base + url, wait_until="load")
                    # past the masthead, however tall its text runs in this language (French at 375 px is taller than 700)
                    page.evaluate(
                        "(() => { const s = document.querySelector('.sitebar');"
                        " const past = s ? s.getBoundingClientRect().top + scrollY + 100 : 0;"
                        " window.scrollTo(0, Math.min(Math.max(700, past), document.documentElement.scrollHeight)); })()"
                    )
                    page.wait_for_timeout(30)
                    for problem in page.evaluate(BAR, width < 700 or height < 600 and width < 700):
                        errors += 1
                        sys.stdout.write(f"{url} {width}x{height} {theme}: top bar: {problem}\n")
                    if height > 520:  # the tools stay at the top over the masthead, the navigation takes over below it
                        page.evaluate("window.scrollTo(0, 0)")
                        page.evaluate("window.scrollTo(0, innerWidth < 600 ? 80 : 40)")
                        page.wait_for_timeout(30)
                        seen = page.evaluate("() => { const t = document.querySelector('.topbar-tools').getBoundingClientRect(), n = document.querySelector('.sitebar').getBoundingClientRect(); return [Math.round(t.top), Math.round(n.top), innerHeight]; }")
                        bare = page.evaluate("innerWidth < 600 && !!document.querySelector('.masthead-shop')")  # no masthead to stay over: the navigation takes over at once
                        if page.evaluate("document.documentElement.scrollHeight") > height + 400 and (seen[1] != 0 if bare else (seen[0] != 0 or seen[1] <= 0)):
                            errors += 1
                            sys.stdout.write(f"{url} {width}x{height} {theme}: at the top of the page the language and theme tools are not what stays (tools {seen[0]}, navigation {seen[1]})\n")
                for url in ANCHORS if anchors else ():
                    for lang in LANGS:
                        if url.endswith('#main') and lang:
                            continue  # the page above main reflows after the jump there, bar or not (known, not the bar's)
                        page.goto(base + lang + url, wait_until="load")
                        page.wait_for_timeout(60)
                        got = page.evaluate(
                            "() => { const id = location.hash.slice(1); const e = id && document.getElementById(id);"
                            " const bar = document.querySelector(innerHeight > 520 ? '.sitebar' : '.topbar-tools'); const b = bar.getBoundingClientRect();"
                            " return [e ? e.getBoundingClientRect().top : null, b.bottom,"
                            " getComputedStyle(bar).position]; }"
                        )
                        if got[0] is not None and got[2] == "sticky" and got[1] > 0 and got[0] < got[1] - 0.5:
                            errors += 1
                            sys.stdout.write(f"{lang}{url} {width}x{height} {theme}: anchor under the top bar {got}\n")
                ctx.close()
    finally:
        browser.close()
    return errors


# Runs in the page: what the declutter design promises about one page, fresh from the load. `lang` is the page's.
DECLUTTER_PROBE = r"""
([path, lang, phone]) => {
  const out = [];
  const visible = (el) => {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && !el.closest("[hidden], dialog:not([open])");
  };
  const shown = (sel) => [...document.querySelectorAll(sel)].filter(visible);
  // What was removed stays removed.
  if (document.querySelector(".listen-box, .ringbtn, .otto-cap, .otto-by, .otto-more, .updated-line")) out.push("a retired element is back (listen box, ring button, caption, voice line, update line)");
  // One trigger per audio key outside the bar and the player: a tag, nothing else.
  const keys = {};
  for (const slot of shown("[data-listen-tag]")) {
    const k = slot.dataset.listenTag + "@" + (slot.dataset.listenDate || "");
    keys[k] = (keys[k] || 0) + 1;
  }
  for (const [k, n] of Object.entries(keys)) if (n > 1) out.push("more than one visible trigger for " + k);
  // The voice's model: on About and on Otto's own page, nowhere else (never in a player, a teaser or the Listen list).
  const text = document.body.innerText;
  const spoken = /\/(about|team\/otto)\/$/.test(path);
  if (/Qwen/.test(text) && !spoken) out.push("the voice's model is named outside About and Otto's page");
  if (/\/about\/$/.test(path) && !/Qwen/.test(text)) out.push("About does not name the voice's model");
  // A chip is a link or a button: what is neither is text or a stamp.
  for (const c of shown(".chip")) if (!["A", "BUTTON"].includes(c.tagName)) out.push("a chip that is not a link: " + c.textContent.trim().slice(0, 30));
  // No date twice in the first screen, the top bar, the bar at the foot and the player aside.
  const dates = lang === "zh" ? /\d{4}年\d{1,2}月\d{1,2}日/g : /\b\d{1,2}\.? [^\d\s,.]+\.? \d{4}\b/g;
  const seen = {}, walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), range = document.createRange();
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const el = n.parentElement;
    if (!n.textContent.trim() || !visible(el) || el.closest(".topbar, .topbar-tools, .dock, dialog, script, style, .consent")) continue;
    range.selectNodeContents(n);
    const r = range.getBoundingClientRect();
    if (r.bottom <= 0 || r.top >= innerHeight) continue;
    for (const m of n.textContent.matchAll(dates)) seen[m[0]] = (seen[m[0]] || 0) + 1;
  }
  for (const [d, n] of Object.entries(seen)) if (n > 1) out.push("the date " + d + " is on the first screen " + n + " times");
  // Author weight, where an author and Otto share a row (a teaser, an article's head).
  for (const row of shown(".entry-by, .post-head")) {
    const tag = row.querySelector(".otto-slot:not([hidden]) .otto-tag"), by = row.querySelector(".byline-link");
    if (!tag || !by || !visible(tag) || !visible(by)) continue;
    const face = by.querySelector(".by-face"), otto = tag.querySelector(".otto-face"), label = tag.querySelector(".otto-say b");
    const fs = (el) => parseFloat(getComputedStyle(el).fontSize);
    if (!face || face.getBoundingClientRect().width < otto.getBoundingClientRect().width) out.push("author portrait narrower than Otto's face");
    if (fs(by.querySelector(".author")) < 1.2 * fs(label)) out.push("author name under 1.2 times the tag's label");
    if (by.getBoundingClientRect().height < tag.getBoundingClientRect().height - 0.5) out.push("author row shorter than the tag");
    const a = by.getBoundingClientRect(), t = tag.getBoundingClientRect();
    if (!(a.bottom <= t.top + 1 || a.left < t.left)) out.push("the author does not come first");
  }
  // The tag's words stay on one line and on the screen.
  for (const slot of shown(".otto-slot")) {
    for (const part of slot.querySelectorAll(".otto-say b, .otto-meta")) {
      if (part.textContent.trim() && part.getClientRects().length !== 1) out.push("the tag's text wraps: " + slot.textContent.trim());
    }
    const q = slot.querySelector(".otto-tag").getBoundingClientRect();
    if (q.right > innerWidth + 0.5 || q.left < -0.5) out.push("the tag runs off the screen");
  }
  // The player's state on a fresh load: the bar offers on a phone and is not there on a wide screen; nothing is open.
  const dock = document.querySelector(".dock");
  const bar = dock && visible(dock);
  if (phone && !(bar && dock.dataset.state === "idle")) out.push("a phone's fresh load has no idle bar");
  if (!phone && bar) out.push("a wide screen's fresh load shows a bar");
  if (document.querySelector("dialog.sheet[open]")) out.push("the player is open on a fresh load");
  return out;
}
"""
DECLUTTER_PAGES = ("/", "/no-lock-named/", "/worry-or-sweep/", "/timeline/", "/listen/", "/about/")


DECLUTTER_PARTS = ("pages", "player", "voice", "part", "nav")


def declutter_sweep(pw: Playwright, base: str, langs: tuple[str, ...], parts: tuple[str, ...] = DECLUTTER_PARTS) -> int:  # noqa: C901, PLR0915
    """The declutter design: one trigger per audio, said once, author first.

    Phone (Chromium, touch) and wide, fresh storage, every language: the probe above on each page type; the nav
    and the tags at 320; the stamps on Worry or Sweep; the status line of the timeline; a part's tag.
    """
    problems: list[str] = []
    i18n = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))
    browser = pw.chromium.launch()

    def new(phone: bool, width: int = 390, *, hold: bool = True):  # noqa: ANN202
        size = {"viewport": {"width": width, "height": 844}, "has_touch": True, "is_mobile": True} if phone else {"viewport": {"width": 1280, "height": 900}}
        return held(browser.new_context(**size)) if hold else browser.new_context(**size)

    try:
        for lang in langs:
            code = lang.strip("/") or "en"
            for phone in (True, False) if "pages" in parts else ():
                ctx = new(phone, hold=False)
                page = ctx.new_page()
                page.set_default_timeout(15000)
                page.on("pageerror", lambda e, lang=lang: problems.append(f"{lang}/ declutter: script error: {str(e)[:200]}"))
                for path in DECLUTTER_PAGES:
                    page.goto(f"{base}{lang}{path}", wait_until="load")
                    page.wait_for_selector(".dock:not([hidden])", state="attached")
                    if path not in ("/about/",):
                        page.wait_for_selector(".otto-slot:not([hidden]), .eps", state="attached")
                    page.wait_for_timeout(150)
                    where = f"{lang}{path} {'phone' if phone else 'wide'}"
                    for p in page.evaluate(DECLUTTER_PROBE, [f"{lang}{path}", code, phone]):
                        problems.append(f"{where}: {p}")
                    if path == "/worry-or-sweep/":
                        stamps = page.locator(".wos-verdict .stamp").count()
                        dated = page.evaluate("[...document.querySelectorAll('.wos-edition')].map(e => [e.querySelector('.otto-slot').dataset.listenDate, e.querySelectorAll('.otto-slot:not([hidden])').length])")
                        have = {x["date"] for x in audio_manifest()["editions"]}  # type: ignore[union-attr]
                        if not stamps or page.locator(".wos-verdict .chip").count():
                            problems.append(f"{where}: the verdicts are not stamps")
                        if [(day in have) * 1 for day, _ in dated] != [n for _, n in dated]:
                            problems.append(f"{where}: a tag per edition with audio and none without: {dated}")
                    if path == "/timeline/":
                        status = page.locator(".tl-scan p.meta").inner_text()
                        found = re.findall(r"\d{4}年\d{1,2}月\d{1,2}日" if code == "zh" else r"\d{1,2}\.? [^\d\s,.]+\.? \d{4}", status)
                        if len(found) != len(set(found)):
                            problems.append(f"{where}: the status line says a date twice: {status[:80]}")
                        if not page.locator(".tl-scan .otto-slot:not([hidden])").count():
                            problems.append(f"{where}: no tag on the timeline's status row")
                        elif not re.search(i18n[code]["listen_new_entries"], page.locator(".tl-scan .otto-slot").inner_text(), re.IGNORECASE):
                            problems.append(f"{where}: the timeline's tag does not say new entries")
                    if path == "/listen/":
                        if page.locator(".ep-chip, .ep-inside, .listen-box").count() or page.get_by_text(i18n[code]["listen_parts"], exact=False).count() < 1:
                            problems.append(f"{where}: Listen still has chips or lost its parts")
                        if page.evaluate("document.querySelectorAll('.ep details').length") != page.evaluate("document.querySelectorAll('.ep').length"):
                            problems.append(f"{where}: an episode has more than its parts to open")
                        if not any(word in i18n[code]["listen_by"] for word in ("AI", "KI", "IA", "人工智能")):
                            problems.append(f"{where}: the credit does not say AI")
                        if page.locator(".listen-by").count() != 1:
                            problems.append(f"{where}: the credit line is not there exactly once")
                        if any(word in i18n[code]["listen_intro"] for word in ("AI", "KI", "IA", "人工智能")):
                            problems.append(f"{where}: the intro says the voice is an AI again")
                    if path == "/" and phone:
                        stamp = page.locator(".topbar-upd")
                        stamp.click()
                        page.wait_for_function("() => document.querySelector('#changed-when details').open")
                        page.wait_for_timeout(80)
                        got = page.evaluate("() => [document.getElementById('changed-when').getBoundingClientRect().top, document.querySelector('.topbar-tools').getBoundingClientRect().bottom]")
                        if got[0] < got[1] - 1:
                            problems.append(f"{where}: the change list lands under the top bar {got}")
                        page.goto(f"{base}{lang}/", wait_until="load")
                ctx.close()
            # The full player's collapse button clears the sheet's edges at 320, 375, 390, 430 and wide.
            for width in (320, 375, 390, 430, 1280) if "player" in parts else ():
                ctx = new(width < 700, width) if width < 700 else new(False)
                page = ctx.new_page()
                page.set_default_timeout(15000)
                page.goto(f"{base}{lang}/", wait_until="load")
                page.wait_for_selector(".otto-hero:not([hidden])")
                page.locator(".otto-hero .otto-tag").click()
                page.wait_for_selector("dialog.sheet[open]")
                page.wait_for_timeout(250)
                for p in page.evaluate(LISTEN_PROBE):
                    if "collapse" in p:
                        problems.append(f"{lang}/ player {width}px: {p}")
                ctx.close()
            if "voice" in parts:
                # The voice's model is named only on About and on Otto's own page, whatever the page.
                ctx = new(True)
                page = ctx.new_page()
                for path in ("/precision-and-recall/", "/p-doom/", "/letters/", "/tags/"):  # /team/ now leads to About
                    page.goto(f"{base}{lang}{path}", wait_until="load")
                    if page.evaluate("/Qwen/.test(document.body.innerText)"):
                        problems.append(f"{lang}{path}: the voice's model is named outside About and Otto's page")
                ctx.close()
            if "part" in parts:
                # A part's tag: the day's episode, near the part's start, the full player open, the captions on.
                ctx = new(True)
                page = ctx.new_page()
                page.set_default_timeout(15000)
                page.goto(f"{base}{lang}/", wait_until="load")
                page.wait_for_selector("[data-listen-tag='timeline']:not([hidden])")
                page.locator("[data-listen-tag='timeline'] .otto-tag").tap()
                page.wait_for_function(PLAYING)
                page.wait_for_selector("dialog.sheet[open]")
                at = page.evaluate(f"[{AUDIO}.currentSrc, {AUDIO}.currentTime]")
                if "episode=2026-12-05" not in at[0] or not TIMELINE_AT - 1 <= at[1] <= TIMELINE_AT + 12:
                    problems.append(f"{lang}/ part tag: not the episode near the part's start: {at}")
                if page.locator(".cc-btn").get_attribute("aria-pressed") != "true":
                    problems.append(f"{lang}/ part tag: the captions are not on")
                ctx.close()
            if "nav" in parts:
                # Phone nav: one line with Listen (nav_line_sweep has the rest); on the phone home the tag and the p(doom)
                # chip share a row at 375 and 390, also with a 22 minute episode.
                for width in (320, 375, 390, 600):
                    ctx = new(True, width)
                    page = ctx.new_page()
                    page.set_default_timeout(15000)
                    for path in DECLUTTER_PAGES[:5] if width == 320 else ("/",):
                        page.goto(f"{base}{lang}{path}", wait_until="load")
                        page.wait_for_selector(".dock:not([hidden])", state="attached")
                        page.wait_for_timeout(200)
                        info = page.evaluate("""() => { const as = [...document.querySelectorAll('nav.sitenav a')];
                            const vis = as.filter(a => a.getBoundingClientRect().width > 0 && !a.classList.contains('nav-home'));
                            const nav = document.querySelector('nav.sitenav');
                            return {rows: new Set(vis.map(a => Math.round(a.getBoundingClientRect().top / 10))).size,
                                    listen: vis.some(a => (a.getAttribute('href') || '').endsWith('/listen/')),
                                    scrolls: Math.max(...vis.map(a => a.getBoundingClientRect().right)) > nav.getBoundingClientRect().right}; }""")
                        where = f"{lang}{path} {width}"
                        if info["rows"] != 1 or not info["listen"]:
                            problems.append(f"{where}: the nav has {info['rows']} rows or lacks Listen")
                        if width in (375, 390) and path == "/":
                            same = page.evaluate("""() => { const t = document.querySelector('.hero-row .otto-tag'), c = document.querySelector('.hero-row > :not(.otto-slot)');
                                if (!t || !c) return null; const m = t.querySelector('.otto-meta'); m.textContent = m.textContent.replace(/\\d+/, '22'); const a = t.getBoundingClientRect(), b = c.getBoundingClientRect();
                                return Math.abs(a.top + a.height / 2 - (b.top + b.height / 2)) < 12; }""")
                            if not same:
                                problems.append(f"{where}: the tag and the p(doom) chip are not on one row ({same})")
                        for p in page.evaluate(DECLUTTER_PROBE, [f"{lang}{path}", code, True]):
                            if width == 320 and ("wraps" in p or "off the screen" in p):
                                problems.append(f"{where}: {p}")
                    ctx.close()
    except PlaywrightError as error:
        problems.append(f"declutter sweep stuck: {str(error).splitlines()[0][:200]}")
    browser.close()
    for problem in problems:
        sys.stdout.write(problem + "\n")
    sys.stdout.write(f"declutter: one trigger per audio, said once, author first, {len(problems)} problems\n")
    return len(problems)


def player_open(pw: Playwright, base: str, only: int | None = None) -> int:
    """A phone's play opens the full player all the way: from a tag, a row and the bar's play button, on a fresh
    load and after an earlier collapse, in WebKit (iPhone 15 Pro) and Chromium at 390x844 and 375x667: the sheet fills
    90% of the height at least, the text is in view and scrolls inside it, the controls are pinned at the foot."""
    problems: list[str] = []
    seeded = "try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('hardfelt-listen', '{\"key\":\"-\",\"t\":0,\"o\":0}') } } catch {}"
    configs = [
        ("webkit", pw.devices["iPhone 15 Pro"], "iPhone 15 Pro"),
        ("chromium", {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}, "390x844"),
        ("chromium", {"viewport": {"width": 375, "height": 667}, "has_touch": True, "is_mobile": True}, "375x667"),
    ]
    measure = """() => {
      const s = document.querySelector('dialog.sheet'), r = s.getBoundingClientRect(), vh = innerHeight;
      const q = (sel) => { const e = s.querySelector(sel); return e && e.getBoundingClientRect(); };
      const cc = q('.cc-scroll'), play = q('.pl-play'), close = q('.sheet-close');
      return {open: s.open, share: r.height / vh, bottom: r.bottom, vh, cc: cc && [cc.height, cc.top], play: play && [play.top, play.bottom],
        close: close && [close.top - r.top, r.right - close.right], scroll: cc ? s.querySelector('.cc-scroll').scrollHeight >= 0 : false};
    }"""
    for engine, device, name in configs if only is None else configs[only : only + 1]:
        browser = getattr(pw, engine).launch()
        for how in ("hero tag", "bar play", "listen row"):
            ctx = held(browser.new_context(**device))
            ctx.add_init_script(seeded)  # an earlier collapse left 'o':0 behind
            page = ctx.new_page()
            page.set_default_timeout(15000)
            where = f"player {engine} {name} {how}"
            try:
                page.goto(base + ("/listen/" if how == "listen row" else "/"), wait_until="load")
                page.wait_for_selector(".dock:not([hidden])")
                if how == "hero tag":
                    page.locator(".otto-hero .otto-tag").tap()
                elif how == "listen row":
                    page.wait_for_selector(".ep-toc button")
                    page.locator(".ep-toc button").first.tap()
                else:
                    page.locator(".dk-main").tap()
                page.wait_for_selector("dialog.sheet[open]")
                page.wait_for_function(f"() => {AUDIO}.currentTime > 0.3")
                page.wait_for_timeout(300)
                m = page.evaluate(measure)
                vh = m["vh"]
                if m["share"] < 0.9:
                    problems.append(f"{where}: the player fills {m['share']:.0%} of the height")
                if m["bottom"] < vh - 1.5:
                    problems.append(f"{where}: the player does not reach the bottom ({m['bottom']} of {vh})")
                if m["play"] and m["play"][1] < vh - 170:
                    problems.append(f"{where}: the controls are not pinned at the foot {m['play']} of {vh}")
                if not m["cc"] or m["cc"][0] < 90:
                    problems.append(f"{where}: no room for the text {m['cc']}")
                if not m["play"] or m["play"][1] > vh + 0.5 or m["play"][0] < 0:
                    problems.append(f"{where}: the play button is out of reach {m['play']}")
                if m["close"][0] < 10 or m["close"][1] < 10:
                    problems.append(f"{where}: the collapse button is cramped {m['close']}")
                # Collapsed, the bar's chevron or play opens it again.
                page.locator(".sheet-close").tap()
                page.wait_for_selector("dialog.sheet:not([open])", state="attached")
                page.locator(".dk-play").tap()  # pauses
                page.wait_for_function(f"() => {AUDIO}.paused")
                page.locator(".dk-play").tap()  # plays again: open again
                page.wait_for_selector("dialog.sheet[open]")
            except PlaywrightError as error:
                problems.append(f"{where}: stuck at {stuck(error)}: {str(error).splitlines()[0][:160]}")
            ctx.close()
        browser.close()
    for problem in problems:
        sys.stdout.write(problem + "\n")
    sys.stdout.write(f"player: opens all the way, {len(problems)} problems\n")
    return len(problems)


SHORTS_PROBE = """(el) => {
  const out = [], R = (e) => e.getBoundingClientRect();
  const frame = el.querySelector('.short-frame'), band = el.querySelector('.short-band'), b = R(band), vw = innerWidth, vh = innerHeight;
  const m = el.querySelector('.short-film') || [...el.querySelectorAll('.short-pic')].find((p) => R(p).width > 0 && R(p).left >= R(frame).left - 1);
  if (m) {
    const r = R(m), w = +m.getAttribute('width'), h = +m.getAttribute('height'), k = Math.min(r.width / w, r.height / h);
    const fw = w * k, fh = h * k, left = r.left + (r.width - fw) / 2, top = r.top;  // contain, kept to the top
    const film = el.classList.contains('is-film');
    // a film's card ends above its last fifth; a picture's words reach its foot
    const clear = film ? top + fh * 0.8 : top + fh;
    const across = b.left < left + fw - 1 && b.right > left + 1;
    if (across && b.top + 10 < clear - 1) out.push(`the band (top ${Math.round(b.top)}) covers the card (clear to ${Math.round(clear)})`);
    if (top + fh > vh + 1 || left < -1 || left + fw > vw + 1) out.push('the film or picture leaves the screen');
  }
  for (const x of el.querySelectorAll('.short-band .short-btn, .short-band .share-go, .short-band .short-title, .short-band .short-by')) {
    const r = R(x);
    if (r.width && (r.left < -1 || r.right > vw + 1 || r.top < -1 || r.bottom > vh + 1)) out.push(`${x.className} off the screen`);
    if (x.scrollWidth > x.clientWidth + 1 && !x.matches('.short-btn, .share-go')) out.push(`${x.className} spills sideways`);
  }
  const btns = [...el.querySelectorAll('.short-band .short-actions > :not(.pr)')].map((x) => (x.querySelector('summary') || x)).map(R).filter((r) => r.width);
  for (let i = 0; i < btns.length; i++) for (let j = i + 1; j < btns.length; j++) {
    const a = btns[i], c = btns[j];
    if (a.left < c.right - 1 && c.left < a.right - 1 && a.top < c.bottom - 1 && c.top < a.bottom - 1) out.push('two buttons overlap');
  }
  const t = el.querySelector('.short-band .short-title'), k = el.querySelector('.short-band .short-kicker');
  if (t && k && R(k).width) { const tr = R(t); for (const r of btns) if (r.bottom > tr.top + 1 && r.top < tr.bottom - 1 && r.right > tr.left && r.left < tr.right) out.push('a button sits on the title'); }
  const back = document.querySelector('.stream-back'), sel = document.querySelector('.stream-filter');
  if (back && sel) { const a = R(back), c = R(sel); if (a.right > c.left + 1 && a.bottom > c.top) out.push('the head overlaps itself'); if (c.right > vw + 1) out.push('the filter leaves the screen'); }
  return out;
}"""


SLOW_STEP = 2.0  # seconds; a busy Mac needs some, a page that hangs needs more


def shorts_sweep(pw: Playwright, base: str, only: int | None = None) -> int:
    """The Shorts stream on an iPhone in WebKit and in Chromium, tall and short, a phone on its side and a desktop:
    for every Short, the band at its foot (words and buttons) never covers a word of the card (a film's first four
    fifths, a picture's whole height), nothing leaves the screen, no two buttons overlap, the head fits."""
    problems: list[str] = []
    if not (ROOT / "shorts" / "index.html").exists():
        return 0
    configs = [
        ("webkit", pw.devices["iPhone 15 Pro"], "iPhone 15 Pro"),
        ("webkit", {"viewport": {"width": 390, "height": 664}, "is_mobile": True, "has_touch": True}, "390x664"),
        ("chromium", {"viewport": {"width": 390, "height": 844}}, "390x844"),
        ("chromium", {"viewport": {"width": 375, "height": 667}}, "375x667"),
        ("webkit", {"viewport": {"width": 844, "height": 390}}, "844x390"),
        ("chromium", {"viewport": {"width": 1280, "height": 900}}, "1280x900"),
        ("chromium", {"viewport": {"width": 768, "height": 1024}}, "768x1024"),
    ]
    for engine, device, name in configs if only is None else configs[only : only + 1]:
        browser = getattr(pw, engine).launch()
        ctx = browser.new_context(**device)
        page = ctx.new_page()
        page.set_default_timeout(15000)
        try:
            page.goto(base + "/shorts/", wait_until="load")
            page.wait_for_timeout(300)
            for k in range(page.locator(".stream .short").count()):
                el = page.locator(".stream .short").nth(k)
                el.evaluate("(e) => e.scrollIntoView({block: 'start'})")
                page.wait_for_timeout(250)
                key = el.get_attribute("data-key")
                problems += [f"shorts {engine} {name} {key}: {p}" for p in el.evaluate(SHORTS_PROBE)]
                began = time.monotonic()  # with a film element per Short Safari took seconds here (24 December 2026)
                page.evaluate("1")
                if (took := time.monotonic() - began) > SLOW_STEP:
                    problems.append(f"shorts {engine} {name} {key}: the page answers after {took:.1f} s")
        except PlaywrightError as error:
            problems.append(f"shorts {engine} {name}: stuck at {stuck(error)}: {str(error).splitlines()[0][:160]}")
        ctx.close()
        browser.close()
    for problem in problems:
        sys.stdout.write(problem + "\n")
    sys.stdout.write(f"shorts: the band clear of every card, {len(problems)} problems\n")
    return len(problems)


# Every control and every line of text of a Short, its head and its arrows: no two boxes meet, none is cut off, every
# icon sits in the middle of its circle, and the column beside the film keeps one left and one right edge.
SHORT_BOXES = """(el) => {
  const out = [], R = (e) => e.getBoundingClientRect(), vw = innerWidth, vh = innerHeight, boxes = [];
  const shown = (e) => e && R(e).width > 0 && getComputedStyle(e).visibility !== 'hidden';
  const add = (name, rects) => rects.forEach((r) => { if (r.width > 1 && r.height > 1) boxes.push([name, r]); });
  const text = (sel, name) => el.querySelectorAll(sel).forEach((e) => {
    if (!shown(e)) return;
    const walk = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      const range = document.createRange(); range.selectNodeContents(t); add(name, [...range.getClientRects()]);
    }
    if (e.scrollWidth > e.clientWidth + 1) out.push(`${name} is cut off`);
  });
  const controls = {like: '.short-like', share: '.short-band .share-go', sound: '.short-sound',
    more: '.short-actions .short-more > summary', buy: '.short-keep > summary'};
  for (const [name, sel] of Object.entries(controls)) {
    const e = el.querySelector(sel);
    if (!shown(e)) continue;
    add(name, [R(e)]);
    const parts = [...e.children].filter(shown).map(R);
    if (e.scrollWidth > e.clientWidth + 1) out.push(`${name}: its content is cut off`);
    if (!parts.length) continue;
    const b = R(e), dx = (Math.min(...parts.map((r) => r.left)) + Math.max(...parts.map((r) => r.right)) - b.left - b.right) / 2;
    const dy = parts.map((r) => (r.top + r.bottom - b.top - b.bottom) / 2);
    if (Math.abs(dx) > 1.5 || dy.some((d) => Math.abs(d) > 1.5)) out.push(`${name}: not centred (${dx.toFixed(1)}, ${dy.map((d) => d.toFixed(1))})`);
  }
  text('.short-band .short-kicker', 'kicker'); text('.short-band .short-title', 'title');
  text('.short-band .short-by', 'signature');
  const steps = [...document.querySelectorAll('.stream-step button')].filter(shown);
  steps.forEach((e, i) => add(`arrow ${i}`, [R(e)]));
  ['.stream-back', '.stream-filter select', '.stream-unfilter'].forEach((sel) => { const e = document.querySelector(sel); if (shown(e)) add(sel, [R(e)]); });
  for (const [n, r] of boxes) if (r.left < -1 || r.right > vw + 1 || r.top < -1 || r.bottom > vh + 1) out.push(`${n} is off the screen`);
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const [n, a] = boxes[i], [m, c] = boxes[j];
    // lines of one paragraph may touch each other
    if (n !== m && a.left < c.right - 1 && c.left < a.right - 1 && a.top < c.bottom - 1 && c.top < a.bottom - 1) out.push(`${n} overlaps ${m}`);
  }
  const frame = R(el.querySelector('.short-frame')), band = R(el.querySelector('.short-band'));
  const row = el.querySelector('.short-actions'), title = el.querySelector('.short-title'), by = el.querySelector('.short-by');
  const buy = el.querySelector('.short-keep > summary'), last = R([...row.children].filter((e) => !e.matches('.pr')).pop());  // a Heinzel at the hat is no button
  if (shown(buy)) {  // beside the words, ending where the buttons end; in a narrow column under them
    const b = R(buy), column = band.left >= frame.right - 1;
    const beside = column && shown(by) ? by : title, top = R(beside).top;
    const bottom = column ? R(beside).bottom : (shown(by) ? R(by) : R(title)).bottom;
    if (Math.abs(b.right - last.right) > 1.5) out.push('the buy pill does not end with the buttons');
    const under = column && b.top >= (shown(by) ? R(by) : R(title)).bottom - 1;
    if (!under && (b.left < R(beside).right - 1 || Math.abs((b.top + b.bottom - top - bottom) / 2) > 6)) out.push('the buy pill is not beside the words');
    if (b.height < 43.5) out.push('the buy pill is too small to tap');
  }
  if (band.left >= frame.right - 1) {
    const first = R(row.firstElementChild), col = R(title), end = shown(buy) ? R(buy).right : col.right;
    if (Math.abs(first.left - col.left) > 1.5 || Math.abs(last.right - end) > 1.5) out.push(`the buttons (${Math.round(first.left)} to ${Math.round(last.right)}) do not span the column (${Math.round(col.left)} to ${Math.round(end)})`);
    const at = steps.map(R);
    if (at.length && Math.abs((Math.min(...at.map((r) => r.left)) + Math.max(...at.map((r) => r.right)) - col.left - end) / 2) > 1.5) out.push('the arrows are not centred over the column');
  }
  return [...new Set(out)];
}"""

MATRIX_WIDTHS = (320, 375, 390, 430, 768, 820, 1024, 1180, 1280, 1440, 1920, 2560)
MATRIX_HEIGHTS = (568, 667, 700, 844, 900, 1100, 1440)
MATRIX_MORE = ((844, 390), (667, 375), (1000, 780), (1280, 720), (2000, 1100))


# two frames for the new size, two more for shorts.js to measure the band
SETTLE = """(e) => new Promise((done) => { const f = (n) => n ? requestAnimationFrame(() => f(n - 1)) : done();
  e.scrollIntoView({block: 'start'}); f(4); })"""


MATRIX_COMBOS = (("", False), ("", True), ("/de", True), ("/fr", True), ("/fr", False), ("/zh", True))


def shorts_matrix(pw: Playwright, base: str, touches: tuple[bool, ...] = (True, False), combos: tuple[tuple[str, bool], ...] = MATRIX_COMBOS) -> int:
    """Shorts with and without a buy button, in every language, at every width and height: SHORT_BOXES. Phones (up to
    430 px wide, or on their side) are touch screens; the rest have a mouse, and so the two arrows."""
    problems: list[str] = []
    if not (ROOT / "shorts" / "index.html").exists():
        return 0
    have = sorted(str(p.parent.relative_to(ROOT / "shorts")) for p in (ROOT / "shorts").glob("*/*/index.html"))
    wanted = [k for k in ("snapshot/1", "attention/3", "pip-asks/1", "last-time/1") if k in have] or have[:3]
    sizes = [(w, h) for w in MATRIX_WIDTHS for h in MATRIX_HEIGHTS] + list(MATRIX_MORE)
    browser = pw.chromium.launch()
    for touch in touches:
        mine = [(w, h) for w, h in sizes if (w <= 430 or (h < 400)) == touch]
        for lang, answered in combos:
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, is_mobile=touch, has_touch=touch)
            if answered:
                ctx.add_init_script("try { localStorage.setItem('hardfelt-analytics', 'decline') } catch {}")
            page = ctx.new_page()
            page.set_default_timeout(15000)
            for key in wanted if not lang else wanted[:2]:
                slug, n = key.split("/")
                try:
                    page.goto(f"{base}{lang}/shorts/{key}/", wait_until="load")
                    el = page.locator(f"#{slug}-{n}")
                    for w, h in mine:
                        page.set_viewport_size({"width": w, "height": h})
                        el.evaluate(SETTLE)
                        when = "" if answered else " asking"
                        problems += [f"shorts {lang or '/en'} {key} {w}x{h}{when}: {p}" for p in el.evaluate(SHORT_BOXES)]
                except PlaywrightError as error:
                    problems.append(f"shorts {lang or '/en'} {key}: stuck at {stuck(error)}: {str(error).splitlines()[0][:160]}")
            ctx.close()
    browser.close()
    for problem in problems:
        sys.stdout.write(problem + "\n")
    sys.stdout.write(f"shorts: no box on another at any size, {len(problems)} problems\n")
    return len(problems)


def nav_line_sweep(pw: Playwright, base: str, langs: tuple[str, ...] = LANGS) -> int:
    """The sections are ONE line at every width in the four languages, never a second row (the owner, 12 December
    2026), with the same gap between any two; it fits without scrolling down to 320px."""
    problems: list[str] = []
    browser = pw.chromium.launch()
    page = browser.new_page()
    for lang in langs:
        for width in (320, 360, 375, 390, 430, 500, 599, 600, 699, 700, 750, 900, 1000, 1280, 1440):
            page.set_viewport_size({"width": width, "height": 800})
            page.goto(f"{base}{lang}/about/", wait_until="load")
            r = page.evaluate("""() => { const nav = document.querySelector('.sitenav');
              const as = [...nav.querySelectorAll('a')].filter((a) => a.offsetParent);
              /* the H alone, where its word does not stand beside it */
              const alone = (a) => a.querySelector('.nav-mark') && a.querySelector('.nav-mark').offsetWidth && !a.querySelector('span').offsetWidth;
              const boxes = as.map((a) => (alone(a) ? a.querySelector('.nav-mark') : a).getBoundingClientRect());
              const mid = boxes.map((b) => (b.top + b.bottom) / 2);
              const gaps = boxes.slice(1).map((b, i) => b.left - boxes[i].right);
              /* the underline is the link's box: it must be as wide as the words in it */
              const ruler = document.createElement('canvas').getContext('2d');
              const slack = as.filter((a) => !(a.querySelector('.nav-mark') && a.querySelector('.nav-mark').offsetWidth)).map((a) => {
                const s = getComputedStyle(a), span = a.querySelector('span');
                let word = span && !span.offsetWidth ? a.dataset.short : a.textContent.trim();
                if (s.textTransform === 'uppercase') word = word.toUpperCase();
                ruler.font = `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
                ruler.letterSpacing = s.letterSpacing === 'normal' ? '0px' : s.letterSpacing;
                return a.getBoundingClientRect().width - ruler.measureText(word).width; });
              const n = nav.getBoundingClientRect(), on = nav.querySelector('[aria-current="page"]').getBoundingClientRect();
              const rows = new Set(boxes.map((b) => Math.round(b.top))).size;
              return {slack: Math.max(...slack.map(Math.abs)), n: as.length, spread: Math.max(...mid) - Math.min(...mid), min: Math.min(...gaps), max: Math.max(...gaps),
                      listen: as.some((a) => a.getAttribute('href').endsWith('/listen/')),
                      scrolls: nav.scrollWidth > nav.clientWidth + 1, scroller: getComputedStyle(nav).overflowX === 'auto',
                      seen: on.left >= n.left - 1 && on.right <= n.right + 1,
                      right: n.right, page: document.documentElement.scrollWidth, vw: innerWidth}; }""")
            where = f"nav {lang or '/en'} {width}px"
            bare = width < {"/de": 375, "/fr": 420}.get(lang, 360)  # no room for the mark there
            if r["n"] != (7 if bare else 8) or not r["listen"]:
                problems.append(f"{where}: {r['n']} links, Listen {r['listen']}")
            if r["spread"] > 6:
                problems.append(f"{where}: the sections take more than one line")
            if r["min"] < 7.5 or r["max"] - r["min"] > 1.5:
                problems.append(f"{where}: unequal or crowded gaps, {r['min']:.1f} to {r['max']:.1f}px")
            if r["slack"] > 2.5:
                problems.append(f"{where}: an underline is {r['slack']:.1f}px off its words")
            if r["scrolls"] and width >= 360:
                problems.append(f"{where}: the line does not fit")
            if not r["seen"]:
                problems.append(f"{where}: the page in view is out of sight")
            if r["right"] > r["vw"] + 0.5 or r["page"] > r["vw"]:
                problems.append(f"{where}: the navigation runs past the edge")
    browser.close()
    for problem in problems:
        sys.stdout.write(problem + "\n")
    sys.stdout.write(f"nav: one line with equal gaps at every width, {len(problems)} problems\n")
    return len(problems)


def serve() -> tuple[http.server.ThreadingHTTPServer, str]:
    """Serve the repository root on a free local port."""
    handler = functools.partial(Quiet, directory=str(ROOT))
    server = Server(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def matrix_sweep(
    pw: Playwright, base: str, urls: list[str], theme: str, width: int, shots: str | None = None
) -> tuple[int, int, int]:
    """Every page given at one width in one theme: views, errors, warnings."""
    errors = warnings = 0
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    keep = f"localStorage.setItem('hardfelt-theme', {json.dumps(theme)})"
    ctx.add_init_script(f"try {{ {keep} }} catch {{}}")
    page = ctx.new_page()
    page.set_viewport_size({"width": width, "height": 900})
    for url in urls:
        page.goto(base + url, wait_until="load")
        for p in page.evaluate(PROBE):
            warn = p["kind"].startswith("warn")
            warnings += warn
            errors += not warn
            sys.stdout.write(f"{url} {width}px {theme}: {p['kind']}: {p['where']}\n")
        if shots and "imprint" not in url:
            Path(shots).mkdir(parents=True, exist_ok=True)
            name = (url.strip("/").replace("/", "_") or "en") + f"-{width}-{theme}.png"
            page.screenshot(path=str(Path(shots) / name), full_page=True)
    ctx.close()
    browser.close()
    return len(urls), errors, warnings


# Every check is a unit: a kind and plain (JSON) arguments, so that any process on any Mac can run it.
RUNNERS: dict[str, Callable[..., object]] = {
    "declutter": lambda pw, base, lang, part: declutter_sweep(pw, base, (lang,), (part,)),
    "player_open": lambda pw, base, config: player_open(pw, base, config),
    "listen": lambda pw, base, part: listen_sweep(pw, base, (part,)),
    "front": lambda pw, base, lang: front_sweep(pw, base, (lang,)),
    "shorts": lambda pw, base, config: shorts_sweep(pw, base, config),
    "shorts_matrix": lambda pw, base, touch, combo: shorts_matrix(pw, base, (touch,), (MATRIX_COMBOS[combo],)),
    "nav": lambda pw, base, lang: nav_line_sweep(pw, base, (lang,)),
    "bar": lambda pw, base, urls, theme, viewport, anchors: bar_sweep(pw, base, urls, (theme,), (tuple(viewport),), anchors),
    "order": lambda pw, base, lang: order_sweep(pw, base, (lang,)),
    "friend": lambda pw, base, lang: friend_sweep(pw, base, (lang,)),
    "newsletter": lambda pw, base, lang: newsletter_sweep(pw, base, (lang,)),
    "own_piece": lambda pw, base: own_piece_sweep(pw, base),
    "voice_model": lambda pw, base: voice_model_sweep(),
    "usage": lambda pw, base, lang, theme: usage_sweep(pw, base, (lang,), (theme,))[1],
    "matrix": lambda pw, base, urls, theme, width, shots: matrix_sweep(pw, base, urls, theme, width, shots),
}


def run_unit(pw: Playwright, base: str, unit: dict) -> tuple[int, int, int]:
    """Run one unit: matrix page views, errors, warnings."""
    got = RUNNERS[unit["kind"]](pw, base, **unit["args"])
    return got if isinstance(got, tuple) else (0, int(got), 0)


def unit(kind: str, **args: object) -> dict:
    """A unit of work."""
    return {"kind": kind, "args": args}


def chunks(items: list[str], size: int) -> list[list[str]]:
    """The list in pieces of a size."""
    return [items[i : i + size] for i in range(0, len(items), size)]


def bar_units(urls: list[str], themes: tuple[str, ...] = THEMES, viewports: tuple = BAR_VIEWPORTS) -> list[dict]:
    """The top bar on the pages given, by theme and viewport; the anchors once for each."""
    out = []
    for theme in themes:
        for viewport in viewports:
            out += [
                unit("bar", urls=part, theme=theme, viewport=list(viewport), anchors=number == 0)
                for number, part in enumerate(chunks(urls, 40))
            ]
    return out


def matrix_units(urls: list[str], widths: tuple[int, ...], themes: tuple[str, ...], shots: str | None = None) -> list[dict]:
    """The pages given at the widths and themes given."""
    return [
        unit("matrix", urls=part, theme=theme, width=width, shots=shots)
        for theme in themes
        for width in widths
        for part in chunks(urls, 30)
    ]


def all_urls(langs: tuple[str, ...]) -> list[str]:
    """One page of every type in the languages given."""
    return [f"{lang}{p}" for lang in langs for p in page_paths()]


def shorts_units() -> list[dict]:
    """The Shorts stream on every device, and the matrix of sizes."""
    return [unit("shorts", config=i) for i in range(7)] + [
        unit("shorts_matrix", touch=touch, combo=i) for touch in (True, False) for i in range(len(MATRIX_COMBOS))
    ]


def build_units(args: argparse.Namespace) -> list[dict]:
    """The units of a run of everything (or of --quick, --only, --lang, --listen, --declutter)."""
    widths = (375, 1280) if args.quick else WIDTHS
    themes = ("light",) if args.quick else THEMES
    langs = tuple(x for x in LANGS if args.lang is None or x == (f"/{args.lang}" if args.lang != "en" else ""))
    urls = [args.only] if args.only else all_urls(langs)
    urls += [] if args.only or args.lang else ["/404.html"]
    declutter = [unit("declutter", lang=lang, part=part) for lang in langs for part in DECLUTTER_PARTS]
    declutter += [unit("player_open", config=i) for i in range(3)]
    if args.declutter:
        return declutter
    out: list[dict] = []
    if not (args.only or args.listen or args.quick):
        out += declutter
    if not (args.only or args.lang or args.quick):
        out += [unit("listen", part=part) for part in LISTEN_PARTS]
    if not (args.only or args.listen or args.quick):
        out += [unit("front", lang=lang) for lang in LANGS]
    if not (args.only or args.listen):
        out += shorts_units() + [unit("nav", lang=lang) for lang in LANGS]
    if not args.listen:
        out += bar_units(urls if not args.quick else urls[:12])
        out += [unit("order", lang=lang) for lang in langs]
        out += [unit("friend", lang=lang) for lang in langs]
        out += [unit("newsletter", lang=lang) for lang in langs]
    if not (args.only or args.listen):
        out += [unit("own_piece"), unit("voice_model")]
        out += [unit("usage", lang=lang, theme=theme) for lang in langs for theme in themes]
    if not args.listen:
        out += matrix_units(urls, widths, themes, str(args.shots) if args.shots else None)
    return out


def main() -> int:
    """Check every page at every width in both themes; print the problems; 1 when there is one."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--shots", type=Path)
    ap.add_argument("--only")
    ap.add_argument("--lang")
    ap.add_argument("--listen", action="store_true")
    ap.add_argument("--declutter", action="store_true", help="only the declutter sweep (one trigger per audio)")
    ap.add_argument("--changed", nargs="?", const="origin/main", metavar="REF",
                    help="only what the change against REF (default origin/main) can affect: for before a push")
    ap.add_argument("--parallel", action="store_true", help="split the checks over processes here and on --hosts")
    ap.add_argument("--hosts", default="pro,air,mini", help="ssh hosts that help with --parallel ('' for this Mac only)")
    ap.add_argument("--jobs", help="processes per machine, e.g. 4 or local=3,pro=8 (default: by cores and load)")
    ap.add_argument("--list", action="store_true", help="say what would run, run nothing")
    ap.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    import layout_parallel  # beside this file

    me = sys.modules[__name__]
    if args.worker:
        return layout_parallel.work(me)
    if args.changed:
        import layout_select

        units = layout_select.units(me, args.changed)
    else:
        units = build_units(args)
    if args.list:
        for u in units:
            sys.stdout.write(json.dumps(u, ensure_ascii=False)[:200] + "\n")
        sys.stdout.write(f"{len(units)} units\n")
        return 0
    if not units:
        sys.stdout.write("layout: nothing in this change touches a page; nothing checked\n")
        return 0
    if args.parallel:
        return layout_parallel.coordinate(me, units, args)
    server, base = serve()
    views = errors = warnings = 0
    try:
        with sync_playwright() as pw:
            for u in units:
                got = run_unit(pw, base, u)
                views, errors, warnings = views + got[0], errors + got[1], warnings + got[2]
    finally:
        server.shutdown()
    sys.stdout.write(f"layout: {views} page views, {errors} problems, {warnings} warnings\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
