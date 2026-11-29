"""p(broom): the share of a day's Worry or Sweep headlines that the crab swept, as a felt dial and as figures.

Not a forecast. A mood, measured. Generated at build time from worry-or-sweep.yaml; no script.
"""

from __future__ import annotations

import html
import math


def esc(value: str) -> str:
    """Escape text for SVG and HTML."""
    return html.escape(value, quote=True)


def ratio(edition: dict[str, object]) -> tuple[int, int]:
    """Swept and sorted in one edition."""
    entries = edition["entries"]
    return sum(e["verdict"] == "sweep" for e in entries), len(entries)


def value(edition: dict[str, object]) -> float:
    """p(broom) of one edition, from 0 to 1."""
    swept, total = ratio(edition)
    return swept / total if total else 0.0


def _point(cx: float, cy: float, r: float, p: float) -> tuple[float, float]:
    """A point on the half circle: p = 1 at the left (the sun), p = 0 at the right (the skull)."""
    angle = math.pi * p
    return cx - r * math.cos(math.pi - angle), cy - r * math.sin(math.pi - angle)


SUN = (
    '<g class="dial-sun"><circle cx="0" cy="0" r="5"/>'
    '<path d="M0-9v-3M0 9v3M-9 0h-3M9 0h3M-6.4-6.4l-2-2M6.4 6.4l2 2M-6.4 6.4l-2 2M6.4-6.4l2-2"/></g>'
)
ROLLING = 7
SKULL = (
    '<g class="dial-skull"><path d="M-6 1a6 6 0 1 1 12 0v3h-2v3h-8v-3h-2z"/>'
    '<circle class="hole" cx="-2.3" cy="0" r="1.6"/><circle class="hole" cx="2.3" cy="0" r="1.6"/></g>'
)


def dial(edition: dict[str, object], label: str, *, mini: bool = False) -> str:
    """The felt dial: a stitched half circle, ticks at 0, 25, 50, 75 and 100, a sun and a skull, one needle."""
    w, h = (120, 70) if mini else (320, 190)
    cx, cy, r = w / 2, h - (10 if mini else 26), (w / 2) - (14 if mini else 34)
    p = value(edition)
    out = [
        f'<svg class="dial{" dial-mini" if mini else ""}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(label)}">'
    ]
    x0, y0 = _point(cx, cy, r, 1)
    x1, y1 = _point(cx, cy, r, 0)
    out.append(f'<path class="dial-arc" d="M{x0:.1f} {y0:.1f} A{r} {r} 0 0 1 {x1:.1f} {y1:.1f}"/>')
    for t in (0, 25, 50, 75, 100):
        xa, ya = _point(cx, cy, r - (4 if mini else 6), t / 100)
        xb, yb = _point(cx, cy, r + (4 if mini else 6), t / 100)
        out.append(f'<line class="dial-tick" x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}"/>')
        if not mini:
            xt, yt = _point(cx, cy, r + 20, t / 100)
            out.append(f'<text class="dial-num" x="{xt:.1f}" y="{yt + 4:.1f}">{t}</text>')
    s = 0.8 if mini else 1.4
    out.append(
        f'<g transform="translate({x0 - (8 if mini else 22):.1f} {y0 + (2 if mini else 0):.1f}) scale({s})">{SUN}</g>'
    )
    out.append(
        f'<g transform="translate({x1 + (8 if mini else 22):.1f} {y1 + (2 if mini else 0):.1f}) scale({s})">{SKULL}</g>'
    )
    angle = 180 * (1 - p)  # degrees clockwise from pointing left
    length = r - (8 if mini else 16)
    half = 2 if mini else 3
    out.append(
        f'<g class="needle-wrap" transform="translate({cx} {cy})"><g class="needle" '
        f'transform="rotate({angle:.1f})"><path d="M0 -{half} L-{length:.1f} 0 L0 {half} z"/></g>'
        f'<circle class="hub" r="{3 if mini else 6}"/></g>'
    )
    out.append("</svg>")
    return "".join(out)


