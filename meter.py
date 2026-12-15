"""The meter: which model wrote, judged and kept the site, and how many tokens it took, from data/usage.yaml.

data/usage.yaml is written by the runs (`hm usage --public`), JSON, which is valid YAML: a list of entries

    {"date": "2026-11-30", "run": "evening-desk", "article": "a-slug" or null, "recorded": true,
     "phases": [{"phase": "judging", "model": "claude-fable-5-2", "input_tokens": 0, "output_tokens": 0,
                 "cache_read_tokens": 0, "cache_write_tokens": 0, "rounds": 3, "judge": "precision"}]}

`run` is one of RUNS, or null only on an entry that was not measured; `rounds` and `judge` appear on judging phases
only. `recorded: false` with no phases marks what was not measured, shown as such, never estimated. The build fails
on an unknown key, run, phase or judge, a negative or non-integer count, or a malformed date or slug.

Tokens here are input, output and cache writes; cache reads are counted apart, because they are by far the largest
number and mean the least. Never money.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING

import axis

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

RUNS = (
    "evening-desk",
    "morning-press",
    "weekly-events",
    "self-improvement",
    "retrospective",
    "watchdog",
    "series-desk",
    "etsy-listing-desk",
)
PHASES = (
    "research",
    "timeline",
    "worry-or-sweep",
    "writing",
    "judging",
    "desk",
    "translation",
    "letters",
    "publishing",
    "improvement",
    "retrospective",
    "watchdog",
)
JUDGES = ("precision", "recall")
COUNTS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")
ENTRY_KEYS = frozenset({"date", "run", "article", "recorded", "phases"})
PHASE_KEYS = frozenset({"phase", "model", *COUNTS})
JUDGING_KEYS = frozenset({"rounds", "judge"})
MAX_MODELS = 8  # the chart's model toggle has room (and CSS rules) for this many
WHERE = "data/usage.yaml"
NARROW_SPACE = "\N{NARROW NO-BREAK SPACE}"  # the French thousands separator
MILLION, THOUSAND = 1_000_000, 1_000


def esc(value: str) -> str:
    """Escape text for HTML content and attributes."""
    return html.escape(value, quote=True)


@dataclass
class Phase:
    """One phase of one run: the model and its tokens."""

    phase: str
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    rounds: int = 0
    judge: str = ""

    @property
    def tokens(self) -> int:
        """Input, output and cache writes: what the run spent, cache reads apart."""
        return self.input_tokens + self.output_tokens + self.cache_write_tokens


@dataclass
class Entry:
    """One run's record for one article or for the day's upkeep."""

    date: date
    run: str | None
    article: str | None
    recorded: bool
    phases: list[Phase] = field(default_factory=list)

    @property
    def tokens(self) -> int:
        """Everything but cache reads."""
        return sum(p.tokens for p in self.phases)

    @property
    def cache_reads(self) -> int:
        """Cache reads, apart."""
        return sum(p.cache_read_tokens for p in self.phases)


def _phase(n: int, raw: dict[str, object], fail: Callable[[str, str], None]) -> Phase:
    """One phase, checked."""
    where = f"entry {n}"
    if not isinstance(raw, dict):
        fail(WHERE, f"{where}: a phase must be an object")
    extra = set(raw) - PHASE_KEYS - JUDGING_KEYS
    missing = PHASE_KEYS - set(raw)
    if extra or missing:
        fail(WHERE, f"{where}: phase keys wrong (unknown {sorted(extra)}, missing {sorted(missing)})")
    if raw["phase"] not in PHASES:
        fail(WHERE, f"{where}: unknown phase {raw['phase']!r}; known: {', '.join(PHASES)}")
    if set(raw) & JUDGING_KEYS and raw["phase"] != "judging":
        fail(WHERE, f"{where}: rounds and judge belong to judging phases only")
    if "judge" in raw and raw["judge"] not in JUDGES:
        fail(WHERE, f"{where}: judge must be precision or recall")
    if not isinstance(raw["model"], str) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", raw["model"]):
        fail(WHERE, f"{where}: model must be an exact model id like claude-fable-5-2, got {raw['model']!r}")
    for key in (*COUNTS, *(["rounds"] if "rounds" in raw else [])):
        value = raw[key]
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            fail(WHERE, f"{where}: {key} must be a whole number, 0 or more, got {value!r}")
    return Phase(
        phase=str(raw["phase"]),
        model=str(raw["model"]),
        **{k: int(raw[k]) for k in COUNTS},  # type: ignore[arg-type]
        rounds=int(raw.get("rounds", 0)),  # type: ignore[arg-type]
        judge=str(raw.get("judge", "")),
    )


def _entry(n: int, raw: dict[str, object], fail: Callable[[str, str], None]) -> Entry:
    """One entry, checked."""
    where = f"entry {n}"
    if not isinstance(raw, dict) or set(raw) != ENTRY_KEYS:
        fail(WHERE, f"{where}: needs exactly {', '.join(sorted(ENTRY_KEYS))}")
    try:
        day = date.fromisoformat(str(raw["date"]))
    except ValueError:
        fail(WHERE, f"{where}: date must be YYYY-MM-DD, got {raw['date']!r}")
    if not isinstance(raw["recorded"], bool):
        fail(WHERE, f"{where}: recorded must be true or false")
    if raw["run"] is not None and raw["run"] not in RUNS:
        fail(WHERE, f"{where}: unknown run {raw['run']!r}; known: {', '.join(RUNS)}")
    if raw["run"] is None and raw["recorded"]:
        fail(WHERE, f"{where}: a measured entry names its run")
    article = raw["article"]
    if article is not None and not (isinstance(article, str) and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", article)):
        fail(WHERE, f"{where}: article must be a slug or null, got {article!r}")
    phases = raw["phases"]
    if not isinstance(phases, list) or (not raw["recorded"] and phases):
        fail(WHERE, f"{where}: phases must be a list, empty when recorded is false")
    return Entry(day, raw["run"], article, raw["recorded"], [_phase(n, p, fail) for p in phases])  # type: ignore[arg-type]


def load(path: Path, fail: Callable[[str, str], None]) -> list[Entry]:
    """Every entry of data/usage.yaml, checked, oldest first."""
    raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    if not isinstance(raw, list):
        fail(WHERE, "must be a list of entries")
    entries = [_entry(n, e, fail) for n, e in enumerate(raw, 1)]
    models = {p.model for e in entries for p in e.phases}
    if len(models) > MAX_MODELS:
        fail(
            WHERE, f"{len(models)} models; the meter's toggle has room for {MAX_MODELS} (raise MAX_MODELS and the CSS)"
        )
    return sorted(entries, key=lambda e: (e.date, e.run or "", e.article or ""))


def as_json(entries: list[Entry], site: str) -> str:
    """/usage.json: the same data for others, under CC BY 4.0."""
    data = {
        "title": "Hard Felt: models and tokens per article and per day",
        "url": f"{site}/the-meter/",
        "licence": "CC BY 4.0",
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "about": (
            "Measured from the runs' own transcripts, never estimated; tokens, not money. tokens = input + output + "
            "cache writes; cache reads are counted apart. recorded false means not measured."
        ),
        "entries": [
            {
                "date": e.date.isoformat(),
                "run": e.run,
                "article": e.article,
                "recorded": e.recorded,
                "phases": [
                    {
                        "phase": p.phase,
                        "model": p.model,
                        **{k: getattr(p, k) for k in COUNTS},
                        **({"rounds": p.rounds} if p.phase == "judging" and p.rounds else {}),
                        **({"judge": p.judge} if p.judge else {}),
                    }
                    for p in e.phases
                ],
            }
            for e in entries
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


# --- Numbers in the page's language ------------------------------------------------------------------------------


def number(n: int, lang: str) -> str:
    """12,345 · 12.345 · 12 345 · 12,345."""
    text = f"{n:,}"
    return {"de": text.replace(",", "."), "fr": text.replace(",", NARROW_SPACE)}.get(lang, text)


def phase_rows(entries: list[Entry], t: dict[str, str]) -> list[tuple[str, str, int, int, int]]:
    """Per phase, in the meter's order: name, models (HTML, each id a token of its own), tokens, cache reads, rounds."""
    rows = []
    for phase in PHASES:
        ps = [p for e in entries for p in e.phases if p.phase == phase]
        if not ps:
            continue
        models = ", ".join(f'<span class="model-id">{esc(m)}</span>' for m in dict.fromkeys(p.model for p in ps))
        rounds = max((p.rounds for p in ps), default=0)
        rows.append((t["phase_" + phase], models, sum(p.tokens for p in ps), sum(p.cache_read_tokens for p in ps), rounds))
    return rows


