"""The judges' scores as figures: inline SVG in ink, drawn at build time from scorecard.yaml.

scorecard.yaml is JSON (JSON is valid YAML), so it reads without a YAML library. Every judging is its own record
(post, role, model, model id, rubric version, date) and is never overwritten; a post's figure shows the latest
judging per role, and the figure over time shows them all.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

import axis
import translated
from timeline import original

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

CRITERIA = ("grounded", "one_idea", "structure", "voice", "wit", "fairness", "usefulness")
ROLES = ("precision", "recall")
SCALE = (1, 5)


@dataclass
class Judging:
    """One judge's scores for one post on one day."""

    post: str
    role: str
    model: str
    model_id: str
    rubric: str
    date: str
    seq: int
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

    rubric: str
    judgings: list[Judging]
    box: dict[str, dict[str, list[list[str]]]]

    def latest(self, post: str) -> dict[str, Judging]:
        """The latest judging per role for one post."""
        out: dict[str, Judging] = {}
        for j in sorted((j for j in self.judgings if j.post == post), key=lambda j: (j.date, j.seq)):
            out[j.role] = j
        return out

    def history(self, post: str) -> list[Judging]:
        """Every judging of one post, oldest first."""
        return sorted((j for j in self.judgings if j.post == post), key=lambda j: (j.seq, j.role))


def load(path: Path) -> Card:
    """Read scorecard.yaml."""
    data = json.loads(path.read_text(encoding="utf-8"))
    judgings = [
        Judging(
            post=r["post"],
            role=r["role"],
            model=r["model"],
            model_id=r["model_id"],
            rubric=str(r["rubric"]),
            date=r["date"],
            seq=int(r.get("seq", 1)),
            scores={c: r["scores"][c]["score"] for c in CRITERIA},
            reasons={c: r["scores"][c]["reason"] for c in CRITERIA},
            total=r["total"],
            one_change=r["one_change"],
        )
        for r in data["records"]
    ]
    return Card(rubric=str(data["rubric"]), judgings=judgings, box=data.get("box", {}))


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
    out.append("</svg>")
    return "".join(out)


def time_figure(history: list[Judging], labels: dict[str, str]) -> str:
    """Fig. 2: the mean score of each judging in order, one line per role, each point named by its model and date.

    Points are placed by the order of the judgings, not by date, so two judgings on one day stay apart.
    """
    width, left, right, top, bottom = 440, 40, 330, 14, 120
    seqs = sorted({j.seq for j in history})
    span = max(len(seqs) - 1, 1)

    def xs(q: int) -> float:
        return (left + right) / 2 if len(seqs) == 1 else left + 20 + seqs.index(q) * (right - left - 40) / span

    def ym(m: float) -> float:
        return bottom - (m - SCALE[0]) * (bottom - top) / (SCALE[1] - SCALE[0])

    alt = esc(labels["fig2_alt"])
    out = [f'<svg class="fig fig-time" viewBox="0 0 {width} {bottom + 34}" role="img" aria-label="{alt}">']
    for v in range(SCALE[0], SCALE[1] + 1):
        out.append(f'<line class="grid" x1="{left}" y1="{ym(v):.1f}" x2="{right}" y2="{ym(v):.1f}"/>')
        out.append(f'<text class="tick tick-y" x="{left - 8}" y="{ym(v) + 4:.1f}">{v}</text>')
    out.append(f'<line class="axis" x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}"/>')
    firsts = [next(j for j in history if j.seq == q) for q in seqs]
    versions = [f" · v{j.rubric}" for j in firsts]
    ticks = axis.shown([xs(q) for q in seqs], [str(j.date) for j in firsts], versions)
    for i, (q, first) in enumerate(zip(seqs, firsts, strict=True)):
        if i in ticks:
            text = axis.short_day(date.fromisoformat(str(first.date)), labels["lang"]) + versions[i]
            out.append(f'<text class="tick" x="{xs(q):.1f}" y="{bottom + 16}">{esc(text)}</text>')
    for role in ROLES:
        points = [j for j in history if j.role == role]
        if len(points) > 1:
            path = " ".join(f"{xs(j.seq):.1f},{ym(j.mean):.1f}" for j in points)
            out.append(f'<polyline class="line line-{role}" points="{path}"/>')
        for j in points:
            x, y = xs(j.seq), ym(j.mean)
            out.append(mark(role, x, y))
        last = points[-1] if points else None
        if last:
            dy = -9 if role == "precision" else 17
            out.append(
                f'<text class="point" x="{xs(last.seq) + 10:.1f}" y="{ym(last.mean) + dy:.1f}">'
                f"{last.mean:.1f} {esc(last.model)}</text>"
            )
    out.append("</svg>")
    return "".join(out)


