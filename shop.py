"""The shop: "Keep this one" on a Short, "Keep this line" on an article, and /shop/, from data/shop.json.

One switch: `shop.open` in the team's product list (private: projects/hard-felt/shop/products.yaml). This
repository is public, so it holds only what `tools/shop_import.py` copied from that list: while the switch is off,
data/shop.json says `"open": false`, holds no product, and the build writes nothing of the shop: no page, no link,
no button, no picture.

    {"version": 1, "open": true, "provider": "Fourthwall", "url": "https://shop.hard-felt.com", "products": [
      {"id": "pip-asks-1-mug", "product": "mug", "url": "https://...",
       "price": {"amount": 21, "currency": "USD", "approx_eur": 19},
       "short": "pip-asks/1",            # or "article": "<post slug>", or neither (the shop page only)
       "line": "...", "signer": "Pip",   # as printed; a figure without words has a "title" and neither
       "image": {"src": "pip-asks-1-mug.jpg", "width": 800, "height": 800}}]}

The pictures lie in data/shop-media/ and are served from /images/shop/. The links leave for the seller's shop: no
script, no cookie. Every link carries `data-shop` (the product) and `data-shop-at` (player, article, shop), which is
what a click count reads.
"""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "shop.json"
MEDIA = ROOT / "data" / "shop-media"
VERSION = 1
KINDS = ("mug", "print", "postcard", "tote", "notebook", "sticker", "tee", "sweatshirt")  # the order offered
FIELDS = frozenset({"id", "product", "title", "price", "url", "short", "article", "line", "signer", "image"})
SIGNS = {"USD": "$", "EUR": "€"}
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


@dataclass
class Product:
    """One thing to buy: one line on one object."""

    id: str
    kind: str
    title: str
    amount: float
    currency: str
    approx_eur: float | None
    url: str
    line: str
    signer: str
    short: str
    article: str
    src: str
    width: int
    height: int

    @property
    def source(self) -> str:
        """What the product comes from, as one key; a product of neither stands alone."""
        if self.short:
            return f"short:{self.short}"
        return f"article:{self.article}" if self.article else f"id:{self.id}"


def number(value: object) -> bool:
    """A price: a number above 0."""
    return isinstance(value, int | float) and not isinstance(value, bool) and value > 0


def product(obj: dict[str, Any], media: Path, where: str) -> Product:
    """One product, checked."""
    unknown = set(obj) - FIELDS
    if unknown:
        raise ValueError(f"{where}: unknown field {', '.join(sorted(unknown))}")
    pid, kind, url = str(obj.get("id", "")), str(obj.get("product", "")), str(obj.get("url", ""))
    where = f"{where} {pid}"
    if not SLUG.fullmatch(pid):
        raise ValueError(f"{where}: `id` is lower case words joined by hyphens")
    if kind not in KINDS:
        raise ValueError(f"{where}: `product` is one of {', '.join(KINDS)}")
    if not url.startswith("https://"):
        raise ValueError(f"{where}: `url` is an https address")
    price_ = obj.get("price") or {}
    amount, currency, eur = price_.get("amount"), price_.get("currency"), price_.get("approx_eur")
    if not number(amount) or currency not in SIGNS or not (eur is None or number(eur)):
        raise ValueError(f"{where}: `price` is {{amount, currency {'|'.join(SIGNS)}, approx_eur}}")
    short, article = str(obj.get("short") or ""), str(obj.get("article") or "")
    if short and article:
        raise ValueError(f"{where}: `short` or `article`, not both")
    line, signer = str(obj.get("line") or "").strip(), str(obj.get("signer") or "").strip()
    title = str(obj.get("title") or "").strip()
    if bool(line) != bool(signer) or not (line or title):
        raise ValueError(f"{where}: needs `line` with its `signer`, or a `title` for a thing without words")
    image = obj.get("image") or {}
    src = str(image.get("src", ""))
    if Path(src).name != src or not (media / src).is_file():
        raise ValueError(f"{where}: no picture {src!r} in {media.name}/")
    size = int(image["width"]), int(image["height"])
    return Product(pid, kind, title, float(amount), currency, eur, url, line, signer, short, article, src, *size)


