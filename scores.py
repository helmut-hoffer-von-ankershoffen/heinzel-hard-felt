"""The judges' scores as figures: inline SVG in ink, drawn at build time from scorecard.yaml.

scorecard.yaml is JSON (JSON is valid YAML), so it reads without a YAML library. Every judging is its own record
(post, role, model, model id, rubric version, date) and is never overwritten; a post's figure shows the latest
judging per role, and the figure over time shows them all.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

CRITERIA = ("grounded", "one_idea", "structure", "voice", "wit", "fairness", "usefulness")
ROLES = ("precision", "recall", "owner")
SCALE = (1, 5)


@dataclass
class Judging:
    """One judge's scores for one post on one day."""

    post: str
    role: str
    model: str
    model_id: str
    rubric: int
    date: str
    scores: dict[str, int]
    reasons: dict[str, str]
    total: int
    one_change: str

    @property
    def mean(self) -> float:
        """The mean of the seven criteria."""
        return sum(self.scores.values()) / len(self.scores)


@dataclass
class Card:
    """Everything on the scorecard."""

    rubric: int
    judgings: list[Judging]
    box: dict[str, dict[str, list[list[str]]]]

    def latest(self, post: str) -> dict[str, Judging]:
        """The latest judging per role for one post."""
        out: dict[str, Judging] = {}
        for j in sorted((j for j in self.judgings if j.post == post), key=lambda j: j.date):
            out[j.role] = j
        return out

    def history(self, post: str) -> list[Judging]:
        """Every judging of one post, oldest first."""
        return sorted((j for j in self.judgings if j.post == post), key=lambda j: (j.date, j.role))


def load(path: Path) -> Card:
    """Read scorecard.yaml."""
    data = json.loads(path.read_text(encoding="utf-8"))
    judgings = [
        Judging(
            post=r["post"],
            role=r["role"],
            model=r["model"],
            model_id=r["model_id"],
            rubric=r["rubric"],
            date=r["date"],
            scores={c: r["scores"][c]["score"] for c in CRITERIA},
            reasons={c: r["scores"][c]["reason"] for c in CRITERIA},
            total=r["total"],
            one_change=r["one_change"],
        )
        for r in data["records"]
    ]
    return Card(rubric=data["rubric"], judgings=judgings, box=data.get("box", {}))


def esc(value: str) -> str:
    """Escape text for SVG and HTML."""
    return html.escape(value, quote=True)


def x_of(score: float, left: float, right: float) -> float:
    """Where a score sits on the 1 to 5 axis."""
    lo, hi = SCALE
    return left + (score - lo) * (right - left) / (hi - lo)


def mark(role: str, x: float, y: float, r: float = 5.0) -> str:
    """A judge's mark: a filled dot for Precision, an open dot for Recall, a square for the owner."""
    if role == "precision":
        return f'<circle class="m-precision" cx="{x:.1f}" cy="{y:.1f}" r="{r}"/>'
    if role == "recall":
        return f'<circle class="m-recall" cx="{x:.1f}" cy="{y:.1f}" r="{r - 0.6}"/>'
    return f'<rect class="m-owner" x="{x - r:.1f}" y="{y - r:.1f}" width="{2 * r}" height="{2 * r}"/>'