def avatar(role: str, size: int = 44, labels: dict[str, str] | None = None) -> str:
    """A critic's small felt portrait, linked to his page on the editorial team when the labels give the address."""
    name = "Precision" if role == "precision" else "Recall"
    pic = (
        f'<picture class="avatar avatar-{role}"><source type="image/webp" srcset="/images/{role}-240.webp">'
        f'<img src="/images/{role}-240.jpg" width="{size}" height="{size}" alt="{name}" loading="lazy"></picture>'
    )
    if labels and "team_href" in labels:
        return f'<a class="avatar-link" href="{labels["team_href"]}{role}/">{pic}</a>'
    return pic


def threshold_label(labels: dict[str, str]) -> str:
    """'threshold to print, 4.0' in the page's language, from the threshold itself."""
    value = f"{THRESHOLD:.1f}"
    if labels.get("lang") in {"de", "fr"}:
        value = value.replace(".", ",")
    return labels["q_threshold"].format(threshold=value)


def said(text: str, labels: dict[str, str]) -> str:
    """A judge's English text on a page: our translation first and the marked original on a localized page."""
    return translated.STORE.both(text, labels.get("lang", "en"), labels.get("tr_original", ""), esc)


def exchange_lines(lines: list[list[str]], english: list[list[str]], labels: dict[str, str], size: int) -> str:
    """The critics' exchange in the page's language.

    On a localized page each line also shows the English original the critics wrote, marked as the original.

    Raises:
        ValueError: the two languages have a different number of lines.
    """
    lang = labels.get("lang", "en")
    if len(lines) != len(english):
        msg = f"an exchange has {len(lines)} lines in {lang} and {len(english)} in English"
        raise ValueError(msg)
    return "".join(
        f'<div class="line line-{who.lower()}">{avatar(who.lower(), size, labels)}<p><span class="speaker">'
        f"{esc(labels['role_' + who.lower()])}</span> {esc(text)}"
        f"{original(en, lang, labels.get('tr_original', '')) if lang != 'en' else ''}</p></div>"
        for (who, text), (_, en) in zip(lines, english, strict=True)
    )


def reasons_table(latest: dict[str, Judging], labels: dict[str, str]) -> str:
    """The judges' one-line reasons per criterion, for a fold-out."""
    p, r = latest.get("precision"), latest.get("recall")
    rows = []
    for c in CRITERIA:
        cells = "".join(
            f'<td><span class="num">{j.scores[c]}</span> {said(j.reasons[c], labels)}</td>' if j else "<td></td>"
            for j in (p, r)
        )
        rows.append(f'<tr><th scope="row">{esc(labels["c_" + c])}</th>{cells}</tr>')
    change = "".join(
        f"<p><b>{esc(labels['role_' + role])}:</b> {said(j.one_change, labels)}</p>"
        for role, j in (("precision", p), ("recall", r))
        if j
    )
    return f"""<details class="why">
  <summary>{esc(labels["why_scores"])}</summary>
  <p class="reasons-note">{esc(labels["reasons_note"])}</p>
  <div class="table-wrap"><table class="reasons">
    <thead><tr><th></th><th>{avatar("precision", 24, labels)} {esc(labels["role_precision"])}</th>
    <th>{avatar("recall", 24, labels)} {esc(labels["role_recall"])}</th></tr></thead>
    <tbody>{"".join(rows)}</tbody></table></div>
  <p class="frame-head">{esc(labels["one_change"])}</p><div>{change}</div>
</details>"""


