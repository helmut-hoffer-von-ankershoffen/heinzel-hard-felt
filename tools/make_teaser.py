"""The header's shop still life, images/shop-teaser.webp: a tote, a T-shirt and a mug cut out of the shop's own pictures.

The pictures of data/shop-media/ stand on one flat paper colour, so what connects to the edges in that colour is
cleared. Run it again when the pictures shown should change:  uv run --with pillow==13.0.0 python tools/make_teaser.py
"""

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
MEDIA = ROOT / "data" / "shop-media"
KEY = (255, 0, 255)


def cut(name: str, height: int, *holes: tuple[float, float]) -> Image.Image:
    """One product without its backdrop, cropped to itself, at this height."""
    flat = Image.open(MEDIA / name).convert("RGB")
    keyed = flat.copy()
    w, h = keyed.size
    for corner in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), *((round(x * w), round(y * h)) for x, y in holes)):
        if keyed.getpixel(corner) != KEY:
            ImageDraw.floodfill(keyed, corner, KEY, thresh=9)
    mask = ImageChops.difference(keyed, Image.new("RGB", keyed.size, KEY)).convert("L").point(lambda v: 255 if v else 0)
    mask = mask.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
    out = flat.convert("RGBA")
    out.putalpha(mask)
    out = out.crop(mask.getbbox())
    return out.resize((round(out.width * height / out.height), height), Image.LANCZOS)


def main() -> None:
    tote, tee, mug = cut("tote-heinzel-occam.jpg", 250, (0.5, 0.28)), cut("tee-pip-asks-1.jpg", 200), cut("mug-pip-asks-1.jpg", 120)
    canvas = Image.new("RGBA", (420, 260))
    canvas.alpha_composite(tee, (175, 260 - tee.height - 14))
    canvas.alpha_composite(tote, (4, 6))
    canvas.alpha_composite(mug, (420 - mug.width - 6, 260 - mug.height - 4))
    canvas = canvas.crop(canvas.getbbox())
    canvas.save(ROOT / "images" / "shop-teaser.webp", quality=86, method=6)
    print(canvas.size, (ROOT / "images" / "shop-teaser.webp").stat().st_size, "bytes")


if __name__ == "__main__":
    main()
