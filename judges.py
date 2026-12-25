"""Which model gave which score, and the figures that show it (ruling 330).

Every judging stands in scorecard.yaml with its model, model id and date. What it was is worked out here, never typed:

- **on its day**: the round an article came out with, the last one its first judging model gave on its first day;
- **looked back**: a judging of the same article by another model afterwards;
- **in the seat**: the judge's first model, then every model that has looked back. A model that never looked back stood
  in for a night or two: it gets its own shape and its name in the legend, and no mark as if it had taken over.

The upper figure holds two lines at most, however many models come: the scores of the day, and the newest model on every
article. The lower one puts the generations side by side on exactly the same articles. A model keeps its shape for good.
"""

from __future__ import annotations

import html
import math
from datetime import date
from typing import TYPE_CHECKING, NamedTuple

import axis

if TYPE_CHECKING:
    from collections.abc import Iterable

    from scores import Judging

ROLES = ("precision", "recall")
TOP = 5
SHAPES = ("circle", "square", "triangle", "diamond", "down", "hexagon", "cross", "star")
CHAR = 6.2  # a generous width of one letter of a mark's name, in the drawing's own units
LANE = 15


class Article(NamedTuple):
    """An article as the figures need it: its address, the day it came out, its title and link in the page's language."""

    slug: str
    day: str
    title: str
    href: str


class Seat(NamedTuple):
    """A model that holds or held a judge's seat, and the first article it judged on its day while it sat there."""

    model: str
    model_id: str
    start: int | None


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def num(value: float, lang: str) -> str:
    """One decimal, with a comma in German and French."""
    text = f"{value:.1f}"
    return text.replace(".", ",") if lang in {"de", "fr"} else text


def day(iso: str, lang: str) -> str:
    return axis.short_day(date.fromisoformat(iso), lang, year=True)


def mean(js: Iterable[Judging]) -> float:
    values = [j.mean for j in js]
    return sum(values) / len(values)


# --- what each judging was ---------------------------------------------------------------------------------------------


def in_order(judgings: Iterable[Judging], role: str) -> dict[str, list[Judging]]:
    """Every article's judgings by one judge, oldest first."""
    out: dict[str, list[Judging]] = {}
    for j in sorted((j for j in judgings if j.role == role), key=lambda j: (j.date, j.seq, j.at)):
        out.setdefault(j.post, []).append(j)
    return out


def on_day(js: list[Judging]) -> Judging:
    """The round an article came out with: its first model's last one of that first day, never an earlier round of the same evening."""
    return [j for j in js if (j.model_id, j.date) == (js[0].model_id, js[0].date)][-1]


def by_model(js: list[Judging]) -> dict[str, Judging]:
    """Each model's latest score of an article."""
    return {j.model_id: j for j in js}


def lookbacks(js: list[Judging]) -> list[Judging]:
    """The judgings by another model than the one of the day."""
    return [j for j in js if j.model_id != on_day(js).model_id]


def problems(records: list[dict]) -> list[str]:
    """Why the scorecard may not be shown: a score nobody can trace to a model and a day, or one that says it is what it is not."""
    out, names, first = [], {}, {}
    for n, r in enumerate(records, 1):
        where = f"record {n} ({r.get('post')}, {r.get('role')})"
        missing = [k for k in ("post", "role", "model", "model_id", "date") if not str(r.get(k) or "").strip()]
        if missing:
            out.append(f"{where}: no {', '.join(missing)}")
            continue
        try:
            date.fromisoformat(str(r["date"]))
        except ValueError:
            out.append(f"{where}: {r['date']!r} is no date")
        if r["role"] not in ROLES:
            out.append(f"{where}: no such judge")
        if names.setdefault(r["model_id"], r["model"]) != r["model"]:
            out.append(f"{where}: {r['model_id']} is called {r['model']!r} here and {names[r['model_id']]!r} elsewhere")
        model, rubric = first.setdefault((r["post"], r["role"]), (r["model_id"], r.get("rubric")))
        back = r.get("kind") == "backscore"
        if model != r["model_id"] and not back:
            out.append(f"{where}: another model's judging that does not say it looked back (kind {r.get('kind')!r})")
        elif back and (model, rubric) == (r["model_id"], r.get("rubric")):  # the same model again only under a new rubric
            out.append(f"{where}: a look back by the model of its day")
    return out