def trend(editions: list[dict[str, object]], labels: dict[str, str], *, large: bool = False) -> str:
    """p(broom) per edition over time: points joined by a stitched line, the axis from 0 to 100 percent."""
    eds = sorted(editions, key=lambda e: e["date"])
    w, h = (560, 220) if large else (320, 130)
    left, right, top, bottom = 40, w - 16, 14, h - 30
    n = max(len(eds) - 1, 1)

    def xi(i: int) -> float:
        return (left + right) / 2 if len(eds) == 1 else left + 20 + i * (right - left - 40) / n

    def yv(v: float) -> float:
        return bottom - v * (bottom - top)

    out = [
        f'<svg class="fig fig-broom" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(labels["broom_trend_alt"])}">'
    ]
    for v in (0, 0.25, 0.5, 0.75, 1):
        out.append(f'<line class="grid" x1="{left}" y1="{yv(v):.1f}" x2="{right}" y2="{yv(v):.1f}"/>')
        out.append(f'<text class="tick tick-y" x="{left - 6}" y="{yv(v) + 4:.1f}">{int(v * 100)}%</text>')
    out.append(f'<line class="axis" x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}"/>')
    pts = [(xi(i), yv(value(e))) for i, e in enumerate(eds)]
    if len(pts) > 1:
        out.append('<polyline class="line broom-line" points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '"/>')
    if large and len(eds) >= ROLLING:
        means = [
            (xi(i), yv(sum(value(e) for e in eds[i - ROLLING + 1 : i + 1]) / ROLLING))
            for i in range(ROLLING - 1, len(eds))
        ]
        out.append(
            '<polyline class="line line-recall" points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in means) + '"/>'
        )
    for (x, y), e in zip(pts, eds, strict=True):
        out.append(f'<circle class="m-precision" cx="{x:.1f}" cy="{y:.1f}" r="4.5"/>')
        out.append(f'<text class="tick" x="{x:.1f}" y="{bottom + 16}">{esc(e["date"])}</text>')
    if len(eds) == 1:
        x, y = pts[0]
        out.append(f'<text class="point" x="{x + 10:.1f}" y="{y + 4:.1f}">{esc(labels["first_edition"])}</text>')
    out.append("</svg>")
    return "".join(out)


def pile(editions: list[dict[str, object]], labels: dict[str, str]) -> str:
    """The pile: cumulative sweeps minus worries, edition by edition."""
    eds = sorted(editions, key=lambda e: e["date"])
    totals, run = [], 0
    for e in eds:
        swept, total = ratio(e)
        run += swept - (total - swept)
        totals.append(run)
    w, h, left, right, top, bottom = 560, 180, 40, 544, 14, 150
    lo, hi = min(0, *totals), max(1, *totals)
    n = max(len(eds) - 1, 1)

    def xi(i: int) -> float:
        return (left + right) / 2 if len(eds) == 1 else left + 20 + i * (right - left - 40) / n

    def yv(v: float) -> float:
        return bottom - (v - lo) * (bottom - top) / (hi - lo)

    out = [f'<svg class="fig fig-broom" viewBox="0 0 {w} {h + 20}" role="img" aria-label="{esc(labels["pile_alt"])}">']
    out.append(f'<line class="axis" x1="{left}" y1="{yv(0):.1f}" x2="{right}" y2="{yv(0):.1f}"/>')
    out.append(f'<text class="tick tick-y" x="{left - 6}" y="{yv(0) + 4:.1f}">0</text>')
    pts = [(xi(i), yv(t)) for i, t in enumerate(totals)]
    if len(pts) > 1:
        out.append('<polyline class="line broom-line" points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '"/>')
    for (x, y), t, e in zip(pts, totals, eds, strict=True):
        out.append(f'<circle class="m-precision" cx="{x:.1f}" cy="{y:.1f}" r="4.5"/>')
        out.append(f'<text class="point" x="{x + 10:.1f}" y="{y + 4:.1f}">{t:+d}</text>')
        out.append(f'<text class="tick" x="{x:.1f}" y="{h + 14}">{esc(e["date"])}</text>')
    out.append("</svg>")
    return "".join(out)
