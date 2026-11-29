"""Make the site's icon files from the two sources the pages already use; run once when a source changes.

Run: uv run --with pillow python tools/make_icons.py   (needs rsvg-convert, e.g. `brew install librsvg`)

- favicon.ico (16, 32 and 48 px) from favicon.svg, the letter H on paper; browsers that ask for /favicon.ico get it.
- images/icon-192.png and images/icon-512.png from images/cover-600.jpg, the felt cover that is also the
  apple-touch icon; site.webmanifest lists them. The build fails when one of these files is missing.
"""

from __future__ import annotations

import io
import shutil
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ICO_SIZES = (16, 32, 48)
PNG_SIZES = (192, 512)


def svg_png(size: int) -> Image.Image:
    """favicon.svg rendered at one size.

    Raises:
        SystemExit: rsvg-convert is not installed.
    """
    rsvg = shutil.which("rsvg-convert")
    if not rsvg:
        msg = "rsvg-convert not found; install librsvg"
        raise SystemExit(msg)
    out = subprocess.run(  # noqa: S603 - a fixed local tool on a file of this repository
        [rsvg, "-w", str(size), "-h", str(size), str(ROOT / "favicon.svg")],
        check=True,
        capture_output=True,
    ).stdout
    return Image.open(io.BytesIO(out)).convert("RGBA")


def main() -> None:
    """Write favicon.ico and the two manifest icons."""
    frames = [svg_png(s) for s in ICO_SIZES]
    frames[-1].save(ROOT / "favicon.ico", format="ICO", sizes=[(s, s) for s in ICO_SIZES], append_images=frames[:-1])
    cover = Image.open(ROOT / "images" / "cover-600.jpg").convert("RGB")
    for size in PNG_SIZES:
        cover.resize((size, size), Image.Resampling.LANCZOS).save(ROOT / "images" / f"icon-{size}.png", optimize=True)


if __name__ == "__main__":
    main()