def shapes(judgings: Iterable[Judging]) -> dict[str, tuple[str, bool]]:
    """One shape a model, by the order in which the models first judged anything: it never changes."""
    ids = list(dict.fromkeys(j.model_id for j in sorted(judgings, key=lambda j: j.at)))
    return {m: (SHAPES[i % len(SHAPES)], i >= len(SHAPES)) for i, m in enumerate(ids)}


class Judge:
    """One judge over the articles that are out, in the order they came out."""

    def __init__(self, judgings: list[Judging], role: str, articles: list[Article]) -> None:
        self.role = role
        every = in_order(judgings, role)
        known = [a for a in articles if a.slug in every]
        self.articles = sorted(known, key=lambda a: (a.day, on_day(every[a.slug]).at))
        self.scores = [by_model(every[a.slug]) for a in self.articles]
        self.first = [on_day(every[a.slug]) for a in self.articles]
        self.seats = self._seats(every)
        self.newest = self.seats[-1] if self.seats else None
        self.shape = shapes(judgings)
        self.name = {j.model_id: j.model for j in judgings}

    def _seats(self, every: dict[str, list[Judging]]) -> list[Seat]:
        if not every:
            return []
        rounds = [j for js in every.values() for j in js]
        base = min(rounds, key=lambda j: (j.date, j.at))
        seats = [Seat(base.model, base.model_id, 0 if self.first else None)]
        for j in sorted((j for js in every.values() for j in lookbacks(js)), key=lambda j: (j.date, j.at)):
            if j.model_id != seats[-1].model_id:  # who sits there already may look back at a stand-in's article
                seats.append(Seat(j.model, j.model_id, self._start(j.model_id, j.date)))
        return seats

    def _start(self, model: str, looked: str) -> int | None:
        """Where a model's stay begins: the unbroken run of its own articles around its first look back."""
        mine = [i for i, j in enumerate(self.first) if j.model_id == model]
        at = next((i for i in mine if self.first[i].date >= looked), None)
        if at is None:
            at = mine[-1] if mine and mine[-1] == len(self.first) - 1 else None
        while at and self.first[at - 1].model_id == model:
            at -= 1
        return at

    @property
    def now(self) -> list[Judging | None]:
        """The newest model's score of each article, None where it has not looked back yet."""
        return [s.get(self.newest.model_id) for s in self.scores] if self.newest else []

    @property
    def standins(self) -> dict[str, int]:
        """The models that only stood in, and for how many articles."""
        seated = {s.model_id for s in self.seats}
        out: dict[str, int] = {}
        for j in self.first:
            if j.model_id not in seated:
                out[j.model_id] = out.get(j.model_id, 0) + 1
        return out

    def same(self) -> tuple[list[int], list[tuple[Seat, float]]]:
        """The articles of the first generation, and each generation's mean over exactly these: on their day, then every
        model that has looked back at all of them."""
        later = self.seats[1:]
        ids = {s.model_id for s in later}
        end = min((s.start for s in later if s.start is not None), default=len(self.first))
        shared = [i for i in range(end) if self.first[i].model_id not in ids]
        if not shared:
            return [], []
        out = [(self.seats[0], mean(self.first[i] for i in shared))]
        out += [
            (s, mean(self.scores[i][s.model_id] for i in shared))
            for s in later
            if all(s.model_id in self.scores[i] for i in shared)
        ]
        return shared, out


# --- the drawing -------------------------------------------------------------------------------------------------------


def shape(kind: tuple[str, bool], x: float, y: float, r: float, css: str) -> str:
    """A model's mark. The second time round the shapes, a mark carries a dot in its middle."""
    name, dotted = kind
    if name == "circle":
        body = f'<circle class="{css}" cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"/>'
    else:
        points = {
            "square": [(-0.88, -0.88), (0.88, -0.88), (0.88, 0.88), (-0.88, 0.88)],
            "triangle": [(0, -1.2), (1.12, 0.8), (-1.12, 0.8)],
            "diamond": [(0, -1.3), (1.3, 0), (0, 1.3), (-1.3, 0)],
            "down": [(0, 1.2), (1.12, -0.8), (-1.12, -0.8)],
            "hexagon": [(math.sin(a * math.pi / 3) * 1.12, -math.cos(a * math.pi / 3) * 1.12) for a in range(6)],
            "cross": [(-.4, -1.2), (.4, -1.2), (.4, -.4), (1.2, -.4), (1.2, .4), (.4, .4), (.4, 1.2), (-.4, 1.2), (-.4, .4), (-1.2, .4), (-1.2, -.4), (-.4, -.4)],
            "star": [(math.sin(a * math.pi / 5) * (0.55 if a % 2 else 1.35), -math.cos(a * math.pi / 5) * (0.55 if a % 2 else 1.35)) for a in range(10)],
        }[name]
        body = f'<polygon class="{css}" points="{" ".join(f"{x + a * r:.1f},{y + b * r:.1f}" for a, b in points)}"/>'
    return body + (f'<circle class="jd-dot" cx="{x:.1f}" cy="{y:.1f}" r="{r * 0.35:.1f}"/>' if dotted else "")


