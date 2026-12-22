"""Bring the site's shop in line with the team's product list: data/shop.json and data/shop-media/.

    uv run --with pyyaml==6.0.5 --with pillow==13.0.0 python tools/shop_import.py <products.yaml>

Beside the list lies `delivery.yaml` (VAT and shipping per country). While the shop is open, the public Storefront
token is read from the Keychain item `hard-felt-fourthwall-storefront` if the owner saved one; it is made to be in a
browser. Without it the checkout button uses the direct link.

then build, check, gate and push as for any change. The list is private and may hold anything; only the fields of
data/shop.json's contract (shop.py) leave it. The switch is the list's own `shop.open`: while it is false this empties
the site's shop. While it is true, a product goes out only with `status: public` and a `url`; every other one is left
out and named, as is one of a Short or article the site does not show. What this writes while the shop is open is public for good.

The list: `version: 1`, `shop: {provider, url, open}`, `products:` each with `id`, `product`, `line`, `signer`,
`product_line` (`latent-heinzels` for the band's merch),
`series` and `short` (a Short) or `article` (a post slug), `price: {amount, currency}`, `url`, `variants` (`id`,
`name`, `price`, from `hm shop variants`), `image` (a picture's path, from the list's folder or the repository's
root, or the seller's `photo` or picture address) and `status`. A kind with no published shipping rate to Germany is left out too: its price cannot be stated.
"""

from __future__ import annotations

import argparse
import io
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
SIDE = 1200  # the largest side of a picture on the site: the zoom shows it full screen
PAPER = "#f6f2e8"
PHOTO_HOSTS = (".fourthwall.com", ".fourthwall.dev")
PHOTO_MAX = 20_000_000
TOKEN_ITEM = "hard-felt-fourthwall-storefront"  # Keychain service


def storefront_token() -> str:
    """The shop's public Storefront token from this Mac's Keychain, or nothing. Never printed."""
    if not shutil.which("security"):
        return ""
    found = subprocess.run(  # noqa: S603 - fixed command
        ["security", "find-generic-password", "-s", TOKEN_ITEM, "-w"],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )
    value = found.stdout.strip()
    return value if found.returncode == 0 and value.startswith("ptkn_") else ""


