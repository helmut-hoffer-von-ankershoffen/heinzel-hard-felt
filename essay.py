"""The series "The year ahead": fifteen essays, one for the whole year and one per night of the band's New Year's Eve set.

An essay is a post like every other. What it has beside one stands in `data/essays.yaml` (JSON, which is valid YAML), by the post's slug:

    {"no": 5, "online": "2026-12-24", "teased": false,
     "title": "Summit", "place": <4>, "audio": "https://latent-heinzels.com/media/...mp3", "seconds": 286,
     "film": "https://latent-heinzels.com/media/...mp4", "film_seconds": 69, "film_shows": "...", or all three absent, "short": {"fr": "..."} or absent,
     "bets": [{"bet": <4>, "odds": 75, "decides": "https://...", "silent": <4>}]}

Where the button under each film leads on YouTube stands alone in `data/essays-youtube.json`, by the essay's number: to change one, change its line and build.

<4> is a text in the four languages. Number 0 is the opening essay: its track is the whole set, its night the set's own page.

**The day.** All fifteen are public from the day they went online (`online`), each under its own address, in the sitemap and on /essays/.
The post's own `date` is its planned day, and until that day (Berlin time) it is on no list of the site: not on the front page, not in the
feeds, the tag pages, an author's page or the counts. `posts_of` leaves them out, so the first build of the day brings it in and nobody
has to do anything; until that build (it is in the evening) essay-due.js puts the day's essays on the front page and moves them on /essays/. `teased` puts three of them on the front page before that. In the structured data `datePublished` is `online`, the
true day: search engines want no date in the future, and the planned day is not when the page went public.
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from collections.abc import Callable

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "essays.yaml"
TUBE = ROOT / "data" / "essays-youtube.json"
LANGS = ("en", "de", "fr", "zh")
SET = "https://latent-heinzels.com"
FOLDER = "stay-close-until-we-see-the-light"
NIGHTS = 14
_RAW: dict[str, dict] = json.loads(DATA.read_text(encoding="utf-8")) if DATA.is_file() else {}
_TUBE: dict[str, str] = json.loads(TUBE.read_text(encoding="utf-8")) if TUBE.is_file() else {}


def _stop(slug: str, problem: str) -> None:
    raise SystemExit(f"build failed: data/essays.yaml: {slug}: {problem}")


def _four(slug: str, what: str, text: object, *, empty: bool = False) -> None:
    if not isinstance(text, dict) or set(text) != set(LANGS) or not all(isinstance(v, str) and (empty or v.strip()) for v in text.values()):
        _stop(slug, f"{what} needs a text in {', '.join(LANGS)}")


def check(slugs: set[str]) -> None:
    """Every entry has its form and belongs to a post; no two share a number."""
    numbers: set[int] = set()
    for slug, e in _RAW.items():
        if slug not in slugs:
            _stop(slug, "no such post")
        if unknown := set(e) - {"no", "online", "teased", "title", "place", "audio", "seconds", "film", "film_seconds", "film_shows", "bets", "short"}:
            _stop(slug, f"unknown {', '.join(sorted(unknown))}")
        if e["no"] in numbers or not 0 <= e["no"] <= NIGHTS:
            _stop(slug, f"number {e['no']} is taken or no night of the set")
        numbers.add(e["no"])
        if date.fromisoformat(e["online"]) > today():
            _stop(slug, "`online` is the day it really went public, never one to come")
        _four(slug, "place", e["place"])
        for b in e["bets"]:
            _four(slug, "bet", b["bet"])
            _four(slug, "silent", b["silent"], empty=True)
            if not 1 <= b["odds"] <= 99:
                _stop(slug, "odds are percent, 1 to 99")
    if set(_TUBE) != {str(n) for n in numbers}:
        raise SystemExit("build failed: data/essays-youtube.json: one address for each essay, by its number")
    for n, address in _TUBE.items():
        if urlparse(address).scheme != "https" or urlparse(address).hostname not in {"www.youtube.com", "youtu.be"}:
            raise SystemExit(f"build failed: data/essays-youtube.json: {n}: an https address on www.youtube.com or youtu.be")


def today() -> date:
    """The day in Berlin; HARD_FELT_TODAY sets another one, to look at a day to come."""
    said = os.environ.get("HARD_FELT_TODAY", "")
    return date.fromisoformat(said) if said else datetime.now(ZoneInfo("Europe/Berlin")).date()


def of(slug: str) -> dict | None:
    """What the data says about this post, if it is an essay."""
    return _RAW.get(slug)


def coming(p: object) -> bool:
    """An essay whose planned day has not come: public under its address, on no list yet."""
    return of(p.slug) is not None and p.date > today()


def posts_of(posts: list) -> list:
    """The posts the site's lists, feeds and counts know today."""
    return [p for p in posts if not coming(p)]