def key(kind: tuple[str, bool], css: str = "jd-now-m") -> str:
    """A model's shape for a legend, a table or a line of text."""
    return f'<svg class="key" viewBox="0 0 14 14" aria-hidden="true">{shape(kind, 7, 7, 4.6, css)}</svg>'


def css_of(j: Judging, newest: Seat | None) -> str:
    """Filled for the newest model, open for every earlier one, in every figure and table."""
    return "jd-now-m" if newest and j.model_id == newest.model_id else "jd-day-m"


def _segments(points: list[tuple[float, float] | None]) -> list[list[tuple[float, float]]]:
    """A line drawn only where two neighbours both have a score."""
    out: list[list[tuple[float, float]]] = [[]]
    for p in points:
        if p is None:
            out.append([])
        else:
            out[-1].append(p)
    return [s for s in out if len(s) > 1]


def _line(points: list[tuple[float, float] | None], css: str) -> str:
    return "".join(f'<polyline class="{css}" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in s)}"/>' for s in _segments(points))


def _names(marks: list[tuple[float, str]], left: float, right: float) -> list[tuple[int, float, str, str]]:
    """Each take-over's name beside its mark, in the first lane where it touches no other: (lane, x, anchor, name)."""
    out, lanes = [], []
    for x, name in marks:
        wide = CHAR * len(name)
        start, anchor = (x + 4, "start") if x + 4 + wide <= right + 8 else (x - 4, "end")
        span = (start, start + wide) if anchor == "start" else (max(left - 30, start - wide), start)
        lane = next((i for i, taken in enumerate(lanes) if all(span[1] + 6 < a or span[0] - 6 > b for a, b in taken)), len(lanes))
        if lane == len(lanes):
            lanes.append([])
        lanes[lane].append(span)
        out.append((lane, start, anchor, name))
    return out


def said(judge: Judge, i: int, labels: dict[str, str]) -> list[str]:
    """What an article's place in the figure says: its title, the score of its day, the newest model's, with models and dates."""
    lang, first, now = labels["lang"], judge.first[i], judge.now[i]
    lines = [judge.articles[i].title, labels["jd_on_day"].format(date=day(first.date, lang), score=num(first.mean, lang), model=first.model)]
    if now is None:
        lines.append(labels["jd_not_yet"].format(model=judge.newest.model))
    elif now is not first:
        lines.append(labels["jd_looked"].format(date=day(now.date, lang), score=num(now.mean, lang), model=now.model))
    return lines


