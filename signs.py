"""Signs an iPhone would draw as small coloured pictures: iOS shows ↗ as a white arrow on a blue tile unless the sign
for "as text" (U+FE0E) follows it. The build puts it there, in one place, in the words of a page only: never in an
attribute, a script (JSON-LD), the title or a feed."""

from __future__ import annotations

import re

TEXT = "\ufe0e"  # variation selector 15: draw the character before it as text
# Characters with both looks, whose plain form iOS may draw as a picture; one that has its selector already is left alone.
AS_TEXT = re.compile(
    "[\u203c\u2049\u2139\u2194-\u2199\u21a9\u21aa\u25b6\u25c0\u2600\u2601\u260e\u2611\u2660\u2663\u2665\u2666\u267b\u26a0"
    "\u2702\u2708\u2709\u270f\u2712\u2714\u2716\u2764\u27a1\u2b05-\u2b07](?![\ufe0e\ufe0f])"
)
NOT_WORDS = re.compile(r"(<!--.*?-->|<(script|style|title|textarea)\b.*?</\2>|<[^>]*>)", re.DOTALL)


def as_text(page: str) -> str:
    """The page with the sign for "as text" after every such character in its words."""
    out, at = [], 0
    for tag in NOT_WORDS.finditer(page):
        out += [AS_TEXT.sub(rf"\g<0>{TEXT}", page[at : tag.start()]), tag[0]]
        at = tag.end()
    return "".join([*out, AS_TEXT.sub(rf"\g<0>{TEXT}", page[at:])])