def write(data: dict[str, object]) -> None:
    """data/shop.json."""
    (ROOT / "data" / "shop.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def picture_path(listed: Path, name: str) -> Path:
    """The picture: beside the list, or from the root of the repository that holds it."""
    for base in (listed.parent, *listed.parent.parents):
        if (base / name).is_file():
            return base / name
    raise FileNotFoundError(f"no picture {name}")


def picture_bytes(listed: Path, name: str, opener=urllib.request.urlopen) -> bytes:
    """A product's picture: a file of the list's repository, or the seller's own product photo (https, their hosts)."""
    if not name.startswith("https://"):
        return picture_path(listed, name).read_bytes()
    host = urlsplit(name).hostname or ""
    if not host.endswith(PHOTO_HOSTS):
        raise ValueError(f"picture from a host that is not the seller's: {host}")
    with opener(urllib.request.Request(name, headers={"User-Agent": "hm-shop"}), timeout=60) as answer:  # noqa: S310
        return answer.read(PHOTO_MAX)


def trimmed(picture):  # noqa: ANN001, ANN201
    """A cut-out on paper without the empty room around it: square, a little air. A photograph is left as it is."""
    from PIL import Image, ImageChops  # noqa: PLC0415

    apart = ImageChops.difference(picture, Image.new("RGB", picture.size, PAPER)).convert("L")
    box = apart.point(lambda v: 255 if v > 14 else 0).getbbox()
    w, h = picture.size
    if not box or (box[0] < w * 0.02 and box[2] > w * 0.98):
        return picture
    thing = picture.crop(box)
    side = round(max(thing.size) * 1.12)
    square = Image.new("RGB", (side, side), PAPER)
    square.paste(thing, ((side - thing.width) // 2, (side - thing.height) // 2))
    return square


def keep(data: bytes, path: Path, *, trim: bool = True) -> dict[str, object]:
    """One picture on the site's paper, without the original's metadata, at most ``SIDE`` wide or high."""
    from PIL import Image  # noqa: PLC0415

    with Image.open(io.BytesIO(data)) as original:
        cut = original.convert("RGBA")  # a new picture: the original's metadata stays behind
    picture = Image.new("RGB", cut.size, PAPER)  # a cut-out figure lies on the site's paper, not on black
    picture.paste(cut, mask=cut.getchannel("A"))
    if trim:
        picture = trimmed(picture)
    picture.thumbnail((SIDE, SIDE))
    picture.save(path, quality=80, optimize=True, progressive=True)
    return {"src": path.name, "width": picture.size[0], "height": picture.size[1]}


def small(picture: Path) -> None:
    """The gallery's thumbnail beside a picture, so the strip is there at once and costs next to nothing."""
    from PIL import Image  # noqa: PLC0415

    with Image.open(picture) as shown:
        tile = shown.convert("RGB")
    tile.thumbnail((160, 160))
    tile.save(picture.with_name(f"{picture.stem}-t.jpg"), quality=80, optimize=True)


def preview_card(picture: Path, path: Path) -> dict[str, object]:
    """The picture a shared link shows, 1200 by 630: the product on paper with the H."""
    from PIL import Image  # noqa: PLC0415

    card = Image.new("RGB", (1200, 630), PAPER)
    with Image.open(picture) as shown:
        thing = shown.convert("RGB")
    thing.thumbnail((760, 630))
    card.paste(thing, (1200 - thing.width - 90 if thing.width <= 760 else 380, (630 - thing.height) // 2))
    with Image.open(ROOT / "images" / "icon-512.png") as icon:
        mark = icon.convert("RGBA").resize((150, 150))
    card.paste(mark, (110, 240), mark)
    card.save(path, quality=84, optimize=True, progressive=True)
    return {"src": path.name, "width": 1200, "height": 630}


def casts(folder: Path) -> dict[str, list[str]]:
    """Who each motif shows, from the list's `motifs.yaml`, by motif id: public names as slugs; the band as its members."""
    import yaml  # noqa: PLC0415

    listed = folder / "motifs.yaml"
    if not listed.is_file():
        return {}
    raw = yaml.safe_load(listed.read_text(encoding="utf-8"))
    motifs = raw.get("motifs") if isinstance(raw, dict) else raw
    found = {}
    for motif in motifs or []:
        names = motif.get("shown") or [motif.get("title") if motif.get("kind") == "heinzel" else motif.get("signer")]
        found[str(motif.get("id"))] = [str(n).lower().replace(" ", "-") for n in names if n]
    band = found.get("lh-band", [])
    return {k: list(dict.fromkeys(x for n in v for x in (band if n == "latent-heinzels" else [n]))) for k, v in found.items()}


def published() -> tuple[set[str], set[str]]:
    """The Shorts (`series/n`) and article slugs the site shows: a product of anything else would give a draft away."""
    series = json.loads((ROOT / "data" / "series.json").read_text(encoding="utf-8"))["series"]
    shorts = {f"{s['slug']}/{i['n']}" for s in series for i in s["items"] if i.get("approved") is True}
    articles = {p.stem.split("-", 3)[3] for p in (ROOT / "posts").glob("*.md")}
    return shorts, articles


def main() -> int:
    """Read the list and write the site's copy."""
    import yaml  # noqa: PLC0415

    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("products", type=Path)
    source = parser.parse_args().products.resolve()
    raw = yaml.safe_load(source.read_text(encoding="utf-8"))
    if raw.get("version") != 1:
        sys.stderr.write("the list needs `version: 1`\n")
        return 1
    shop = raw.get("shop") or {}
    media = ROOT / "data" / "shop-media"
    shutil.rmtree(media, ignore_errors=True)
    out, left = [], []
    shorts, articles = published()
    delivery = yaml.safe_load((source.parent / "delivery.yaml").read_text(encoding="utf-8")) if shop.get("open") is True else {}
    if shop.get("open") is True:
        cast = casts(source.parent)
        for p in raw.get("products") or []:
            short = "" if p.get("article") or not p.get("series") else f"{p['series']}/{p.get('short')}"
            unseen = (short and short not in shorts) or (p.get("article") and p["article"] not in articles)
            if p.get("status") != "public" or not p.get("url") or not p.get("image") or not p.get("variants") or unseen or "DE" not in delivery["shipping"].get(p.get("product"), {}):
                left.append(str(p.get("id")))
                continue
            media.mkdir(parents=True, exist_ok=True)
            photos = p.get("photos") or [p.get("photo") or p["image"]]
            shots = [
                keep(picture_bytes(source, str(name)), media / f"{p['id']}{f'-{n}' if n > 1 else ''}.jpg")
                for n, name in enumerate(photos, 1)
            ]
            if p.get("flat"):  # the flat design, for words that run round a mug
                shots.insert(1, keep(picture_bytes(source, str(p["flat"])), media / f"{p['id']}-flat.jpg", trim=False) | {"flat": True})  # second: it shows words and picture together
            item = {k: p[k] for k in ("id", "product", "url")}
            if p.get("title"):
                item["title"] = p["title"]
            if p.get("product_line", "hard-felt") != "hard-felt":
                item["product_line"] = p["product_line"]
            item["variants"] = [{k: v[k] for k in ("id", "name", "price")} for v in p["variants"]]
            if p.get("article"):
                item["article"] = p["article"]
            elif short:
                item["short"] = short
            if p.get("line"):
                item |= {"line": p["line"], "signer": p["signer"]}
            item["image"] = shots[0]
            if shots[1:]:
                item["gallery"] = shots[1:]
                for shot in shots:
                    small(media / str(shot["src"]))
            item["og"] = preview_card(media / str(shots[0]["src"]), media / f"{p['id']}-og.jpg")
            if who := cast.get(str(p.get("motif"))):
                item["heinzels"] = who
            if p.get("tags"):
                item["tags"] = [str(x) for x in p["tags"]]
            out.append(item)
    if not out:
        write({"version": 1, "open": False, "products": []})
        why = "nothing public with a url and variants" if shop.get("open") is True else "shop.open is false"
        sys.stdout.write(f"shop shut ({why}): no product, no picture\n")
        return 0
    provider = str(shop["provider"])
    data = {"version": 1, "open": True, "provider": provider.capitalize() if provider.islower() else provider,
            "url": shop["url"]}
    if token := storefront_token():
        data["token"] = token
    data |= {"currency": delivery["currency"], "usd_per_eur": delivery["usd_per_eur"],
             "countries": delivery["countries"], "shipping": delivery["shipping"], "products": out}
    safety = source.parent / "safety.yaml"  # what the seller states about maker and safety, in its words
    if safety.is_file():
        stated = yaml.safe_load(safety.read_text(encoding="utf-8"))
        data["safety"] = {"maker": stated["maker"], "notes": stated["notes"]}
    write(data)
    sys.stdout.write(f"shop open: {len(out)} products; left out: {', '.join(left) or 'none'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