def first(posts: list) -> list:
    """The front page's order: an essay never takes the place of the newest article (ruling 284)."""
    lead = next((p for p in posts if not of(p.slug)), None)
    return posts if lead is None else [lead, *(p for p in posts if p is not lead)]


def short(slug: str, lang: str) -> str:
    """A shorter title for the browser's tab and the result lists, where the essay's own is too long for them."""
    return (of(slug) or {}).get("short", {}).get(lang, "")


def online(p: object) -> date:
    """The true day a page went public: for an essay `online`, for every other post its date."""
    e = of(p.slug)
    return date.fromisoformat(e["online"]) if e else p.date


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02}"


def home(lang: str) -> str:
    return f"{SET}{'' if lang == 'en' else '/' + lang}/{FOLDER}/"


def player(slug: str, t: dict[str, str], lang: str) -> str:
    """The essay's track as one quiet line: a button, the title, the city, the time. Nothing loads before the press."""
    e = of(slug)
    if not e:
        return ""
    whole = e["no"] == 0
    kicker = t["es_set"] if whole else t["es_nth"].replace("{n}", str(e["no"]))
    where = home(lang) if whole else f"{home(lang)}{e['no']}/"
    return f"""<section class="es-track" aria-label="{escape(t["es_track"])}">
  <button class="es-button" type="button" aria-pressed="false" aria-label="{escape(t["es_play"])}: {escape(e["title"])}" data-play="{escape(t["es_play"])}: {escape(e["title"])}" data-pause="{escape(t["es_pause"])}" hidden>
    <svg viewBox="0 0 24 24" aria-hidden="true"><path class="on" d="M8 5v14l11-7z"/><path class="off" d="M7 5h3.6v14H7zM13.4 5H17v14h-3.6z"/></svg></button>
  <p class="es-name"><span class="es-kicker">{escape(kicker)}</span> <a href="{where}" lang="en">{escape(e["title"])}</a> <span class="es-place">{escape(e["place"][lang])}</span></p>
  <p class="es-time"><span class="es-now">0:00</span> / {clock(e["seconds"])}</p>
  <input class="es-line" type="range" min="0" max="{int(e["seconds"])}" value="0" step="1" aria-label="{escape(t["es_seek"])}" hidden>
  <audio preload="none" src="{escape(e["audio"])}"></audio>
  <noscript><audio controls preload="none" src="{escape(e["audio"])}"></audio></noscript>
</section>"""


def film(slug: str, t: dict[str, str], lang: str) -> str:
    """The short film of the night, upright, silent and in a loop until somebody taps for the sound; under it the button to YouTube and the way to the whole night."""
    e = of(slug)
    if not e:
        return ""
    n = e["no"]
    movie = f"{home(lang)}movie/{n}/" if n else f"{home(lang)}movie/"
    still = picture_of(e)
    if e.get("film"):
        inner = f"""<video class="es-video" muted loop playsinline preload="none" poster="{still}" width="720" height="1280" data-src="{escape(e["film"])}" aria-label="{escape(t["es_film"])}: {escape(e["title"])}"></video>
      <button class="es-sound" type="button" aria-pressed="false" data-on="{escape(t["es_sound_off"])}" data-off="{escape(t["es_sound_on"])}" hidden>{escape(t["es_sound_on"])}</button>
      <noscript><video controls playsinline preload="none" poster="{still}" src="{escape(e["film"])}"></video></noscript>"""
    else:
        size = 'width="546" height="700"' if n == 0 else 'width="720" height="1280"'  # the opening essay shows the set's own cover
        inner = f'<a href="{movie}"><img src="{still}" {size} loading="lazy" alt="{escape(t["es_film"])}"></a>'
    # a plain link: nothing of YouTube is loaded before the tap
    tube = f'''<a class="es-tube" target="_blank" rel="noopener" href="{escape(_TUBE[str(n)])}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>{escape(t["es_youtube_track" if n else "es_youtube"])}</a>'''
    return f"""<figure class="es-film">
    <div class="es-frame{" es-still" if not e.get("film") else ""}">{inner}</div>
    <figcaption>{tube}<a href="{movie}">{escape(t["es_whole_set" if n == 0 else "es_whole_night"])}</a></figcaption>
  </figure>"""