def phase_table(entries: list[Entry], t: dict[str, str], lang: str) -> str:
    """A small table of one article's or one day's phases, with the total.

    A model id is one token (`.model-id`, never broken); a cell breaks only between ids and the table scrolls in its
    `.table-wrap` on a phone. tools/check_layout.py renders this very table with four ids in every language.
    """
    rows = phase_rows(entries, t)
    body = "".join(
        f'<tr><th scope="row">{esc(name)}</th><td class="model-ids">{models}</td><td class="num">{number(tokens, lang)}</td>'
        f'<td class="num">{number(cache, lang)}</td><td class="num">{rounds or ""}</td></tr>'
        for name, models, tokens, cache, rounds in rows
    )
    total = (
        f'<tr class="total"><th scope="row">{esc(t["col_total"])}</th><td></td>'
        f'<td class="num">{number(sum(r[2] for r in rows), lang)}</td>'
        f'<td class="num">{number(sum(r[3] for r in rows), lang)}</td><td></td></tr>'
    )
    return f"""<div class="table-wrap"><table class="scores-table meter-table"><thead><tr><th>{esc(t["col_phase"])}</th>
<th>{esc(t["col_models"])}</th><th class="num">{esc(t["col_tokens"])}</th><th class="num">{esc(t["col_cache"])}</th>
<th class="num">{esc(t["col_rounds"])}</th></tr></thead><tbody>{body}{total}</tbody></table></div>"""