def picture_of_the_box(css: str) -> str:
    """The two critics in their theatre box."""
    return (
        f'<picture class="{css}"><source type="image/webp" srcset="/images/the-box-800.webp 800w, '
        f'/images/the-box-1360.webp 1360w" sizes="(min-width: 760px) 720px, 100vw">'
        '<img src="/images/the-box-1360.jpg" width="1360" height="768" loading="lazy" '
        'alt="Precision and Recall, two old felt Heinzels in evening dress, in their box above the stage"></picture>'
    )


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
    """The box above the stage: Precision and Recall, their figures, their reasons and their exchange."""
    latest = card.latest(post)
    if not latest:
        return ""
    p, r = latest.get("precision"), latest.get("recall")
    means = "".join(
        f'<li>{avatar(role, 44, labels)}<span class="who">{esc(labels["role_" + role])}'
        f'<svg class="key" viewBox="0 0 14 14" aria-hidden="true">{mark(role, 7, 7, 5)}</svg></span>'
        f'<span class="num">{j.mean:.1f}</span><span class="model">{esc(j.model)}</span></li>'
        for role, j in (("precision", p), ("recall", r))
        if j
    )
    first = "" if len(card.history(post)) > len(latest) else f" {labels['first_judging']}"
    date = max(j.date for j in latest.values())
    rubric = max(str(j.rubric) for j in latest.values())
    cap1 = labels["fig1_caption"].format(
        rubric=rubric, date=date, precision=p.model if p else "", recall=r.model if r else ""
    )
    cap2 = esc(labels["fig2_caption"]) + esc(first)
    exchanges = card.box.get(post, {})
    lines = exchange_lines(exchanges.get(lang, []), exchanges.get("en", []), labels, 40)
    small = esc(labels["box_smallprint"].format(precision=p.model if p else "", recall=r.model if r else ""))
    return f"""<section class="box" aria-label="{esc(labels["box"])}">
  <a class="box-picture" href="{labels["the_box_href"]}">{picture_of_the_box("box-photo")}</a>
  <h2 class="box-head"><a href="{labels["the_box_href"]}">{esc(labels["box"])}</a></h2>
  <ul class="means">{means}</ul>
  <figure class="figure">
    {criteria_figure(latest, labels)}
    <figcaption><span class="fig-no">{esc(labels["fig"])} 1.</span> {esc(cap1)}
    <a href="{labels["rubric_href"]}">{esc(labels["rubric"])}</a> ·
    <a href="{labels["scorecard_href"]}#{post}">{esc(labels["scorecard_row"])}</a></figcaption>
  </figure>
  {reasons_table(latest, labels)}
  <figure class="figure figure-small">
    {time_figure(card.history(post), labels)}
    <figcaption><span class="fig-no">{esc(labels["fig"])} 2.</span> {cap2}</figcaption>
  </figure>
  <div class="exchange">{lines}</div>
  <p class="smallprint">{small}</p>
</section>"""


MIN_TOTAL = 28  # the threshold to print: each judge's total out of 35, as the rubric states
THRESHOLD = MIN_TOTAL / len(CRITERIA)  # the same threshold as a mean per criterion, the line in the figures