def over_time(judge: Judge, labels: dict[str, str], threshold: float, *, narrow: bool) -> str:
    """Every article in the order it came out: the scores of the day, and the newest model on every article."""
    width, left, right, pad = (340, 22, 334, 9) if narrow else (640, 26, 630, 14)
    n = len(judge.articles)
    step = (right - left - 2 * pad) / max(n - 1, 1)
    xs = [(left + right) / 2 if n == 1 else left + pad + i * step for i in range(n)]
    marks = [(left if s.start == 0 else (xs[s.start - 1] + xs[s.start]) / 2, s.model) for s in judge.seats if s.start is not None]
    marks = marks if len(judge.seats) > 1 else []  # a judge who never changed needs no mark
    names = _names(marks, left, right)
    top = 10 + LANE * (max((lane for lane, *_ in names), default=-1) + 1)
    bottom = top + 150
    every = [j.mean for s in judge.scores for j in s.values()]
    low = min(3, math.floor(min(every)))

    def y(score: float) -> float:
        return bottom - (score - low) * (bottom - top) / (TOP - low)

    css = "fig jd-fig " + ("jd-narrow" if narrow else "jd-wide")
    alt = esc(labels["jd_alt"].format(judge=labels["role_" + judge.role], n=n))
    out = [f'<svg class="{css}" viewBox="0 0 {width} {bottom + 24}" role="img" aria-label="{alt}">']
    for v in range(low, TOP + 1):
        line = "axis" if v == low else "grid"
        out.append(f'<line class="{line}" x1="{left}" y1="{y(v):.1f}" x2="{right}" y2="{y(v):.1f}"/>')
        out.append(f'<text class="tick tick-y" x="{left - 7}" y="{y(v) + 4:.1f}">{v}</text>')
    out.append(f'<line class="threshold" x1="{left}" y1="{y(threshold):.1f}" x2="{right}" y2="{y(threshold):.1f}"/>')
    days = [a.day for a in judge.articles]
    last = {d: i for i, d in enumerate(days)}
    middle = [(days.index(d) + i) / 2 for d, i in last.items()]
    ticks = [left + pad + m * step if n > 1 else xs[0] for m in middle]
    for i in sorted(axis.shown(ticks, list(last), end=right)):
        text = axis.short_day(date.fromisoformat(list(last)[i]), labels["lang"])
        edge = i == len(last) - 1 and i
        out.append(f'<text class="tick{" tick-end" if edge else ""}" x="{right if edge else ticks[i]:.1f}" y="{bottom + 17}">{esc(text)}</text>')
    for (lane, *_), (at, _) in zip(names, marks, strict=True):
        out.append(f'<line class="jd-seat" x1="{at:.1f}" y1="{2 + LANE * lane}" x2="{at:.1f}" y2="{bottom}"/>')
    for lane, x, anchor, name in names:
        foot = 11 + LANE * lane
        out.append(f'<text class="jd-name{" jd-name-end" if anchor == "end" else ""}" x="{x:.1f}" y="{foot}">{esc(name)}</text>')
    r = max(1.7, min(3.9 if narrow else 4.6, step * 0.44))
    first = [(x, y(j.mean)) for x, j in zip(xs, judge.first, strict=True)]
    now = [None if j is None else (x, y(j.mean)) for x, j in zip(xs, judge.now, strict=True)]
    for seat in judge.seats[1:-1]:
        old = [None if seat.model_id not in s else (x, y(s[seat.model_id].mean)) for x, s in zip(xs, judge.scores, strict=True)]
        dots = "".join(shape(judge.shape[seat.model_id], *p, r * 0.8, "jd-old-m") for p in old if p)
        out.append(f'<g class="jd-old">{_line(old, "jd-old-l")}{dots}</g>')
    # the line of the day, up to where both are one: from there on the newest model's own line carries both
    apart = max((i for i, j in enumerate(judge.first) if j is not judge.now[i]), default=-1)
    if apart >= 0:
        out.append(_line(first[: apart + 2], "jd-day-l"))
    out.append(_line(now, "jd-now-l"))
    for i, j in enumerate(judge.first):
        if j is not judge.now[i]:
            under = now[i] is not None and abs(now[i][1] - first[i][1]) < 1
            out.append(shape(judge.shape[j.model_id], *first[i], r * (1.7 if under else 1), "jd-day-m"))
    out += [shape(judge.shape[judge.newest.model_id], *p, r, "jd-now-m") for p in now if p]
    for i, x in enumerate(xs):
        tip = "" if narrow else f"<title>{esc(chr(10).join(said(judge, i, labels)))}</title>"
        out.append(f'<rect class="jd-hit" x="{x - step / 2 if n > 1 else left:.1f}" y="{top - 6}" width="{step if n > 1 else right - left:.1f}" height="{bottom - top + 6}">{tip}</rect>')
    out.append("</svg>")
    return "".join(out)


def _sample(css: str, kind: tuple[str, bool] | None = None, mark: str = "") -> str:
    """A legend's piece of line, with the mark it carries."""
    body = f'<line class="{css}" x1="1" y1="7" x2="29" y2="7"/>' + (shape(kind, 15, 7, 4.2, mark) if kind else "")
    return f'<svg class="jd-sample" viewBox="0 0 30 14" aria-hidden="true">{body}</svg>'