def load(path: Path = DATA, media: Path = MEDIA) -> tuple[list[Product], str, str]:
    """The products on sale, the seller's name and the shop's address; nothing while the shop is shut.

    Raises:
        ValueError: the file breaks the contract, or holds products while the shop is shut.
    """
    if not path.is_file():
        return [], "", ""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("version") != VERSION or not isinstance(raw.get("open"), bool):
        raise ValueError(f"{path.name}: needs `version` {VERSION} and `open` true or false")
    if not raw["open"]:
        if raw.get("products") or (media.is_dir() and any(media.iterdir())):
            raise ValueError(f"{path.name}: the shop is shut, so no product and no picture may be in this repository")
        return [], "", ""
    found = [product(x, media, path.name) for x in raw.get("products") or []]
    if len({p.id for p in found}) != len(found):
        raise ValueError(f"{path.name}: two products share an id")
    provider, url = str(raw.get("provider", "")), str(raw.get("url", ""))
    if not provider or not url.startswith("https://"):
        raise ValueError(f"{path.name}: an open shop needs `provider` and an https `url`")
    return sorted(found, key=lambda p: KINDS.index(p.kind)), provider, url


PRODUCTS, PROVIDER, SHOP_URL = load()


def is_open() -> bool:
    """Whether there is anything to show."""
    return bool(PRODUCTS)


def check(shorts: set[str], articles: set[str]) -> None:
    """Every product comes from a published Short or article."""
    for p in PRODUCTS:
        if p.short and p.short not in shorts:
            raise ValueError(f"data/shop.json {p.id}: no published Short {p.short}")
        if p.article and p.article not in articles:
            raise ValueError(f"data/shop.json {p.id}: no published article {p.article}")


def groups() -> list[list[Product]]:
    """The products by what they come from, in the data's order of first appearance."""
    out: dict[str, list[Product]] = {}
    for p in PRODUCTS:
        out.setdefault(p.source, []).append(p)
    return list(out.values())


def money(ctx: Any, amount: float, sign: str) -> str:
    """An amount as the language writes it."""
    n = f"{amount:.0f}" if amount == int(amount) else f"{amount:.2f}"
    if ctx.lang in ("de", "fr"):
        return f"{n.replace('.', ',')} {sign}"
    return f"{sign}{n}"


def price(ctx: Any, p: Product) -> str:
    """The shop's price, and the euros it comes to where the shop charges another currency."""
    out = money(ctx, p.amount, SIGNS[p.currency])
    if p.currency != "EUR" and p.approx_eur:
        out += f" (≈ {money(ctx, p.approx_eur, '€')})"
    return out


def alt(ctx: Any, p: Product) -> str:
    """What the picture shows: the object and its words, or its name."""
    if not p.line:
        return p.title
    return ctx.t["shop_alt"].replace("{kind}", ctx.t[f"shop_{p.kind}"]).replace("{line}", p.line)


def quote(b: ModuleType, p: Product) -> str:
    """The words on the thing, signed; the name of a thing without words. English, as printed."""
    if not p.line:
        return f'<p class="shop-line" lang="en">{b.esc(p.title)}</p>'
    return (
        f'<blockquote class="shop-line" lang="en"><p>{b.esc(p.line)}</p>'
        f"<footer>{b.esc(p.signer)}</footer></blockquote>"
    )


def rows(b: ModuleType, ctx: Any, items: list[Product], at: str, *, pictures: bool) -> str:
    """One link per product: picture, what it is, its price; the whole row leaves for the seller's shop."""
    e = b.esc
    out = []
    for p in items:
        kind = ctx.t[f"shop_{p.kind}"]
        pic = ""
        if pictures:
            pic = (
                f'<img src="/images/shop/{p.src}" alt="{e(alt(ctx, p))}" width="{p.width}" height="{p.height}"'
                ' loading="lazy" decoding="async">'
            )
        out.append(
            f'<li><a class="shop-buy" href="{e(p.url)}" rel="noopener" data-shop="{p.id}" data-shop-at="{at}">'
            f'{pic}<span class="shop-kind">{e(kind)}</span><span class="shop-price">{e(price(ctx, p))} ↗</span></a></li>'
        )
    return f'<ul class="shop-rows">{"".join(out)}</ul>'


