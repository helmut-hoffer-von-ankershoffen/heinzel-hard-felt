"""Make every icon of the site from one master, favicon.svg; run after changing it.

Run: uv run --with pillow python tools/make_icons.py   (needs rsvg-convert, e.g. `brew install librsvg`)

favicon.svg is the master: the serif H drawn as one path (`id="mark"`) on a paper tile (`id="tile"`), fitted to the
16 px grid. From it:

- favicon.ico: 16, 32 and 48 px, the master as it is, as plain bitmaps;
- favicon-32.png, favicon-48.png, favicon-96.png, favicon-192.png: opaque, for readers that take only a PNG (link
  previews in messengers such as WhatsApp);
- apple-touch-icon.png and images/icon-180.png (the old address): opaque, the H with safe padding, a stitched edge;
- images/icon-192.png and images/icon-512.png (manifest, purpose any): opaque, stitched edge;
- images/icon-512-maskable.png (manifest, purpose maskable): opaque, the H inside the central safe zone.

The build fails when one of these files is missing, has another size, or the master has a <text> element.
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MASTER = ROOT / "favicon.svg"
ICO_SIZES = (16, 32, 48)
STITCH = (
    '<rect x="{x}" y="{x}" width="{w}" height="{w}" rx="{r}" fill="none" stroke="#1b1d1c" stroke-opacity=".3" '
    'stroke-width=".22" stroke-dasharray=".55 .45"/>'
)


def parts() -> tuple[str, str]:
    """The master's mark path and the tile's paper colour.

    Raises:
        SystemExit: the master is not as described.
    """
    svg = MASTER.read_text(encoding="utf-8")
    mark = re.search(r'<path id="mark"[^>]*/>', svg)
    paper = re.search(r'<rect id="tile"[^>]*fill="(#[0-9a-f]{6})"', svg)
    if not mark or not paper or "<text" in svg:
        msg = 'favicon.svg needs <path id="mark"> and <rect id="tile" fill=...>, and no <text>'
        raise SystemExit(msg)
    return mark.group(0), paper.group(1)


def render(svg: str, size: int) -> Image.Image:
    """An SVG rendered at one size.

    Raises:
        SystemExit: rsvg-convert is not installed.
    """
    rsvg = shutil.which("rsvg-convert")
    if not rsvg:
        msg = "rsvg-convert not found; install librsvg"
        raise SystemExit(msg)
    out = subprocess.run(  # noqa: S603 - a fixed local tool on SVG made here from the repository's master
        [rsvg, "-w", str(size), "-h", str(size)], input=svg.encode(), check=True, capture_output=True
    ).stdout
    return Image.open(io.BytesIO(out)).convert("RGBA")


def opaque(mark: str, paper: str, pad: float, *, stitch: bool) -> str:
    """Paper to the edge, with no transparent corner, for link previews and home screens.

    The H gets `pad` grid units of room on each side; a thin ink keyline at small sizes, a stitched edge at large ones.
    """
    lo, span = -pad, 16 + 2 * pad
    edge = (
        STITCH.format(x=lo + 1, w=span - 2, r=2)
        if stitch
        else f'<rect x="{lo + 0.25}" y="{lo + 0.25}" width="{span - 0.5}" height="{span - 0.5}" fill="none" '
        'stroke="#1b1d1c" stroke-opacity=".35" stroke-width=".5"/>'
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{lo} {lo} {span} {span}">'
        f'<rect x="{lo}" y="{lo}" width="{span}" height="{span}" fill="{paper}"/>{edge}{mark}</svg>'
    )


def png(svg: str, size: int, *names: str) -> None:
    """One opaque PNG, written under each name."""
    image = render(svg, size).convert("RGB")
    for name in names:
        image.save(ROOT / name, optimize=True)


def main() -> None:
    """Write every icon from the master."""
    mark, paper = parts()
    master = MASTER.read_text(encoding="utf-8")
    # The .ico with plain bitmap entries, which every reader of .ico files understands.
    frames = [render(master, s) for s in ICO_SIZES]
    frames[-1].save(
        ROOT / "favicon.ico",
        format="ICO",
        sizes=[(s, s) for s in ICO_SIZES],
        append_images=frames[:-1],
        bitmap_format="bmp",
    )
    small = opaque(mark, paper, 0, stitch=False)
    for size in (32, 48, 96, 192):
        png(small, size, f"favicon-{size}.png")
    png(opaque(mark, paper, 3, stitch=True), 180, "apple-touch-icon.png", "images/icon-180.png")
    for size in (192, 512):
        png(opaque(mark, paper, 2, stitch=True), size, f"images/icon-{size}.png")
    png(opaque(mark, paper, 6, stitch=True), 512, "images/icon-512-maskable.png")


if __name__ == "__main__":
    main()
