"""Make every icon of the site from its two masters; run after changing either.

Run: uv run --with pillow==13.0.0 python tools/make_icons.py   (needs rsvg-convert, e.g. `brew install librsvg`)

Two masters, the same H in two weights, each the H as one path (`id="mark"`) on a paper tile (`id="tile"`):

- favicon.svg, the elegant H (thin crossbar, bracketed hairline serifs, gently waisted stems), on a 64-unit grid: the
  SVG favicon itself, favicon-96.png, favicon-192.png, apple-touch-icon.png and images/icon-180.png (opaque, the H
  with safe padding), images/icon-192.png and icon-512.png (manifest, purpose any, a stitched edge) and
  images/icon-512-maskable.png (manifest, purpose maskable, the H inside the central safe zone);
- favicon-small.svg, the sturdy H fitted to the 16 px grid: favicon.ico (16, 32, 48, plain bitmaps), favicon-32.png
  and favicon-48.png. 48 is the size a messenger such as WhatsApp takes and shows at about 20 px, where the thin H
  fades, so it stays sturdy.

SIZES below says which master feeds which file; the build reads the same table and fails when a file is missing,
has another size, or a master has a <text> element.
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ELEGANT, STURDY = ROOT / "favicon.svg", ROOT / "favicon-small.svg"
INK = "#1b1d1c"


def parts(master: Path) -> tuple[str, str, float]:
    """A master's mark path, its tile's paper colour and its grid size.

    Raises:
        SystemExit: the master is not as described.
    """
    svg = master.read_text(encoding="utf-8")
    mark = re.search(r'<path id="mark"[^>]*/>', svg)
    paper = re.search(r'<rect id="tile"[^>]*fill="(#[0-9a-f]{6})"', svg)
    box = re.search(r'viewBox="0 0 ([\d.]+) [\d.]+"', svg)
    if not mark or not paper or not box or "<text" in svg:
        msg = f'{master.name} needs a viewBox, <path id="mark"> and <rect id="tile" fill=...>, and no <text>'
        raise SystemExit(msg)
    return mark.group(0), paper.group(1), float(box.group(1))


def render(svg: str, size: int) -> Image.Image:
    """An SVG rendered at one size.

    Raises:
        SystemExit: rsvg-convert is not installed.
    """
    rsvg = shutil.which("rsvg-convert")
    if not rsvg:
        msg = "rsvg-convert not found; install librsvg"
        raise SystemExit(msg)
    out = subprocess.run(  # noqa: S603 - a fixed local tool on SVG made here from the repository's masters
        [rsvg, "-w", str(size), "-h", str(size)], input=svg.encode(), check=True, capture_output=True
    ).stdout
    return Image.open(io.BytesIO(out)).convert("RGBA")


def opaque(master: Path, pad: float, *, stitch: bool) -> str:
    """Paper to the edge, with no transparent corner, for link previews and home screens.

    The H gets `pad` (a share of the grid) of room on each side; a thin ink keyline, or a stitched edge.
    """
    mark, paper, grid = parts(master)
    lo, span = -pad * grid, grid * (1 + 2 * pad)
    unit, line = span / 16, span / 48  # the keyline: one pixel at 48 px, two at 96
    if stitch:
        edge = (
            f'<rect x="{lo + unit}" y="{lo + unit}" width="{span - 2 * unit}" height="{span - 2 * unit}" '
            f'rx="{2 * unit}" fill="none" stroke="{INK}" stroke-opacity=".3" stroke-width="{0.16 * unit}" '
            f'stroke-dasharray="{0.55 * unit} {0.45 * unit}"/>'
        )
    else:
        edge = (
            f'<rect x="{lo + line / 2}" y="{lo + line / 2}" width="{span - line}" height="{span - line}" '
            f'fill="none" stroke="{INK}" stroke-opacity=".35" stroke-width="{line}"/>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{lo} {lo} {span} {span}">'
        f'<rect x="{lo}" y="{lo}" width="{span}" height="{span}" fill="{paper}"/>{edge}{mark}</svg>'
    )


# Each file: its master, its size, the room around the H (a share of the grid), and whether the edge is stitched.
SIZES = {
    "favicon-32.png": (STURDY, 32, 0, False),
    "favicon-48.png": (STURDY, 48, 0, False),
    "favicon-96.png": (ELEGANT, 96, 0, False),
    "favicon-192.png": (ELEGANT, 192, 0, False),
    "apple-touch-icon.png": (ELEGANT, 180, 0.15, True),
    "images/icon-180.png": (ELEGANT, 180, 0.15, True),
    "images/icon-192.png": (ELEGANT, 192, 0.1, True),
    "images/icon-512.png": (ELEGANT, 512, 0.1, True),
    "images/icon-512-maskable.png": (ELEGANT, 512, 0.3, True),
}
ICO_SIZES = (16, 32, 48)


def main() -> None:
    """Write every icon from its master."""
    for master in (ELEGANT, STURDY):
        parts(master)
    frames = [render(STURDY.read_text(encoding="utf-8"), s) for s in ICO_SIZES]
    frames[-1].save(
        ROOT / "favicon.ico",
        format="ICO",
        sizes=[(s, s) for s in ICO_SIZES],
        append_images=frames[:-1],
        bitmap_format="bmp",
    )
    for name, (master, size, pad, stitch) in SIZES.items():
        render(opaque(master, pad, stitch=stitch), size).convert("RGB").save(ROOT / name, optimize=True)


if __name__ == "__main__":
    main()