def compact(n: float, lang: str) -> str:
    """1.2M, 340k: for the chart's axis."""
    if n >= MILLION:
        text = f"{n / MILLION:.1f}".removesuffix(".0") + "M"
    elif n >= THOUSAND:
        text = f"{n / THOUSAND:.0f}k"
    else:
        text = f"{n:.0f}"
    return text.replace(".", ",") if lang in {"de", "fr"} else text


# --- The chart: tokens per day, stacked by phase, one figure per model ------------------------------------------


def days(entries: list[Entry], model: str = "") -> dict[date, dict[str, int]]:
    """Tokens per day and phase, for one model or all."""
    out: dict[date, dict[str, int]] = {}
    for e in entries:
        for p in e.phases:
            if model and p.model != model:
                continue
            out.setdefault(e.date, {}).setdefault(p.phase, 0)
            out[e.date][p.phase] += p.tokens
    return out


def chart(entries: list[Entry], model: str, t: dict[str, str], lang: str, day_label: Callable[[date], str]) -> str:
    """Tokens per day, a bar per day stacked by phase in ink tones, as inline SVG; empty when nothing was measured."""
    per_day = days(entries, model)
    if not per_day:
        return ""
    width, left, right, top, bottom = 640, 52, 628, 14, 210
    dates = sorted(per_day)
    peak = max(sum(v.values()) for v in per_day.values()) or 1
    step = (right - left) / max(len(dates), 1)
    bar = min(step * 0.62, 46)

    def y(v: float) -> float:
        return bottom - v * (bottom - top) / peak

    alt = t["meter_chart_alt"].format(model=model or t["meter_all_models"])
    out = [f'<svg class="fig fig-meter" viewBox="0 0 {width} {bottom + 44}" role="img" aria-label="{esc(alt)}">']
    for frac in (0, 0.5, 1):
        out.append(f'<line class="grid" x1="{left}" y1="{y(peak * frac):.1f}" x2="{right}" y2="{y(peak * frac):.1f}"/>')
        out.append(
            f'<text class="tick tick-y" x="{left - 8}" y="{y(peak * frac) + 4:.1f}">{compact(peak * frac, lang)}</text>'
        )
    centres = [left + step * (i + 0.5) for i in range(len(dates))]
    marked = axis.shown(centres, [d.isoformat() for d in dates], end=right if len(dates) > 1 else None)
    for i, d in enumerate(dates):
        x = left + step * (i + 0.5)
        base = 0
        for phase in PHASES:
            v = per_day[d].get(phase, 0)
            if not v:
                continue
            title = f"{day_label(d)} · {t['phase_' + phase]}: {number(v, lang)}"
            out.append(
                f'<rect class="seg ph-{phase}" x="{x - bar / 2:.1f}" y="{y(base + v):.1f}" width="{bar:.1f}" '
                f'height="{max(y(base) - y(base + v), 0.5):.1f}"><title>{esc(title)}</title></rect>'
            )
            base += v
        if i in marked:
            end = i == len(dates) - 1 and len(dates) > 1
            tx = right if end else x
            css = "tick tick-end" if end else "tick"
            out.append(f'<text class="{css}" x="{tx:.1f}" y="{bottom + 18}">{esc(day_label(d))}</text>')
    out.append(f'<line class="axis" x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}"/>')
    out.append("</svg>")
    return "".join(out)


def legend(entries: list[Entry], t: dict[str, str]) -> str:
    """The phases that occur, with their swatch."""
    used = [p for p in PHASES if any(x.phase == p for e in entries for x in e.phases)]
    items = "".join(
        f'<li><svg class="swatch" viewBox="0 0 12 12" aria-hidden="true"><rect class="seg ph-{p}" width="12" '
        f'height="12"/></svg>{esc(t["phase_" + p])}</li>'
        for p in used
    )
    return f'<ul class="meter-legend">{items}</ul>' if items else ""