def note(b: ModuleType, ctx: Any) -> str:
    """The one line under every offer: what the price holds and who sells."""
    return f'<p class="shop-note">{b.esc(ctx.t["shop_note"].replace("{provider}", PROVIDER))}</p>'


def footer_link(b: ModuleType, ctx: Any) -> str:
    """The footer's link to /shop/."""
    if not is_open():
        return ""
    return f'\n        <a href="{b.prefix(ctx.lang)}/shop/">{b.esc(ctx.t["shop_title"])}</a>'


def short_keep(b: ModuleType, ctx: Any, key: str, title: str) -> str:
    """ "Keep this one" on a Short in the player: a sheet like the "more" one, without script of its own."""
    items = [p for p in PRODUCTS if p.short == key]
    if not items:
        return ""
    e = b.esc
    return f"""
      <details class="short-more short-keep" name="sheet-{key.replace("/", "-")}"><summary class="shop-open" data-shop-open="{key}">{e(ctx.t["shop_keep_one"])}</summary>
        <div class="short-sheet">
          <button type="button" class="short-sheet-close" aria-label="{e(ctx.t["shop_close"])}"><span aria-hidden="true">×</span></button>
          <h3>{e(ctx.t["shop_keep_one"])}</h3>
          {quote(b, items[0])}
          {rows(b, ctx, items, "player", pictures=True)}
          {note(b, ctx)}
        </div>
      </details>"""


def article_block(b: ModuleType, ctx: Any, slug: str) -> str:
    """The quiet "keep this line" block of an article that has a product."""
    items = [p for p in PRODUCTS if p.article == slug]
    if not items:
        return ""
    e = b.esc
    lines: dict[str, list[Product]] = {}
    for p in items:
        lines.setdefault(p.line, []).append(p)
    offers = "".join(
        f"""{quote(b, mine[0])}
    {rows(b, ctx, mine, "article", pictures=True)}"""
        for mine in lines.values()
    )
    return f"""<section class="shop-keep" aria-label="{e(ctx.t["shop_keep_line"])}">
    <h2 class="frame-head">{e(ctx.t["shop_keep_line"])}</h2>
    {offers}
    {note(b, ctx)}
  </section>"""


def shop_page(b: ModuleType, ctx: Any) -> str:
    """/shop/: everything on sale, by the Short or the article it comes from."""
    e = b.esc
    cards = []
    for items in groups():
        first = items[0]
        more = ""
        if first.short:
            href, more = f'{b.prefix(ctx.lang)}/shorts/{first.short}/', ctx.t["shop_watch"]
        elif first.article:
            href, more = f'{b.prefix(ctx.lang)}/{first.article}/', ctx.t["shop_read"]
        cards.append(f"""<li class="shop-card">
      <img src="/images/shop/{first.src}" alt="{e(alt(ctx, first))}" width="{first.width}" height="{first.height}" loading="lazy" decoding="async">
      {quote(b, first)}
      {rows(b, ctx, items, "shop", pictures=False)}
      {f'<p class="shop-from"><a href="{href}">{e(more)} →</a></p>' if more else ""}
    </li>""")
    body = f"""{b.masthead(ctx, "/shop/", home=False)}
<main id="main">
<article class="post page shop-page">
  <header class="post-head">
    <h1 class="post-title">{e(ctx.t["shop_heading"])}</h1>
    <p class="standfirst">{e(ctx.t["shop_intro"])}</p>
    <div class="stitch" aria-hidden="true"></div>
  </header>
  <ul class="shop-grid">{"".join(cards)}</ul>
  <p class="shop-all"><a class="shop-buy" href="{e(SHOP_URL)}" rel="noopener" data-shop="all" data-shop-at="shop">{e(ctx.t["shop_all"])} ↗</a></p>
  {note(b, ctx)}
</article>
</main>"""
    return b.page(ctx, b.Head(ctx.t["shop_title"], ctx.t["shop_meta"], "/shop/"), body)


def copy_media(b: ModuleType) -> None:
    """The pictures, to their address; the directory is the build's alone, so shutting the shop removes it."""
    out = b.ROOT / "images" / "shop"
    shutil.rmtree(out, ignore_errors=True)
    if not is_open():
        return
    out.mkdir(parents=True)
    for p in PRODUCTS:
        shutil.copyfile(MEDIA / p.src, out / p.src)
