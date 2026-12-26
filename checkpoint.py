"""Checkpoint, the timeline's keeper, drawn small: a round felt Heinzelmännchen the size of a large dot on the timeline's line.

The felt portrait (images/authors/checkpoint.jpg) is for the team and the bio page; this drawing is the same being at
dot size, so the dashed line of the timeline reads as a row of saved states with their keeper at its head. Parts, back
to front: two feet, the round wool body with a soft highlight, the ledger held in two mitten hands, the beard, the
pointed hat tipped to one side, two closed eyes. The colours are the portrait's (grey-blue wool, ink-blue hat, white
beard, a brown ledger) and stay the same in light and dark; a thin dark edge keeps the figure clear on both papers.
The only motion is a slow breath (style.css, `.cp-breath`), off under prefers-reduced-motion.
"""

from __future__ import annotations

import html

FIGURE = (
    '<ellipse class="cp-foot" cx="14" cy="41.4" rx="4.8" ry="2.5"/>'
    '<ellipse class="cp-foot" cx="26" cy="41.4" rx="4.8" ry="2.5"/>'
    '<g class="cp-breath">'
    '<circle class="cp-body" cx="20" cy="26.5" r="14"/>'
    '<ellipse class="cp-shine" cx="14" cy="21" rx="5" ry="4"/>'
    '<circle class="cp-stitch" cx="20" cy="26.5" r="12.1"/>'
    '<rect class="cp-ledger" x="10.6" y="32.4" width="18.8" height="7.6" rx="1.2"/>'
    '<path class="cp-pages" d="M11.8 32.9h7.7v6h-7.7zM20.5 32.9h7.7v6h-7.7z"/>'
    '<circle class="cp-hand" cx="11.4" cy="34.4" r="2.8"/>'
    '<circle class="cp-hand" cx="28.6" cy="34.4" r="2.8"/>'
    '<path class="cp-beard" d="M14.4 27.4q2.9-1.7 5.6 0.3q2.7-2 5.6-0.3q-0.6 1.7-2.1 2.3q-0.5 3.5-3.5 4.7'
    'q-3-1.2-3.5-4.7q-1.5-0.6-2.1-2.3z"/>'
    '<path class="cp-eye" d="M13.2 23.6q2.4 1.9 4.8 0M22 23.6q2.4 1.9 4.8 0"/>'
    '<path class="cp-hat" d="M6.6 16.8Q20 11.2 33.4 16.8L30.6 0.9Q24.8 5.4 6.6 16.8z"/>'
    '<path class="cp-brim" d="M6.2 17Q20 12.6 33.8 17Q20 20.2 6.2 17z"/>'
    "</g>"
)


def figure(alt: str, href: str, size: int = 34, css: str = "") -> str:
    """The small Checkpoint as a link to the bio page, with its text alternative."""
    a = html.escape(alt, quote=True)
    height = round(size * 44 / 40)
    classes = f"cp-link {css}".strip()
    return (
        f'<a class="{classes}" href="{href}" title="{a}">'
        f'<svg class="cp" viewBox="0 0 40 44" width="{size}" height="{height}" role="img" aria-label="{a}">'
        f"<title>{a}</title>{FIGURE}</svg></a>"
    )