def picture_of(e: dict) -> str:
    """The film's cover; its address changes with the film, so that nobody sees the picture of an older cut."""
    cut = Path(e["film"]).stem.rpartition("-")[2] if e.get("film") else ""
    return f"/images/essays/film-{e['no']:02}.jpg" + (f"?v={cut}" if cut else "")


def film_ld(p: object, t: dict[str, str], lang: str, site: str) -> list[dict[str, object]]:
    """The film as structured data for search engines; nothing for a post without one."""
    e = of(p.slug)
    if not e or not e.get("film"):
        return []
    return [
        {
            "@context": "https://schema.org",
            "@type": "VideoObject",
            "name": f"{e['title']}, {e['place'][lang]}",
            "description": f"{t['es_film']}: {e['title']}. {t['es_nth'].replace('{n}', str(e['no']))}.",
            "thumbnailUrl": f"{site}{picture_of(e)}",
            "uploadDate": f"{e['online']}T08:00:00+01:00",
            "duration": f"PT{e['film_seconds']}S",
            "contentUrl": e["film"],
            "transcript": f"What the film shows: {e['film_shows']}",
            "inLanguage": "en",
        }
    ]


def with_film(body: str, slug: str, t: dict[str, str], lang: str) -> str:
    """The article's text with its film after the first third, between two paragraphs and never before one that is only a heading."""
    figure = film(slug, t, lang)
    if not figure:
        return body
    parts = body.split("</p>\n")
    at = max(1, round(len(parts) / 3))
    return "</p>\n".join(parts[:at]) + "</p>\n" + figure + "\n" + "</p>\n".join(parts[at:])


def with_track(body: str, slug: str, t: dict[str, str], lang: str) -> str:
    """The article's text with its track after the second paragraph (the owner, 25 December 2026: in the text, not under it)."""
    line = player(slug, t, lang)
    parts = body.split("</p>\n", 2)
    return f"{'</p>\n'.join(parts[:2])}</p>\n{line}\n{parts[2]}" if line and len(parts) == 3 else f"{line}\n{body}"


def bets(slug: str, t: dict[str, str], lang: str) -> str:
    """The author's own bets, marked as such: how sure, what exactly, who counts, and what holds if nobody does."""
    e = of(slug)
    if not e or not e["bets"]:
        return ""

    def one(b: dict) -> str:
        host = urlparse(b["decides"]).netloc.removeprefix("www.")
        counted = f'{escape(t["es_decides"])} <a rel="noopener" href="{escape(b["decides"])}">{escape(host)}</a>' if host else ""
        fine = " · ".join(x for x in (counted, escape(b["silent"][lang])) if x)
        return f"""<li><p class="es-odds"><b>{b["odds"]}</b> %</p>
    <div><p class="es-bet">{escape(b["bet"][lang])}</p>{f'<p class="es-fine">{fine}</p>' if fine else ""}</div></li>"""

    return f"""
  <section class="es-bets" aria-labelledby="bets">
  <h2 class="frame-head" id="bets">{escape(t["es_bets"])}</h2>
  <p class="es-note">{escape(t["es_bets_note"])}</p>
  <ul>{"".join(one(b) for b in e["bets"])}</ul>
</section>"""