def quality_figure(card: Card, posts: list[tuple[str, str]], labels: dict[str, str]) -> str:
    """Editorial quality over time: each post's mean per judge at its publication date, the threshold dashed.

    The latest model per role draws the line; earlier models' judgings of the same posts stay as faint points, and a
    rule marks each date from which a role's model changed.
    """
    width, left, right, top, bottom = 560, 44, 520, 16, 170
    order = [slug for slug, _ in sorted(posts, key=lambda item: item[1])]
    span = max(len(order) - 1, 1)

    def xd(slug: str) -> float:
        """Posts are placed in order of publication, so two posts of one day stay apart."""
        if len(order) == 1:
            return (left + right) / 2
        pad = 60
        return left + pad + order.index(slug) * (right - left - 2 * pad) / span

    def ym(m: float) -> float:
        return bottom - (m - SCALE[0]) * (bottom - top) / (SCALE[1] - SCALE[0])

    alt = esc(labels["q_fig_alt"])
    out = [f'<svg class="fig fig-quality" viewBox="0 0 {width} {bottom + 40}" role="img" aria-label="{alt}">']
    for v in range(SCALE[0], SCALE[1] + 1):
        out.append(f'<line class="grid" x1="{left}" y1="{ym(v):.1f}" x2="{right}" y2="{ym(v):.1f}"/>')
        out.append(f'<text class="tick tick-y" x="{left - 8}" y="{ym(v) + 4:.1f}">{v}</text>')
    out.append(f'<line class="threshold" x1="{left}" y1="{ym(THRESHOLD):.1f}" x2="{right}" y2="{ym(THRESHOLD):.1f}"/>')
    # The label is a key below the data (no judging falls there), never on the points at the line's right end.
    key_y = ym(2.0)
    out.append(f'<line class="threshold" x1="{left + 8}" y1="{key_y:.1f}" x2="{left + 36}" y2="{key_y:.1f}"/>')
    out.append(f'<text class="note note-start" x="{left + 44}" y="{key_y + 4:.1f}">{esc(threshold_label(labels))}</text>')
    out.append(f'<line class="axis" x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}"/>')
    dates = sorted({d for _, d in posts})
    mids = [sum(xd(s) for s, dd in posts if dd == d) / sum(dd == d for _, dd in posts) for d in dates]
    for i in sorted(axis.shown(mids, dates)):
        text = axis.short_day(date.fromisoformat(dates[i]), labels["lang"])
        out.append(f'<text class="tick" x="{mids[i]:.1f}" y="{bottom + 18}">{esc(text)}</text>')
    for slug, _d in sorted(posts, key=lambda item: item[1]):
        out.append(f'<line class="grid" x1="{xd(slug):.1f}" y1="{bottom}" x2="{xd(slug):.1f}" y2="{bottom + 5}"/>')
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
    for slug, _d in sorted(posts, key=lambda item: item[1]):
        judged = [j for j in card.history(slug) if j.role == role]
        if not judged:
            continue
        last = judged[-1]
        main.append((xd(slug), ym(last.mean)))
        out.extend(
            mark(role, xd(slug), ym(old.mean), 3.2).replace('class="m-', 'class="faint m-')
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


def criteria_table(card: Card, posts: list[tuple[str, str]], labels: dict[str, str]) -> str:
    """The seven criteria as readable rows: the mean per judge over all posts, and both marks on a small axis."""
    rows = []
    for c in CRITERIA:
        cells, marks_svg = [], []
        for role in ("precision", "recall"):
            js = [card.latest(slug).get(role) for slug, _ in posts]
            js = [j for j in js if j]
            m = sum(j.scores[c] for j in js) / len(js) if js else None
            cells.append(f'<td class="num">{m:.1f}</td>' if m is not None else '<td class="num"></td>')
            if m is not None:
                dy = -3 if role == "precision" else 3
                marks_svg.append(mark(role, x_of(m, 6, 114), 9 + dy, 4))
        axis = (
            '<svg class="mini" viewBox="0 0 120 18" aria-hidden="true">'
            '<line class="grid" x1="6" y1="9" x2="114" y2="9"/>'
            + "".join(
                f'<line class="grid" x1="{x_of(t, 6, 114):.1f}" y1="5" x2="{x_of(t, 6, 114):.1f}" y2="13"/>'
                for t in range(1, 6)
            )
            + "".join(marks_svg)
            + "</svg>"
        )
        link = f'<a href="{labels["rubric_href"]}#{c.replace("_", "-")}">{esc(labels["c_" + c])}</a>'
        rows.append(f'<tr><th scope="row">{link}</th>{cells[0]}<td>{axis}</td>{cells[1]}</tr>')
    head = (
        f'<thead><tr><th></th><th class="num">{avatar("precision", 24, labels)}</th><th class="axis-head">1 … 5</th>'
        f'<th class="num">{avatar("recall", 24, labels)}</th></tr></thead>'
    )
    return f'<div class="table-wrap"><table class="criteria">{head}<tbody>{"".join(rows)}</tbody></table></div>'


def quality_panel(card: Card, posts: list[tuple[str, str]], labels: dict[str, str], extras: dict[str, object]) -> str:
    """The front page's box: the critics on the whole blog, their numbers, the figure, the criteria, their take."""
    heads = []
    for role in ("precision", "recall"):
        latest = [card.latest(slug).get(role) for slug, _ in posts]
        latest = [j for j in latest if j]
        value = f"{sum(j.mean for j in latest) / len(latest):.1f}" if latest else ""
        model = latest[-1].model if latest else ""
        heads.append(
            f'<div class="headline">{avatar(role, 48, labels)}<span class="who">{esc(labels["role_" + role])}</span>'
            f'<span class="big">{value}</span><span class="of">/ 5</span><span class="model">{esc(model)}</span></div>'
        )
    counts = extras["counts"]
    facts = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in counts.items())
    take = extras["take"]
    lines = exchange_lines(take["lines"], take["english"], labels, 36)
    first = min(d for _, d in posts) if posts else ""
    dateline = labels["take_dateline"].format(date=take["date"], n=take["articles"])
    return f"""<section class="quality box-front" aria-label="{esc(labels["front_box"])}">
  <a class="box-picture" href="{labels["the_box_href"]}">{picture_of_the_box("box-photo")}</a>
  <h2 class="frame-head"><a href="{labels["the_box_href"]}">{esc(labels["front_box"])}</a></h2>
  <div class="headlines">{"".join(heads)}</div>
  <figure class="figure">
    {quality_figure(card, posts, labels)}
    <figcaption><span class="fig-no">{esc(labels["fig"])} 1.</span>
    {esc(labels["q_caption"].format(first=first))}</figcaption>
  </figure>
  <details class="sub-scores"><summary>{esc(labels["show_subscores"])}</summary>
  {criteria_table(card, posts, labels)}
  <dl class="counts">{facts}</dl>
  </details>
  <div class="exchange">{lines}</div>
  <p class="dateline">{esc(dateline)}</p>
  <p class="box-links"><a href="{labels["scorecard_href"]}">{esc(labels["all_scores"])} →</a>
  <a href="{labels["rubric_href"]}">{esc(labels["rubric_link"])} →</a></p>
</section>"""