def legend(judge: Judge, labels: dict[str, str], threshold: float) -> str:
    """What the lines and the shapes are; a model is told by its shape and its name, never by a colour."""
    lang = labels["lang"]
    limit = f'<li>{_sample("threshold")}{esc(labels["q_threshold"].format(threshold=num(threshold, lang)))}</li>'
    if len(judge.seats) == 1 and not judge.standins:
        only = labels["jd_only"].format(model=judge.newest.model)
        return f'<ul class="jd-legend"><li>{_sample("jd-now-l", judge.shape[judge.newest.model_id], "jd-now-m")}{esc(only)}</li>{limit}</ul>'
    seats = {s.model_id: esc(s.model) for s in judge.seats}
    stood = {m: esc(labels["jd_stood"].format(model=judge.name[m], n=n)) for m, n in judge.standins.items()}
    order = dict.fromkeys(j.model_id for j in judge.first)
    who = "".join(f'<li>{key(judge.shape[m], "jd-day-m" if m != judge.newest.model_id else "jd-now-m")}{(seats | stood)[m]}</li>' for m in order)
    now = progress(judge, labels) or labels["jd_newest"].format(model=judge.newest.model)
    lines = f'<li>{_sample("jd-day-l")}{esc(labels["jd_day"])}</li>'
    if len(judge.seats) > 1:
        lines += f'<li>{_sample("jd-now-l", judge.shape[judge.newest.model_id], "jd-now-m")}{esc(now)}</li>'
    return f'<ul class="jd-legend">{lines}{limit}</ul><ul class="jd-legend jd-who">{who}</ul>'


def progress(judge: Judge, labels: dict[str, str]) -> str:
    """'7 of 36 looked back so far', while the newest model has not scored every article."""
    old = [i for i, j in enumerate(judge.first) if j.model_id != judge.newest.model_id]
    done = sum(judge.now[i] is not None for i in old)
    return "" if done == len(old) else labels["jd_so_far"].format(done=done, n=len(old), model=judge.newest.model)


def compared(judge: Judge, labels: dict[str, str]) -> str:
    """The plain sentence under the generations: the same articles, on their day and now, and which way the judge moved."""
    lang = labels["lang"]
    shared, gens = judge.same()
    if len(gens) < 2:  # noqa: PLR2004
        return ""
    (_, was), (seat, now) = gens[0], gens[-1]
    by = round(abs(round(now, 1) - round(was, 1)), 1)
    way = "jd_equal" if not by else "jd_stricter" if now < was else "jd_milder"
    return labels["jd_same"].format(n=len(shared), was=num(was, lang), now=num(now, lang), model=seat.model) + ("" if lang == "zh" else " ") + labels[way].format(by=num(by, lang))


def generations(judge: Judge, labels: dict[str, str], threshold: float) -> str:
    """The same articles, judged by each generation: one row and one mark a model, its mean over exactly these articles."""
    lang = labels["lang"]
    shared, gens = judge.same()
    if len(gens) < 2:  # noqa: PLR2004
        return ""
    counts: dict[str, int] = {}
    for i in shared:
        counts[judge.first[i].model] = counts.get(judge.first[i].model, 0) + 1
    names = labels["jd_join"].join(f"{m} ({c})" if len(counts) > 1 else m for m, c in counts.items())
    low = min(3, math.floor(min(v for _, v in gens)))

    def x(score: float) -> float:
        return 12 + (score - low) * 336 / (TOP - low)

    ticks = "".join(f'<line class="grid" x1="{x(v):.1f}" y1="0" x2="{x(v):.1f}" y2="26"/>' for v in range(low, TOP + 1))
    limit = f'<line class="threshold" x1="{x(threshold):.1f}" y1="0" x2="{x(threshold):.1f}" y2="26"/>'
    rows = []
    for k, (seat, value) in enumerate(gens):
        who = labels["jd_row_day"].format(models=names) if k == 0 else labels["jd_row_back"].format(model=seat.model)
        css = "jd-now-m" if seat is judge.newest else "jd-day-m"
        rows.append(
            f'<li><span class="jd-row-name">{esc(who)}</span><svg class="jd-track" viewBox="0 0 360 26" aria-hidden="true">{ticks}{limit}'
            f'{shape(judge.shape[seat.model_id], x(value), 13, 5.6, css)}</svg><b class="num">{num(value, lang)}</b></li>'
        )
    scale = "".join(f'<text class="tick" x="{x(v):.1f}" y="12">{v}</text>' for v in range(low, TOP + 1))
    foot = f'<li class="jd-scale" aria-hidden="true"><span></span><svg class="jd-track fig" viewBox="0 0 360 16">{scale}</svg><span></span></li>'
    return f"""<figure class="figure jd-gens">
<p class="jd-head">{esc(labels["jd_gens"].format(n=len(shared)))}</p>
<ol class="jd-rows">{"".join(rows)}{foot}</ol>
<figcaption>{esc(compared(judge, labels))}</figcaption></figure>"""


