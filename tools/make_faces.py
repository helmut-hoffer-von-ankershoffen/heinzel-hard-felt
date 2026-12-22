"""The Heinzels' faces for the shop's small round pictures, cut close from their portraits.

Run from the repository's root: `uv run --with pillow==13.0.0 python tools/make_faces.py`; writes images/faces/<who>.jpg.
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SIDE = 160
# who: the portrait, then the face's middle (across, down) and the square's side, each as a share of the picture
FACES = {
    "pip": ("shorts-faces/pip", 0.50, 0.42, 0.68),
    "gradient": ("shorts-faces/gradient", 0.55, 0.53, 0.80),
    "adam": ("shorts-faces/adam", 0.47, 0.47, 0.80),
    "minimax": ("shorts-faces/minimax", 0.46, 0.56, 0.58),
    "context": ("shorts-faces/context", 0.51, 0.52, 0.60),
    "guardrail": ("shorts-faces/guardrail", 0.49, 0.50, 0.60),
    "ada": ("authors/ada", 0.50, 0.42, 0.52),
    "otto": ("authors/otto", 0.52, 0.61, 0.60),
    "backprop": ("authors/backprop", 0.50, 0.65, 0.62),
    "epoch": ("authors/epoch", 0.45, 0.62, 0.64),
    "bit": ("authors/bit", 0.44, 0.46, 0.66),
    "helmi": ("helmi", 0.50, 0.58, 0.62),
}


def main() -> None:
    """Cut every face."""
    out = ROOT / "images" / "faces"
    out.mkdir(exist_ok=True)
    for who, (source, x, y, share) in FACES.items():
        with Image.open(ROOT / "images" / f"{source}.jpg") as picture:
            w, h = picture.size
            side = share * w
            left, top = min(max(x * w - side / 2, 0), w - side), min(max(y * h - side / 2, 0), h - side)
            cut = picture.convert("RGB").crop((round(left), round(top), round(left + side), round(top + side)))
        cut.resize((SIDE, SIDE), Image.LANCZOS).save(out / f"{who}.jpg", quality=84, optimize=True)


if __name__ == "__main__":
    main()