def criteria_figure(latest: dict[str, Judging], labels: dict[str, str]) -> str:
    """Fig. 1: one row per criterion on a fine 1 to 5 axis, one mark per judge, the two AI marks joined."""
    width, left, right, top, row = 440, 120, 420, 14, 30
    height = top + row * len(CRITERIA) + 34
    alt = esc(labels["fig1_alt"])
    out = [f'<svg class="fig fig-criteria" viewBox="0 0 {width} {height}" role="img" aria-label="{alt}">']
    for tick in range(SCALE[0], SCALE[1] + 1):
        x = x_of(tick, left, right)
        out.append(f'<line class="grid" x1="{x:.1f}" y1="{top - 6}" x2="{x:.1f}" y2="{height - 26}"/>')
        out.append(f'<text class="tick" x="{x:.1f}" y="{height - 10}">{tick}</text>')
    out.append(f'<line class="axis" x1="{left}" y1="{height - 26}" x2="{right}" y2="{height - 26}"/>')
    for i, c in enumerate(CRITERIA):
        y = top + i * row + row / 2
        out.append(f'<text class="label" x="0" y="{y + 4:.1f}">{esc(labels["c_" + c])}</text>')
        out.append(f'<line class="row" x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}"/>')
        p, r = latest.get("precision"), latest.get("recall")
        if p and r:
            xs = sorted((x_of(p.scores[c], left, right), x_of(r.scores[c], left, right)))
            out.append(f'<line class="span" x1="{xs[0]:.1f}" y1="{y:.1f}" x2="{xs[1]:.1f}" y2="{y:.1f}"/>')
        same = p and r and p.scores[c] == r.scores[c]
        for role, dy in (("recall", 3.5 if same else 0), ("precision", -3.5 if same else 0)):
            j = latest.get(role)
            if j:
                out.append(mark(role, x_of(j.scores[c], left, right), y + dy))
        if "owner" in latest:
            out.append(mark("owner", x_of(latest["owner"].scores[c], left, right), y, 4))
    out.append("</svg>")
    return "".join(out)


def time_figure(history: list[Judging], labels: dict[str, str]) -> str:
    """Fig. 2: the mean score of each judging against its date, one line per role, each point named by its model."""
    width, left, right, top, bottom = 440, 40, 400, 14, 120
    dates = sorted({j.date for j in history})
    span = max(len(dates) - 1, 1)

    def xd(d: str) -> float:
        return (left + right) / 2 if len(dates) == 1 else left + dates.index(d) * (right - left) / span

    def ym(m: float) -> float:
        return bottom - (m - SCALE[0]) * (bottom - top) / (SCALE[1] - SCALE[0])

    alt = esc(labels["fig2_alt"])
    out = [f'<svg class="fig fig-time" viewBox="0 0 {width} {bottom + 34}" role="img" aria-label="{alt}">']
    for v in range(SCALE[0], SCALE[1] + 1):
        out.append(f'<line class="grid" x1="{left}" y1="{ym(v):.1f}" x2="{right}" y2="{ym(v):.1f}"/>')
        out.append(f'<text class="tick tick-y" x="{left - 8}" y="{ym(v) + 4:.1f}">{v}</text>')
    out.append(f'<line class="axis" x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}"/>')
    out.extend(f'<text class="tick" x="{xd(d):.1f}" y="{bottom + 16}">{esc(d)}</text>' for d in dates)
    for role in ROLES:
        points = [j for j in history if j.role == role]
        if len(points) > 1:
            path = " ".join(f"{xd(j.date):.1f},{ym(j.mean):.1f}" for j in points)
            out.append(f'<polyline class="line line-{role}" points="{path}"/>')
        for j in points:
            x, y = xd(j.date), ym(j.mean)
            out.append(mark(role, x, y))
            dy = -8 if role == "precision" else 16
            out.append(f'<text class="point" x="{x + 10:.1f}" y="{y + dy:.1f}">{j.mean:.1f} {esc(j.model)}</text>')
    out.append("</svg>")
    return "".join(out)


BALCONY = """<svg class="balcony" viewBox="0 0 200 74" role="img" aria-label="{label}">
<g filter="url(#felt-small)">
<path class="hat" d="M48 30 L62 2 Q66 -2 70 3 Q72 8 66 8 L76 30 Z"/>
<circle class="head" cx="62" cy="40" r="14"/>
<path class="hat" d="M126 30 L138 4 L150 30 Z"/><circle class="knot" cx="138" cy="5" r="4"/>
<circle class="head" cx="138" cy="40" r="14"/>
<rect class="rail" x="6" y="50" width="188" height="7" rx="2"/>
<path class="rail" d="M14 57h6v15h-6zM40 57h6v15h-6zM66 57h6v15h-6zM92 57h6v15h-6z"/>
<path class="rail" d="M118 57h6v15h-6zM144 57h6v15h-6zM170 57h6v15h-6z"/>
<rect class="rail" x="6" y="70" width="188" height="4" rx="1"/>
</g></svg>"""