def figures(judge: Judge, labels: dict[str, str], threshold: float) -> str:
    """One judge's figures: every article, and the generations side by side; for a judge who never changed, one sentence instead."""
    if not judge.articles:
        return ""
    plots = over_time(judge, labels, threshold, narrow=False) + over_time(judge, labels, threshold, narrow=True)
    switch = ""
    if len(judge.seats) > 2:  # noqa: PLR2004 - before that there is no older look back to show
        ident = f"jd-all-{judge.role}"
        switch = f'<input type="checkbox" class="jd-all" id="{ident}"><label class="jd-switch" for="{ident}">{esc(labels["jd_switch"])}</label>'
    first = judge.first[0]
    note = ""
    if len(judge.seats) == 1 and not judge.standins:
        note = labels["jd_never"].format(judge=labels["role_" + judge.role], model=first.model, date=day(first.date, labels["lang"]))
    note = f"<figcaption>{esc(note)}</figcaption>" if note else ""
    return f"""<figure class="figure jd-time" data-jd>
<p class="jd-head">{esc(labels["jd_time"])}</p>
{legend(judge, labels, threshold)}
{switch}<div class="jd-plot">{plots}</div>
<p class="jd-read" aria-live="polite" hidden>{esc(labels["jd_hint"])}</p>
{note}</figure>
{generations(judge, labels, threshold)}"""


def headline(judge: Judge, labels: dict[str, str], face: str) -> str:
    """A judge's big number: the newest model's mean over the articles, under it the one of their days."""
    lang = labels["lang"]
    now = [j for j in judge.now if j]
    if not now:
        return ""
    day_mean = "" if len(judge.seats) == 1 and not judge.standins else f'<span class="jd-was">{esc(labels["jd_was"].format(score=num(mean(judge.first), lang)))}</span>'
    left = progress(judge, labels)
    so_far = f'<span class="jd-was">{esc(left)}</span>' if left else ""
    return (
        f'<div class="headline">{face}<span class="who">{esc(labels["role_" + judge.role])}</span>'
        f'<span class="big">{num(mean(now), lang)}</span><span class="of">/ 5</span>'
        f'<span class="model">{esc(judge.newest.model)}</span>{day_mean}{so_far}</div>'
    )


def rounds_table(judgings: list[Judging], post: str, labels: dict[str, str]) -> str:
    """An article's own record: every judging it has had, by whom, when, and what it was."""
    lang, kinds = labels["lang"], shapes(judgings)
    rows = []
    for role in ROLES:
        js = in_order(judgings, role).get(post, [])
        newest = Judge(judgings, role, []).newest
        for k, j in enumerate(js):
            first = on_day(js)
            what = "jd_t_day" if j is first else "jd_t_round" if js.index(first) > k else "jd_t_back"
            who = f'<th scope="rowgroup" rowspan="{len(js)}">{esc(labels["role_" + role])}</th>' if k == 0 else ""
            rows.append(
                f'<tr>{who}<td>{esc(labels[what])}<br><time datetime="{j.date}">{esc(day(j.date, lang))}</time></td>'
                f'<td>{key(kinds[j.model_id], css_of(j, newest))} {esc(j.model)}</td><td class="num">{num(j.mean, lang)}</td></tr>'
            )
    return f'<table class="jd-rounds"><caption>{esc(labels["jd_rounds"])}</caption><tbody>{"".join(rows)}</tbody></table>'


def small(js: dict[str, Judging], role: str, mark: str, labels: dict[str, str], *, named: bool) -> str:
    """The small mark on a card or under a title: the newest score, and whose it is (in words where there is room)."""
    lang, j = labels["lang"], js[role]
    who = labels["jd_mark"].format(judge=labels["role_" + role], score=num(j.mean, lang), model=j.model)
    model = f' <span class="jm-model" aria-hidden="true">{esc(j.model.removeprefix("Claude "))}</span>' if named else ""
    return (
        f'<span class="jm" role="img" aria-label="{esc(who)}" title="{esc(who)}"><svg class="key" viewBox="0 0 14 14" aria-hidden="true">'
        f"{mark}</svg>{num(j.mean, lang)}{model}</span>"
    )
