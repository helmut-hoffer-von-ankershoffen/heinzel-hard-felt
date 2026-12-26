"""The judges' scores as figures: inline SVG in ink, drawn at build time from scorecard.yaml.

scorecard.yaml is JSON (JSON is valid YAML), so it reads without a YAML library. Every judging is its own record
(post, role, model, model id, rubric version, date) and is never overwritten; a post's figure shows the latest
judging per role. Which model judged on the day and which looked back, and the figures of the whole blog: judges.py.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

import judges
import translated
from timeline import original

if TYPE_CHECKING:
    from pathlib import Path

CRITERIA = ("grounded", "one_idea", "structure", "voice", "wit", "fairness", "usefulness")
ROLES = judges.ROLES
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
    at: int = 0  # its place in the file, which only ever grows at its end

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

    def rounds(self, post: str, role: str) -> list[Judging]:
        """Every judging of one post by one judge, oldest first."""
        return judges.in_order((j for j in self.judgings if j.post == post), role).get(post, [])

    def judge(self, role: str, articles: list[judges.Article]) -> judges.Judge:
        """One judge over these articles: who scored them on their day, and what the newest model says of them now."""
        return judges.Judge(self.judgings, role, articles)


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
            at=at,
        )
        for at, r in enumerate(data["records"])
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
        'alt="Precision and Recall, two old felt Heinzelmännchen in evening dress, in their box above the stage"></picture>'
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
    means = []
    for role, j in (("precision", p), ("recall", r)):
        if not j:
            continue
        first = judges.on_day(card.rounds(post, role))
        was = labels["jd_mark_day"].format(score=judges.num(first.mean, lang), model=first.model) if first is not j else ""
        means.append(
            f'<li>{avatar(role, 44, labels)}<span class="who">{esc(labels["role_" + role])}'
            f'<svg class="key" viewBox="0 0 14 14" aria-hidden="true">{mark(role, 7, 7, 5)}</svg></span>'
            f'<span class="num">{judges.num(j.mean, lang)}</span><span class="model">{esc(j.model)}'
            f"{f'<br>{esc(was)}' if was else ''}</span></li>"
        )
    rubric = max(str(j.rubric) for j in latest.values())
    cap1 = labels["fig1_caption"].format(
        rubric=rubric,
        precision=f"{p.model}, {judges.day(p.date, lang)}" if p else "",
        recall=f"{r.model}, {judges.day(r.date, lang)}" if r else "",
    )
    exchanges = card.box.get(post, {})
    lines = exchange_lines(exchanges.get(lang, []), exchanges.get("en", []), labels, 40)
    small = esc(labels["box_smallprint"].format(precision=p.model if p else "", recall=r.model if r else ""))
    return f"""<section class="box" aria-label="{esc(labels["box"])}">
  <a class="box-picture" href="{labels["the_box_href"]}">{picture_of_the_box("box-photo")}</a>
  <h2 class="box-head"><a href="{labels["the_box_href"]}">{esc(labels["box"])}</a></h2>
  <ul class="means">{"".join(means)}</ul>
  <figure class="figure">
    {criteria_figure(latest, labels)}
    <figcaption>{esc(cap1)}
    <a href="{labels["rubric_href"]}">{esc(labels["rubric"])}</a> ·
    <a href="{labels["scorecard_href"]}#{post}">{esc(labels["scorecard_row"])}</a></figcaption>
  </figure>
  {reasons_table(latest, labels)}
  {judges.rounds_table(card.judgings, post, labels)}
  <div class="exchange">{lines}</div>
  <p class="smallprint">{small}</p>
</section>"""


MIN_TOTAL = 28  # the threshold to print: each judge's total out of 35, as the rubric states
THRESHOLD = MIN_TOTAL / len(CRITERIA)  # the same threshold as a mean per criterion, the line in the figures


def criteria_table(both: list[judges.Judge], labels: dict[str, str]) -> str:
    """The seven criteria as readable rows: each judge's mean over all articles, by the newest model, and both marks on a small axis."""
    lang = labels["lang"]
    rows = []
    for c in CRITERIA:
        cells, marks_svg = [], []
        for judge in both:
            js = [j for j in judge.now if j]
            m = sum(j.scores[c] for j in js) / len(js) if js else None
            cells.append(f'<td class="num">{judges.num(m, lang)}</td>' if m is not None else '<td class="num"></td>')
            if m is not None:
                dy = -3 if judge.role == "precision" else 3
                marks_svg.append(mark(judge.role, x_of(m, 6, 114), 9 + dy, 4))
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
    by = labels["jd_by"].format(**{j.role: j.newest.model for j in both if j.newest})
    return (
        f'<div class="table-wrap"><table class="criteria">{head}<tbody>{"".join(rows)}</tbody></table></div>'
        f'<p class="jd-by">{esc(by)}</p>'
    )


def judge_blocks(card: Card, articles: list[judges.Article], labels: dict[str, str]) -> str:
    """Precision with his figures, below them Recall with hers: the number, and what it was made of."""
    return "".join(
        f'<div class="judge judge-{role}">{judges.headline(judge, labels, avatar(role, 48, labels))}'
        f'<div class="judge-figs">{judges.figures(judge, labels, THRESHOLD)}</div></div>'
        for role in ROLES
        for judge in [card.judge(role, articles)]
    )


def quality_panel(card: Card, articles: list[judges.Article], labels: dict[str, str], extras: dict[str, object]) -> str:
    """The front page's box: the critics on the whole blog, each with number and figures, the criteria, their take."""
    counts = extras["counts"]
    facts = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in counts.items())
    take = extras["take"]
    lines = exchange_lines(take["lines"], take["english"], labels, 36)
    dateline = labels["take_dateline"].format(date=take["date"], n=take["articles"])
    return f"""<section class="quality box-front" aria-label="{esc(labels["front_box"])}">
  <a class="box-picture" href="{labels["the_box_href"]}">{picture_of_the_box("box-photo")}</a>
  <h2 class="frame-head"><a href="{labels["the_box_href"]}">{esc(labels["front_box"])}</a></h2>
  {judge_blocks(card, articles, labels)}
  <details class="sub-scores"><summary>{esc(labels["show_subscores"])}</summary>
  {criteria_table([card.judge(role, articles) for role in ROLES], labels)}
  <dl class="counts">{facts}</dl>
  </details>
  <div class="exchange">{lines}</div>
  <p class="dateline">{esc(dateline)}</p>
  <p class="box-links"><a href="{labels["scorecard_href"]}#scores">{esc(labels["all_scores"])} →</a>
  <a href="{labels["rubric_href"]}">{esc(labels["rubric_link"])} →</a></p>
</section>{extras["script"]}"""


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
