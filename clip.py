"""The short beside an article (the owner, 25 December 2026): every article has one from the band's albums, in the margin under the key facts.

A page holds only an empty place with its own words and two small scripts; which film stands there says one list for the whole site,
`/clips.json`. So a new album is promoted without touching a page: its films go into `data/clips.json`, `python build.py` writes the list
anew, and every article shows them from then on.

`data/clips.json` is where a person writes:

    "front":    [] or the albums that come first now, ["the-new-album"]: while one stands here, every article shows a film of it
    "films":    the shorts by their key: {"album", "title", "film", "still", "youtube", "more", "way": "album" or "night", "tags"};
                `more` is the way to the rest of it, with {lang} where the band's site has its language ("" or "/de")
    "nights":   the tags that go with each night of the second album, whose film, title and place are the essay's own (essay.py)
    "articles": the film somebody chose for an article

An article nobody chose for gets one by itself: of those that share a tag with it, the one the articles before it used least. So a new
article needs nothing, and no article changes its film because a later one came.

On a wide screen the short stands in the second column of the article's grid, below the key facts; on a narrow one far below the
text, after "Read next" (clip.js moves it), never in the text or beside the question at its end. Look and behaviour are the essays' (essay.css, essay.js), the place is filled by clip.js: silent and in a loop until
somebody taps, and nothing of YouTube is loaded before a tap. An essay keeps its own film in its text and gets none of these.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from urllib.parse import urlparse

import essay

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "clips.json"
BAND = {"latent-heinzels.com"}
TUBES = {"www.youtube.com", "youtu.be"}
FIELDS = {"album", "title", "film", "still", "youtube", "more", "way", "tags"}
_RAW: dict = json.loads(DATA.read_text(encoding="utf-8")) if DATA.is_file() else {"front": [], "films": {}, "nights": {}, "articles": {}}


def _stop(problem: str) -> None:
    raise SystemExit(f"build failed: data/clips.json: {problem}")


def _nights() -> dict[str, dict]:
    """The second album's films as entries like the others, from the essays' own data."""
    out = {}
    for key, tags in _RAW["nights"].items():
        e = next((e for e in essay._RAW.values() if key == f"night-{e['no']:02}" and e["no"] and e.get("film")), None)
        if e is None:
            _stop(f"{key}: no essay has a film of that night")
        more = f"{essay.SET}{{lang}}/{essay.FOLDER}/movie/{e['no']}/"
        out[key] = {"album": essay.FOLDER, "title": e["title"], "film": e["film"], "still": essay.picture_of(e), "youtube": essay._TUBE[str(e["no"])], "more": more, "way": "night", "tags": tags}
    return out


def films() -> dict[str, dict]:
    return _RAW["films"] | _nights()


def check(slugs: set[str], tags: set[str]) -> None:
    """Every film has its form, every choice names an article and a film that exist."""
    every = films()
    for key, f in every.items():
        if set(f) != FIELDS or f["way"] not in ("album", "night"):
            _stop(f"{key}: {', '.join(sorted(FIELDS))}, nothing else; `way` is album or night")
        if not (ROOT / f["still"].partition("?")[0].lstrip("/")).is_file():
            _stop(f"{key}: no picture {f['still']}")
        for address, hosts in ((f["film"], BAND), (f["more"].replace("{lang}", ""), BAND), (f["youtube"], TUBES)):
            if urlparse(address).scheme != "https" or urlparse(address).hostname not in hosts:
                _stop(f"{key}: {address} is no https address on {' or '.join(sorted(hosts))}")
        if unknown := set(f["tags"]) - tags:
            _stop(f"{key}: unknown tag {', '.join(sorted(unknown))}")
    if gone := set(_RAW["front"]) - {f["album"] for f in every.values()}:
        _stop(f"front: no film of {', '.join(sorted(gone))}")
    for slug, key in _RAW["articles"].items():
        if slug not in slugs or essay.of(slug):
            _stop(f"articles: {slug} is no article")
        if key not in every:
            _stop(f"articles: {slug}: no film {key}")


def chosen(posts: list) -> dict[str, str]:
    """The film of every article, by its slug. Where an album stands in front, only its films count, and a choice only if it is one of them;
    else the one named in the data. The rest: the least used of those that fit, in the order the articles came."""
    every = films()
    pool = [k for k, f in every.items() if not _RAW["front"] or f["album"] in _RAW["front"]]
    used, out = dict.fromkeys(pool, 0), {}
    for p in sorted((p for p in posts if not essay.of(p.slug)), key=lambda p: (p.date, p.slug)):
        key = _RAW["articles"].get(p.slug)
        if key not in used and pool:
            shared = {k: len(set(p.tags) & set(every[k]["tags"])) for k in pool}
            fits = [k for k in pool if shared[k]] or pool
            key = min(fits, key=lambda k: (used[k], -shared[k], pool.index(k)))
        if key in used:
            used[key] += 1
            out[p.slug] = key
    return out


def listing(posts: list) -> str:
    """`/clips.json`, the one file that decides what stands beside the articles."""
    keep = ("title", "film", "still", "youtube", "more", "way")
    picked = chosen(posts)
    shown = {k: {f: v[f] for f in keep} for k, v in films().items() if k in picked.values()}
    return json.dumps({"films": shown, "articles": picked}, ensure_ascii=False, indent=1) + "\n"


def place(slug: str, t: dict[str, str], lang: str) -> str:
    """The empty place in an article's page, with the words of its language; clip.js fills it."""
    if essay.of(slug):
        return ""
    words = {"film": t["clip_film"], "by": t["clip_by"], "on": t["es_sound_on"], "off": t["es_sound_off"], "youtube": t["es_youtube_track"], "album": t["clip_album"], "night": t["es_whole_night"]}
    said = escape(json.dumps(words, ensure_ascii=False))
    return f'<figure class="es-film clip" data-article="{escape(slug)}" data-lang="{lang}" data-words="{said}" hidden></figure>'