def box(card: Card, post: str, labels: dict[str, str], lang: str) -> str:
    """The box above the stage: Precision and Recall, their figures, and their exchange about the post."""
    latest = card.latest(post)
    if not latest:
        return ""
    p, r = latest.get("precision"), latest.get("recall")
    means = []
    for role, j in (("precision", p), ("recall", r), ("owner", latest.get("owner"))):
        value = f"{j.mean:.1f}" if j else labels["not_yet"]
        means.append(
            f'<li><svg class="key" viewBox="0 0 14 14" aria-hidden="true">{mark(role, 7, 7, 5)}</svg>'
            f'<span class="who">{esc(labels["role_" + role])}</span><span class="num">{value}</span></li>'
        )
    first = "" if len(card.history(post)) > len(latest) else f" {labels['first_judging']}"
    date = max(j.date for j in latest.values())
    cap1 = labels["fig1_caption"].format(
        rubric=card.rubric, date=date, precision=p.model if p else "", recall=r.model if r else ""
    )
    cap2 = esc(labels["fig2_caption"]) + esc(first)
    small = esc(labels["box_smallprint"].format(precision=p.model if p else "", recall=r.model if r else ""))
    exchange = card.box.get(post, {}).get(lang) or card.box.get(post, {}).get("en", [])
    lines = "".join(
        f'<p class="line"><span class="speaker">{esc(labels["role_" + who.lower()])}</span> {esc(text)}</p>'
        for who, text in exchange
    )
    return f"""<section class="box" aria-label="{esc(labels["box"])}">
  {BALCONY.format(label=esc(labels["balcony_alt"]))}
  <h2 class="box-head">{esc(labels["box"])}</h2>
  <figure class="figure">
    {criteria_figure(latest, labels)}
    <ul class="means">{"".join(means)}</ul>
    <figcaption><span class="fig-no">{esc(labels["fig"])} 1.</span> {esc(cap1)}</figcaption>
  </figure>
  <figure class="figure figure-small">
    {time_figure(card.history(post), labels)}
    <figcaption><span class="fig-no">{esc(labels["fig"])} 2.</span> {cap2}</figcaption>
  </figure>
  <div class="exchange">{lines}</div>
  <p class="smallprint">{small}
  <a href="{labels["scorecard_href"]}">{esc(labels["scorecard"])}</a></p>
</section>"""


THRESHOLD = 4.0


def quality_figure(card: Card, posts: list[tuple[str, str]], labels: dict[str, str]) -> str:
    """Editorial quality over time: each post's mean per judge at its publication date, the threshold dashed.

    The latest model per role draws the line; earlier models' judgings of the same posts stay as faint points, and a
    rule marks each date from which a role's model changed.
    """
    width, left, right, top, bottom = 560, 44, 520, 16, 170
    dates = sorted({d for _, d in posts})
    span = max(len(dates) - 1, 1)

    def xd(d: str) -> float:
        if len(dates) == 1:
            return (left + right) / 2
        pad = 40
        return left + pad + dates.index(d) * (right - left - 2 * pad) / span

    def ym(m: float) -> float:
        return bottom - (m - SCALE[0]) * (bottom - top) / (SCALE[1] - SCALE[0])

    alt = esc(labels["q_fig_alt"])
    out = [f'<svg class="fig fig-quality" viewBox="0 0 {width} {bottom + 40}" role="img" aria-label="{alt}">']
    for v in range(SCALE[0], SCALE[1] + 1):
        out.append(f'<line class="grid" x1="{left}" y1="{ym(v):.1f}" x2="{right}" y2="{ym(v):.1f}"/>')
        out.append(f'<text class="tick tick-y" x="{left - 8}" y="{ym(v) + 4:.1f}">{v}</text>')
    out.append(f'<line class="threshold" x1="{left}" y1="{ym(THRESHOLD):.1f}" x2="{right}" y2="{ym(THRESHOLD):.1f}"/>')
    out.append(f'<text class="note" x="{right}" y="{ym(THRESHOLD) - 6:.1f}">{esc(labels["q_threshold"])}</text>')
    out.append(f'<line class="axis" x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}"/>')
    out.extend(f'<text class="tick" x="{xd(d):.1f}" y="{bottom + 18}">{esc(d)}</text>' for d in dates)
    for role in ROLES:
        out.extend(series(card, posts, role, xd, ym))
    out.append("</svg>")
    return "".join(out)