CONCEPT = ("purpose", "honesty", "method", "usefulness", "voice_design", "sustainability")


def concept_section(
    records: list[dict[str, object]], lines: list[list[str]], labels: dict[str, str], english: list[list[str]]
) -> str:
    """The concept, judged: a dot plot of the latest judging per role, the reasons, the changes, the exchange."""
    latest: dict[str, dict[str, object]] = {}
    for r in sorted(records, key=lambda r: r["date"]):
        latest[str(r["role"])] = r
    if not latest:
        return ""
    width, left, right, top, row = 440, 130, 420, 14, 28
    height = top + row * len(CONCEPT) + 34
    alt = esc(labels["concept_title"])
    out = [f'<svg class="fig fig-criteria" viewBox="0 0 {width} {height}" role="img" aria-label="{alt}">']
    for tick in range(1, 6):
        x = x_of(tick, left, right)
        out.append(f'<line class="grid" x1="{x:.1f}" y1="{top - 6}" x2="{x:.1f}" y2="{height - 26}"/>')
        out.append(f'<text class="tick" x="{x:.1f}" y="{height - 10}">{tick}</text>')
    for i, c in enumerate(CONCEPT):
        y = top + i * row + row / 2
        out.append(f'<text class="label" x="0" y="{y + 4:.1f}">{esc(labels["k_" + c])}</text>')
        out.append(f'<line class="row" x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}"/>')
        vals = {role: r["scores"][c]["score"] for role, r in latest.items()}
        if len(vals) == 2:  # noqa: PLR2004
            xs = sorted(x_of(v, left, right) for v in vals.values())
            out.append(f'<line class="span" x1="{xs[0]:.1f}" y1="{y:.1f}" x2="{xs[1]:.1f}" y2="{y:.1f}"/>')
        same = len(set(vals.values())) == 1
        for role, v in vals.items():
            dy = (-3.5 if role == "precision" else 3.5) if same else 0
            out.append(mark(role, x_of(v, left, right), y + dy))
    out.append("</svg>")
    totals = "".join(
        f'<li>{avatar(role, 44, labels)}<span class="who">{esc(labels["role_" + role])}</span>'
        f'<span class="num">{r["total"]}/30</span><span class="model">{esc(str(r["model"]))}</span></li>'
        for role, r in latest.items()
    )
    rows = "".join(
        f'<tr><th scope="row">{esc(labels["k_" + c])}</th>'
        + "".join(
            f'<td><span class="num">{latest[role]["scores"][c]["score"]}</span> '
            f"{said(str(latest[role]['scores'][c]['reason']), labels)}</td>"
            for role in ("precision", "recall")
            if role in latest
        )
        + "</tr>"
        for c in CONCEPT
    )
    changes = "".join(
        f"<p><b>{esc(labels['role_' + role])}:</b> {said(str(r['one_change']), labels)}</p>"
        for role, r in latest.items()
    )
    talk = exchange_lines(lines, english, labels, 40)
    date = max(str(r["date"]) for r in latest.values())
    return f"""<section class="box concept-box" aria-label="{esc(labels["concept_title"])}">
  <h2 class="box-head">{esc(labels["concept_title"])} · {esc(date)}</h2>
  <p class="concept-intro">{esc(labels["concept_intro"])}</p>
  <ul class="means">{totals}</ul>
  <figure class="figure">{"".join(out)}</figure>
  <details class="why"><summary>{esc(labels["why_scores"])}</summary>
    <p class="reasons-note">{esc(labels["reasons_note"])}</p>
    <div class="table-wrap"><table class="reasons"><thead><tr><th></th>
    <th>{avatar("precision", 24, labels)} {esc(labels["role_precision"])}</th>
    <th>{avatar("recall", 24, labels)} {esc(labels["role_recall"])}</th></tr></thead><tbody>{rows}</tbody></table></div>
    <p class="frame-head">{esc(labels["one_change"])}</p><div>{changes}</div>
  </details>
  <div class="exchange">{talk}</div>
</section>"""
