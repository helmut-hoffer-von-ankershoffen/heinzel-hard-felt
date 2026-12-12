"""Date labels under the charts: the short form per language, and which of them fit without touching.

The charts are SVG scaled as a whole, so labels that are apart in viewBox units are apart at every window width.
The choice is made on the widest of the four languages' forms, so all four editions show the same dates.
"""

from datetime import date

SHORT_MONTHS = {
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec",
    "de": "Jan. Feb. März Apr. Mai Juni Juli Aug. Sep. Okt. Nov. Dez.",
    "fr": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.",
}
FONT = 12  # the largest tick size in style.css (.fig text)
GAP = 8  # the least room between two labels, in viewBox units


def short_day(d: date, lang: str, *, year: bool = False) -> str:
    """6 Dec 2026, 6. Dez. 2026, 6 déc. 2026, 2026年12月6日; without the year: 6 Dec, 12月6日."""
    if lang == "zh":
        return f"{d.year}年{d.month}月{d.day}日" if year else f"{d.month}月{d.day}日"
    dot = "." if lang == "de" else ""
    month = SHORT_MONTHS[lang].split()[d.month - 1]
    return f"{d.day}{dot} {month}" + (f" {d.year}" if year else "")


def width(text: str) -> float:
    """A generous estimate of a label's width: a CJK glyph is one em, anything else 0.62 em."""
    return sum(FONT if ord(c) > 0x2E7F else 0.62 * FONT for c in text)


def shown(xs: list[float], days: list[str], suffixes: list[str] | None = None, *, end: float | None = None) -> set[int]:
    """The indices of the ISO dates to print under the positions xs: always the first and the last, between them
    every one that keeps its distance. With `end`, the last label is right-aligned there instead of centred."""
    if not xs:
        return set()
    suffixes = suffixes or [""] * len(xs)
    spans = []
    for x, day, suffix in zip(xs, days, suffixes, strict=True):
        half = max(width(short_day(date.fromisoformat(day), lang) + suffix) for lang in (*SHORT_MONTHS, "zh")) / 2
        spans.append((x - half, x + half))
    last = len(xs) - 1
    if end is not None and last:
        spans[last] = (end - (spans[last][1] - spans[last][0]), end)
    keep, edge = {0, last}, spans[0][1]
    for i in range(1, last):
        if spans[i][0] >= edge + GAP and spans[i][1] + GAP <= spans[last][0]:
            keep.add(i)
            edge = spans[i][1]
    return keep