def series(
    card: Card, posts: list[tuple[str, str]], role: str, xd: Callable[[str], float], ym: Callable[[float], float]
) -> list[str]:
    """One judge's line over the posts; earlier models' judgings of the same posts as faint points."""
    out: list[str] = []
    main: list[tuple[float, float]] = []
    for slug, d in sorted(posts, key=lambda item: item[1]):
        judged = [j for j in card.history(slug) if j.role == role]
        if not judged:
            continue
        last = judged[-1]
        main.append((xd(d), ym(last.mean)))
        out.extend(
            mark(role, xd(d), ym(old.mean), 3.2).replace('class="m-', 'class="faint m-')
            for old in judged[:-1]
            if old.model != last.model
        )
    if len(main) > 1:
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in main)
        out.append(f'<polyline class="line line-{role}" points="{pts}"/>')
    out.extend(mark(role, x, y) for x, y in main)
    return out


def sparkline(card: Card, posts: list[tuple[str, str]], criterion: str, label: str) -> str:
    """One criterion across the posts, one tiny line per judge, on the same 1 to 5 scale."""
    width, height, pad = 96, 40, 6
    ordered = [slug for slug, _ in sorted(posts, key=lambda item: item[1])]
    n = max(len(ordered) - 1, 1)
    out = [f'<svg class="spark" viewBox="0 0 {width} {height + 14}" role="img" aria-label="{esc(label)}">']
    out.append(f'<line class="grid" x1="{pad}" y1="{height - pad}" x2="{width - pad}" y2="{height - pad}"/>')
    out.append(f'<line class="grid" x1="{pad}" y1="{pad}" x2="{width - pad}" y2="{pad}"/>')
    for role in ("precision", "recall"):
        pts = []
        for i, slug in enumerate(ordered):
            j = card.latest(slug).get(role)
            if j:
                x = (width / 2) if len(ordered) == 1 else pad + i * (width - 2 * pad) / n
                y = height - pad - (j.scores[criterion] - 1) * (height - 2 * pad) / 4
                pts.append((x, y))
        if len(pts) > 1:
            out.append(f'<polyline class="line line-{role}" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}"/>')
        out.extend(mark(role, x, y, 2.6) for x, y in pts)
    out.append(f'<text class="spark-label" x="{width / 2}" y="{height + 11}">{esc(label)}</text></svg>')
    return "".join(out)


def quality_panel(card: Card, posts: list[tuple[str, str]], labels: dict[str, str], counts: dict[str, str]) -> str:
    """The home page's panel: a headline mean per judge, the figure over time, one strip per criterion, counts."""
    heads = []
    for role in ROLES:
        latest = [card.latest(slug).get(role) for slug, _ in posts]
        latest = [j for j in latest if j]
        value = f"{sum(j.mean for j in latest) / len(latest):.1f}" if latest else labels["not_yet"]
        model = latest[-1].model if latest else ""
        heads.append(
            f'<div class="headline"><svg class="key" viewBox="0 0 14 14" aria-hidden="true">{mark(role, 7, 7, 5)}</svg>'
            f'<span class="who">{esc(labels["role_" + role])}</span><span class="big">{value}</span>'
            f'<span class="of">/ 5</span><span class="model">{esc(model)}</span></div>'
        )
    strip = "".join(sparkline(card, posts, c, labels["c_" + c]) for c in CRITERIA)
    facts = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in counts.items())
    first = min(d for _, d in posts) if posts else ""
    return f"""<section class="quality" aria-label="{esc(labels["q_title"])}">
  <h2 class="frame-head">{esc(labels["q_title"])}</h2>
  <div class="headlines">{"".join(heads)}</div>
  <figure class="figure">
    {quality_figure(card, posts, labels)}
    <div class="strip">{strip}</div>
    <figcaption><span class="fig-no">{esc(labels["fig"])} 1.</span> {esc(labels["q_caption"].format(first=first))}
    <a href="{labels["scorecard_href"]}">{esc(labels["q_how"])}</a></figcaption>
  </figure>
  <dl class="counts">{facts}</dl>
</section>"""