def series_line(slug: str, t: dict[str, str], lang: str) -> str:
    """Under the essay the way back to its night on the band's site, where one hears and sees it (from the opening one to "Your number"), then the way to the other fourteen."""
    e = of(slug)
    if not e:
        return ""
    n, pre = e["no"], "" if lang == "en" else f"/{lang}"
    colon = {"fr": "\u00a0: ", "zh": "："}.get(lang, ": ")
    back = f'<a href="{home(lang)}{n}/">{escape(t["es_hear_night"])}{colon}<span lang="en">{escape(e["title"])}</span></a>' if n else f'<a href="{home(lang)}2027/#your-number">{escape(t["es_hear_set"])}</a>'
    return f'\n  <p class="es-all">{back}</p>\n  <p class="es-all"><a href="{pre}/essays/">{escape(t["es_all"])}</a></p>'


def _card(p: object, lang: str, long_date: Callable, square: Callable, *, line: bool) -> str:
    v = p.versions[lang]
    # A day to come is a plan, no date of anything on this page: only a day that has come is a <time> (dated.py reads those).
    said_day = long_date(p.date, lang)
    day = f'<span class="meta">{said_day}</span>' if coming(p) else f'<time class="meta" datetime="{p.date.isoformat()}">{said_day}</time>'
    said = f'\n    <p class="es-one">{escape(v.description)}</p>' if line else ""
    due = f' data-essay-day="{p.date.isoformat()}"' if coming(p) else ""
    return f"""  <li class="card"{due}>
    <a class="card-picture" href="{p.path(lang)}" tabindex="-1" aria-hidden="true">{square(p, v.hero_alt)}</a>
    {day}
    <h3 class="card-title"><a href="{p.path(lang)}">{escape(v.title)}</a></h3>
    <p class="entry-author">{escape(v.author)}</p>{said}
  </li>"""


def teased(posts: list) -> list:
    """The three of the front page's row, as long as one of them has not come; while they stand there, they are not in the list below."""
    chosen = sorted((p for p in posts if (of(p.slug) or {}).get("teased")), key=lambda p: of(p.slug)["no"])
    return chosen if any(coming(p) for p in chosen) else []


def band(posts: list, t: dict[str, str], lang: str, long_date: Callable, square: Callable) -> str:
    """The front page's three teasers of the series, until the last of them has come: then all stand in the list below."""
    chosen = teased(posts)
    if not chosen:
        return ""
    return f"""<section class="es-band" aria-labelledby="es-band">
  <h2 class="contents-head" id="es-band">{escape(t["es_series"])}</h2>
  <ol class="cards">
{chr(10).join(_card(p, lang, long_date, square, line=False) for p in chosen)}
  </ol>
</section>"""


def due(posts: list, version: Callable, card: Callable) -> str:
    """The cards of the essays to come, for essay-due.js: a day begins at midnight, the site is built in the evening."""
    waiting = sorted((p for p in posts if coming(p)), key=lambda p: of(p.slug)["no"])
    if not waiting:
        return ""
    return "".join(f'<template data-essay-day="{p.date.isoformat()}">{card(p)}</template>\n' for p in waiting) + due_script(version)


def due_script(version: Callable) -> str:
    return f'<script src="/essay-due.js?v={version("essay-due.js")}" defer></script>'


def overview(posts: list, t: dict[str, str], lang: str, long_date: Callable, square: Callable) -> str:
    """/essays/: first those that are out, the newest first, then those to come, the next one first; every link works already."""
    mine = sorted((p for p in posts if of(p.slug)), key=lambda p: of(p.slug)["no"])
    out = ""
    for key, some in (("es_out", [p for p in reversed(mine) if not coming(p)]), ("es_coming", [p for p in mine if coming(p)])):
        if some:
            cards = "\n".join(_card(p, lang, long_date, square, line=True) for p in some)
            out += f'\n<section aria-labelledby="{key}">\n<h2 class="contents-head" id="{key}">{escape(t[key])}</h2>\n<ol class="cards es-cards">\n{cards}\n</ol>\n</section>'
    return out


def head_tags(slug: str, version: Callable, *, clip: bool = False) -> str:
    """The style sheet and script of an essay, and of an article with the place for a `clip` beside it (clip.py). Other pages load
    neither, the front page and /essays/ only the sheet."""
    if not of(slug) and not clip:
        return ""
    fill = "" if of(slug) else f'\n<script src="/clip.js?v={version("clip.js")}" defer></script>'
    return f'\n<link rel="stylesheet" href="/essay.css?v={version("essay.css")}">\n<script src="/essay.js?v={version("essay.js")}" defer></script>' + fill
