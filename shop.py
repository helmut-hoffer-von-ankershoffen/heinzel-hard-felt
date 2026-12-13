"""The shop: our own storefront on this site, from data/shop.json; Fourthwall's hosted checkout takes the order.

Pages: /shop/ (everything), /shop/<product>/ (one thing, its sizes), /shop/cart/ (the basket, in the browser's own
storage), plus "Buy or gift this" on a Short and on an article. shop.js keeps the basket and hands it
to the checkout: with a public Storefront token it makes a Fourthwall cart through the Storefront API
(https://docs.fourthwall.com/storefront/) at the press of the button, without one (or when that fails) it uses the
direct link /cart/checkout?products=<variant>:<n>. Nothing goes to Fourthwall before that press. No other script.

One switch: `shop.open` in the team's product list (private: projects/hard-felt/shop/products.yaml). This
repository is public, so it holds only what `tools/shop_import.py` copied from that list: while the switch is off,
data/shop.json says `"open": false`, holds no product, and the build writes nothing of the shop: no page, no link,
no button, no picture, no privacy paragraph.

    {"version": 1, "open": true, "provider": "Fourthwall", "url": "https://shop.hard-felt.com",
     "token": "ptkn_...",              # optional: the shop's public Storefront token, made to be in a browser
     "currency": "USD", "usd_per_eur": 1.082,
     "countries": {"DE": 19, "CH": null},   # standard VAT in percent; null: tax is added at checkout only
     "shipping": {"mug": {"DE": 5.39}},     # one item, before tax, in `currency`
     "products": [
      {"id": "pip-asks-1-mug", "product": "mug", "url": "https://...",
       "variants": [{"id": "<uuid>", "name": "11oz", "price": 17.0}],   # net prices, before tax
       "short": "pip-asks/1",            # or "article": "<post slug>", or neither (the shop page only)
       "line": "...", "signer": "Pip",   # as printed; a figure without words has a "title" and neither
       "product_line": "latent-heinzels", # the band's merch; left out, it is "hard-felt"
       "image": {"src": "pip-asks-1-mug.jpg", "width": 800, "height": 800}}]}

The pictures lie in data/shop-media/ and are served from /images/shop/. Every link to a product carries `data-shop`
(the product) and `data-shop-at` (player, article, shop), which is what a click count reads.

German visitors see total prices: VAT of the delivery country included (Germany by default) and shipping stated.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.parse import quote as urlquote
from types import ModuleType
from typing import Any

import seo

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "shop.json"
MEDIA = ROOT / "data" / "shop-media"
VERSION = 1
KINDS = ("mug", "print", "postcard", "tote", "notebook", "sticker", "tee", "sweatshirt")  # the order offered
# The order shown: galleries and rows of cards take the kinds in turn, so no kind comes in a block.
ROTATION = ("tote", "mug", "sticker", "tee", "print", "postcard", "sweatshirt", "notebook")
FIELDS = frozenset({"id", "product", "title", "url", "variants", "short", "article", "line", "signer", "image", "product_line", "gallery", "og", "heinzels", "tags"})
# The shop's product lines, in the order shown; names, the same in every language. The band's page links to its own.
LINES = {"hard-felt": "Hard Felt", "latent-heinzels": "Latent Heinzels"}
API = "https://storefront-api.fourthwall.com"
HOME_COUNTRY = "DE"  # the price the static page states; shop.js offers the others
TOKEN = re.compile(r"ptkn_[A-Za-z0-9_-]+")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# The checkout runs in euros. The data holds the seller's US dollar prices before tax; `usd_per_eur` is the seller's
# own rate, so the euros here are the checkout's.
CHECKOUT = "EUR"
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
ICON_GIFT = (
    '<svg class="shop-gift" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 11v9h14v-9M3 7h18v4H3zM12 7v13'
    'M12 7C9 7 7.500 6 7.500 4.800 7.500 3.800 8.300 3 9.300 3 11 3 12 5.500 12 7c0-1.500 1-4 2.700-4 1 0 1.800.8 1.800 1.800'
    'C16.500 6 15 7 12 7"/></svg>'
)


@dataclass
class Variant:
    """One size or colour, with its price before tax."""

    id: str
    name: str
    price: float


@dataclass
class Product:
    """One thing to buy: one line on one object."""

    id: str
    kind: str
    title: str
    url: str
    variants: list[Variant]
    line: str
    signer: str
    short: str
    article: str
    src: str
    width: int
    height: int
    product_line: str = "hard-felt"
    gallery: list[dict[str, Any]] = field(default_factory=list)  # further pictures: src, width, height, flat
    og: str = ""  # the 1200 by 630 picture a shared link shows
    heinzels: list[str] = field(default_factory=list)  # who it shows, as slugs
    tags: list[str] = field(default_factory=list)

    @property
    def amount(self) -> float:
        """The cheapest variant's price before tax."""
        return min(v.price for v in self.variants)

    @property
    def name(self) -> str:
        """The short name that tells it apart from another of its kind: the title without its "(mug)"."""
        return re.sub(r"\s*\([^)]*\)$", "", self.title) or self.line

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
    if not SLUG.fullmatch(pid) or pid in ("cart", "api"):
        raise ValueError(f"{where}: `id` is lower case words joined by hyphens, and not `cart` or `api`")
    if kind not in KINDS:
        raise ValueError(f"{where}: `product` is one of {', '.join(KINDS)}")
    if not url.startswith("https://"):
        raise ValueError(f"{where}: `url` is an https address")
    variants = [
        Variant(str(v.get("id", "")), str(v.get("name", "")), v.get("price")) for v in obj.get("variants") or []
    ]
    if not variants or any(not UUID.fullmatch(v.id) or not v.name or not number(v.price) for v in variants):
        raise ValueError(f"{where}: `variants` is a list of {{id (uuid), name, price above 0}}")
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
    of = str(obj.get("product_line") or "hard-felt")
    if of not in LINES:
        raise ValueError(f"{where}: `product_line` is one of {', '.join(LINES)}")
    gallery = obj.get("gallery") or []
    og = str((obj.get("og") or {}).get("src", ""))
    for name in [*(str(x.get("src", "")) for x in gallery), *([og] if og else [])]:
        if Path(name).name != name or not (media / name).is_file():
            raise ValueError(f"{where}: no picture {name!r} in {media.name}/")
    heinzels, tags = [str(x) for x in obj.get("heinzels") or []], [str(x) for x in obj.get("tags") or []]
    return Product(pid, kind, title, url, variants, line, signer, short, article, src, *size, of, gallery, og, heinzels, tags)


@dataclass
class Shop:
    """The whole of data/shop.json; empty while the shop is shut."""

    products: list[Product] = field(default_factory=list)
    provider: str = ""
    url: str = ""
    token: str = ""
    currency: str = "USD"
    usd_per_eur: float = 0.0
    countries: dict[str, float | None] = field(default_factory=dict)
    shipping: dict[str, dict[str, float]] = field(default_factory=dict)
    maker: list[str] = field(default_factory=list)  # the seller's manufacturer lines (EU GPSR), as it states them
    notes: dict[str, str] = field(default_factory=dict)  # and its safety notes, per kind of product


def load(path: Path = DATA, media: Path = MEDIA) -> Shop:
    """What is on sale and how; nothing while the shop is shut.

    Raises:
        ValueError: the file breaks the contract, or holds products while the shop is shut.
    """
    if not path.is_file():
        return Shop()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("version") != VERSION or not isinstance(raw.get("open"), bool):
        raise ValueError(f"{path.name}: needs `version` {VERSION} and `open` true or false")
    if not raw["open"]:
        if raw.get("products") or raw.get("token") or (media.is_dir() and any(media.iterdir())):
            raise ValueError(
                f"{path.name}: the shop is shut, so no product, token or picture may be in this repository"
            )
        return Shop()
    found = [product(x, media, path.name) for x in raw.get("products") or []]
    if len({p.id for p in found}) != len(found):
        raise ValueError(f"{path.name}: two products share an id")
    provider, url = str(raw.get("provider", "")), str(raw.get("url", "")).rstrip("/")
    if not provider or not url.startswith("https://"):
        raise ValueError(f"{path.name}: an open shop needs `provider` and an https `url`")
    token = str(raw.get("token") or "")
    if token and not TOKEN.fullmatch(token):
        raise ValueError(f"{path.name}: `token` is the public Storefront token (ptkn_...), never an API password")
    currency, rate = raw.get("currency"), raw.get("usd_per_eur")
    if currency != "USD" or not number(rate):
        raise ValueError(f"{path.name}: `currency` is USD and `usd_per_eur` a number above 0")
    countries, shipping = raw.get("countries") or {}, raw.get("shipping") or {}
    if not number(countries.get(HOME_COUNTRY)):
        raise ValueError(f"{path.name}: `countries` needs the VAT of {HOME_COUNTRY}")
    for p in found:
        if not number(shipping.get(p.kind, {}).get(HOME_COUNTRY)):
            raise ValueError(f"{path.name}: no shipping to {HOME_COUNTRY} for {p.kind}: its price cannot be stated")
    ordered = sorted(found, key=lambda p: KINDS.index(p.kind))
    safety = raw.get("safety") or {}
    maker, notes = safety.get("maker") or [], safety.get("notes") or {}
    if not all(isinstance(x, str) for x in [*maker, *notes.values()]):
        raise ValueError(f"{path.name}: `safety` is `maker` (lines of text) and `notes` (text per kind)")
    return Shop(ordered, provider, url, token, currency, float(rate), countries, shipping, maker, notes)


SHOP = load()
PRODUCTS, PROVIDER, SHOP_URL = SHOP.products, SHOP.provider, SHOP.url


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


def rotate(cards: list[list[Product]]) -> list[list[Product]]:
    """Cards in the order shown: the kinds take turns (ROTATION), for as long as any card is left. A card with several
    things leads with the one whose turn it is. Where there is a choice, a card does not show the Heinzel of the card
    before it, and a card with few kinds goes before one that can still serve a later turn."""
    left = list(cards)
    out: list[list[Product]] = []
    before: set[str] = set()
    turn = 0
    while left:
        kind = ROTATION[turn % len(ROTATION)]
        turn += 1
        found = [c for c in left if any(p.kind == kind for p in c)]
        if not found:
            continue
        card = min(found, key=lambda c: (any(before & set(p.heinzels) for p in c), len({p.kind for p in c})))
        left.remove(card)
        out.append(sorted(card, key=lambda p: p.kind != kind))  # the one whose turn it is first, the rest as they were
        before = {who for p in card for who in p.heinzels}
    return out


def mixed(items: list[Product]) -> list[Product]:
    """Single things in the order shown (rotate), each its own card."""
    return [c[0] for c in rotate([[p] for p in items])]


def money(ctx: Any, amount: float, sign: str) -> str:
    """An amount as the language writes it, always with its cents."""
    n = f"{amount:.2f}"
    if ctx.lang in ("de", "fr"):
        return f"{n.replace('.', ',')} {sign}"
    return f"{sign}{n}"


def euro(usd: float) -> float:
    """A US dollar price before tax in euros, rounded to the cent as the checkout does."""
    total = Decimal(str(usd)) / Decimal(str(SHOP.usd_per_eur))
    return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def gross(net: float, country: str = HOME_COUNTRY) -> float:
    """A price with the country's VAT, rounded to the cent."""
    total = Decimal(str(net)) * (100 + Decimal(str(SHOP.countries[country]))) / 100
    return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def cost(ctx: Any, amount: float) -> str:
    """An amount in euros, said to be about: the checkout's total counts."""
    return ctx.t["shop_about"].replace("{price}", money(ctx, amount, "€"))


def price(ctx: Any, p: Product) -> str:
    """The price in Germany with VAT, without shipping, "from" when the sizes differ."""
    out = cost(ctx, gross(euro(p.amount)))
    return out if len({v.price for v in p.variants}) == 1 else ctx.t["shop_from"].replace("{price}", out)


def price_html(b: ModuleType, ctx: Any, p: Product) -> str:
    """The row's price, the words before the amount ("about", "from about") set smaller."""
    amount = money(ctx, gross(euro(p.amount)), "€")
    before, found, after = price(ctx, p).partition(amount)
    return f"<small>{b.esc(before)}</small>{b.esc(found + after)}"


def connect_src() -> str:
    """What the Content-Security-Policy must allow for the checkout button."""
    return f" {API}" if SHOP.token else ""


def alt(ctx: Any, p: Product) -> str:
    """What the picture shows: the object and its words, or its name."""
    if not p.line:
        return p.title
    return ctx.t["shop_alt"].replace("{kind}", ctx.t[f"shop_{p.kind}"]).replace("{line}", p.line)


def talk(line: str) -> list[tuple[str, str]]:
    """A talk's lines as (speaker, words), in the order they are said; empty for words of one voice."""
    said = re.split(r"\s+(?=[A-Z][a-z]+: )", line)
    if len(said) < 2 or not all(re.match(r"[A-Z][a-z]+: ", x) for x in said):
        return []
    return [(who, what) for who, _, what in (x.partition(": ") for x in said)]


def cast(p: Product) -> list[str]:
    """Who is on the thing, in the order they first speak; the signature's order is not the talk's."""
    order = [who.lower() for who, _ in talk(p.line)]
    return sorted(p.heinzels, key=lambda who: order.index(who) if who in order else len(order))


def quote(b: ModuleType, p: Product, signer: str = "", *, signed: bool = True, faced: bool = False) -> str:
    """The words on the thing, signed; the name of a thing without words. English, as printed. `signer`, when given,
    is the signature already marked up."""
    if not p.line:
        return f'<p class="shop-line" lang="en">{b.esc(p.title)}</p>'
    words = b.esc(p.line)
    mark = ""
    if said := talk(p.line):  # a talk: one line per speaker, `faced` with that speaker's face beside it
        rows = []
        for who, what in said:
            row = f"<b>{b.esc(who)}:</b> {b.esc(what)}"
            if faced:
                row = f"{face(b, who.lower(), 36)}<span>{row}</span>"
            rows.append(f'<span class="shop-say">{row}</span> ')
        words = "".join(rows)
        mark = " is-faced" if faced else ""
    foot = f"<footer>{signer or b.esc(p.signer)}</footer>" if signed else ""
    return f'<blockquote class="shop-line{mark}" lang="en"><p>{words}</p>{foot}</blockquote>'


def rows(b: ModuleType, ctx: Any, items: list[Product], at: str, *, pictures: bool, plain: bool = False) -> str:
    """One link per product: picture, what it is, its price; the whole row leads to the product. `plain` (the
    gallery's cards) gives the amount alone, said to be about ("~")."""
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
        amount = e(cost(ctx, gross(euro(p.amount)))) if plain else f"{price_html(b, ctx, p)}&#160;→"
        out.append(
            f'<li data-p="{p.id}"><a class="shop-buy" href="{b.prefix(ctx.lang)}/shop/{p.id}/" data-shop="{p.id}" data-shop-at="{at}">'
            f'{pic}<span class="shop-kind">{e(kind)}</span><span class="shop-price">{amount}</span></a></li>'
        )
    return f'<ul class="shop-rows">{"".join(out)}</ul>'


def note(b: ModuleType, ctx: Any) -> str:
    """The one line under every offer: what the price holds and who sells."""
    text = ctx.t["shop_note"].replace("{provider}", PROVIDER).replace("{vat}", f"{SHOP.countries[HOME_COUNTRY]:g}")
    return f'<p class="shop-note">{b.esc(text)}</p>'


def safety(b: ModuleType, ctx: Any, kind: str = "") -> str:
    """The manufacturer and safety lines the seller publishes (EU GPSR), in its own English words.

    For the product page only: the Shorts' sheet and an article's block leave it out, their products link there."""
    if not SHOP.maker:
        return ""
    lines = [*SHOP.maker, *([SHOP.notes[kind]] if kind in SHOP.notes else [])]
    title = ctx.t["shop_safety"].replace("{provider}", PROVIDER)
    items = "".join(f"<li>{b.esc(line)}</li>" for line in lines)
    return f'<details class="shop-safety"><summary>{b.esc(title)}</summary><ul lang="en">{items}</ul></details>'


def short_keep(b: ModuleType, ctx: Any, key: str, title: str) -> str:
    """ "Buy or gift this" under the buttons of a Short: a sheet like the "more" one, without script of its own."""
    items = [p for p in PRODUCTS if p.short == key]
    if not items:
        return ""
    e = b.esc
    return f"""
      <details class="short-more short-keep" name="sheet-{key.replace("/", "-")}"><summary class="shop-open" data-shop-open="{key}" aria-label="{e(ctx.t["shop_buy_gift"])}">{ICON_GIFT}<span>{e(ctx.t["shop_pill"])}</span></summary>
        <div class="short-sheet">
          <button type="button" class="short-sheet-close" aria-label="{e(ctx.t["shop_close"])}"><span aria-hidden="true">×</span></button>
          <h3>{e(ctx.t["shop_buy_gift"])}</h3>
          {quote(b, items[0])}
          {rows(b, ctx, items, "player", pictures=True)}
          {note(b, ctx)}
        </div>
      </details>"""


def article_block(b: ModuleType, ctx: Any, slug: str) -> str:
    """The quiet "Buy or gift this" block of an article that has a product."""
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
    return f"""<section class="shop-keep" aria-label="{e(ctx.t["shop_buy_gift"])}">
    <h2 class="frame-head">{ICON_GIFT}{e(ctx.t["shop_buy_gift"])}</h2>
    {offers}
    {note(b, ctx)}
  </section>"""


ICON_BASKET = (
    '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9h16l-1.5 10h-13z M8 9l4-5 4 5"/></svg>'
)


ICON_SHARE = (
    '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 15V3 M7.5 7.5 12 3l4.5 4.5 M7 11H5v10h14V11h-2"/></svg>'
)


def basket_nav(b: ModuleType, ctx: Any, rest: str) -> str:
    """The basket at the end of the line of sections, on the shop's pages: its icon and, once it holds something, the
    count (shop.js)."""
    if not is_open():
        return ""
    if not rest.startswith("/shop/"):
        return basket_fab(b, ctx)
    current = ' aria-current="page"' if rest == "/shop/cart/" else ""
    return (
        f'<a class="nav-basket" data-cart-pill hidden href="{b.prefix(ctx.lang)}/shop/cart/" '
        f'aria-label="{b.esc(ctx.t["shop_basket"])}"{current}>{ICON_BASKET}<span class="shop-sr">{b.esc(ctx.t["shop_basket"])}</span>'
        f'<span data-cart-n></span><span class="nav-basket-go" aria-hidden="true">{b.esc(ctx.t["shop_checkout"])}</span></a>'
    )


def basket_fab(b: ModuleType, ctx: Any) -> str:
    """The basket on every page that is not the shop's: the same red pill at the end of the line of sections, shown
    only while the basket holds something or a basket set aside at the checkout can be resumed (cart-badge.js, which
    runs here, before the first paint, so nothing moves). No count, no network; the shop's own pages keep their pill."""
    t = ctx.t
    return (
        f'<a class="nav-basket nav-basket-fab" data-cart-fab hidden href="{b.prefix(ctx.lang)}/shop/cart/" '
        f'aria-label="{b.esc(t["shop_basket"])}" data-one="{b.esc(t["shop_basket_one"])}" '
        f'data-many="{b.esc(t["shop_basket_n"])}" data-none="{b.esc(t["shop_basket"])}">{ICON_BASKET}'
        f'<span class="shop-sr">{b.esc(t["shop_basket"])}</span><span data-cart-n></span></a>'
        f'<script src="/cart-badge.js?v={b.file_version("cart-badge.js")}"></script>'
    )


def drawer(b: ModuleType, ctx: Any) -> str:
    """What opens after "Add to basket": the thing, the sum so far, the checkout, or back to looking."""
    e, t = b.esc, ctx.t
    return f"""<dialog class="shop-drawer" data-drawer aria-labelledby="drawer-head">
    <h2 id="drawer-head">{e(t["shop_added"])}</h2>
    <div class="shop-drawer-item" data-drawer-item></div>
    <p class="shop-drawer-sum" data-drawer-sum></p>
    <button type="button" class="shop-add shop-go" data-checkout data-shop="checkout" data-shop-at="shop" autofocus>{e(t["shop_checkout"])}</button>
    <button type="button" class="shop-back" data-keep>{e(t["shop_keep_browsing"])}</button>
    <p class="shop-drawer-links"><a href="{b.prefix(ctx.lang)}/shop/cart/">{e(t["shop_basket"])}</a></p>
    <p class="shop-note">{e(t["shop_checkout_note"].replace("{provider}", PROVIDER))}</p>
  </dialog>"""


def script(b: ModuleType) -> str:
    """Our own basket script, on the shop's pages only."""
    return f'<script src="/share.js?v={b.file_version("share.js")}" defer></script>' + f'<script src="/shop.js?v={b.file_version("shop.js")}" defer></script>'


def shell(b: ModuleType, ctx: Any, head: Any, heading: str, intro: str, inner: str, badge: str = "") -> str:
    """One shop page in the site's shell. Without a heading the page brings its own."""
    e = b.esc
    lead = f'<p class="standfirst">{e(intro)}</p>' if intro else ""
    top = f'<header class="post-head shop-head">{badge}<h1 class="post-title">{e(heading)}</h1>{lead}</header>' if heading else ""
    body = f"""{b.masthead(ctx, head.rest, home=False, compact=True)}
<main id="main">
<article class="post page shop-page">
  {top}
  {inner}
</article>
</main>
{script(b)}"""
    return b.page(ctx, head, body)


def share(b: ModuleType, ctx: Any, rest: str, title: str, text: str = "") -> str:
    """Share, as the articles have it (share.js): the system's sheet where there is one, else a small menu with the
    link to copy, mail and the usual places; without script the menu opens all the same."""
    t = ctx.t
    url = f"{b.SITE}{b.prefix(ctx.lang)}{rest}"
    u, ti, both = (urlquote(x, safe="") for x in (url, title, f"{title} {url}"))
    page = rest.strip("/")
    said = json.dumps({"done": t["art_share_copied"], "failed": t["art_share_failed"]}, ensure_ascii=False)
    links = "".join(
        f'<li><a data-share="{key}" data-page="{page}" href="{b.esc(href)}" target="_blank" rel="noopener noreferrer">{name}</a></li>'
        for key, name, href in (
            ("threads", "Threads", f"https://www.threads.com/intent/post?text={both}"),
            ("x", "X", f"https://x.com/intent/post?text={ti}&url={u}"),
            ("linkedin", "LinkedIn", f"https://www.linkedin.com/sharing/share-offsite/?url={u}"),
            ("whatsapp", "WhatsApp", f"https://wa.me/?text={both}"),
        )
    )
    mail = b.esc(f"mailto:?subject={ti}&body={u}")
    words = f' data-text="{b.esc(text)}"' if text else ""
    return f"""<details class="art-share shop-share"{words}>
  <summary aria-label="{b.esc(t["art_share"])}" title="{b.esc(t["art_share"])}">{ICON_SHARE}</summary>
  <ul>
    <li class="art-copy" hidden><button type="button" data-share="copy" data-strings="{b.esc(said)}">{b.esc(t["art_share_copy"])}</button></li>
    <li><a data-share="email" data-page="{page}" href="{mail}">{b.esc(t["art_share_mail"])}</a></li>
    {links}
  </ul>
</details>"""


def filed(p: Product) -> list[str]:
    """Everything a product is filed under, as the filters and the database hold it: its tags, its kind, its line and
    who is on it. A new tag (an occasion, a season) is a new filter word without code."""
    return sorted({*p.tags, p.kind, p.product_line, *p.heinzels})


def tags_index() -> dict[str, Any]:
    """/shop/tags.json: what infra/shop/ loads into the filters' database, with a version the page also carries, so a
    database behind the site is never believed."""
    items = {p.id: filed(p) for p in PRODUCTS}
    version = hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()[:12]
    return {"version": version, "products": items}


def filter_bar(b: ModuleType, ctx: Any) -> str:
    """Three choices, all of which must hold: what it is, who is on it, what it is about."""
    e, t = b.esc, ctx.t
    every = {tag for p in PRODUCTS for tag in filed(p)}
    heinzels = {who for p in PRODUCTS for who in p.heinzels}
    series = {p.short.split("/")[0] for p in PRODUCTS if p.short} | set(SERIES_OF.values())
    kinds = [(k, t[f"shop_plural_{k}"]) for k in KINDS if k in every]
    band = [("latent-heinzels", LINES["latent-heinzels"])] if "latent-heinzels" in every else []
    who = band + sorted(((x, person(x)) for x in heinzels), key=lambda x: x[1])
    other = every - set(KINDS) - set(LINES) - heinzels - series
    order = [*(x for x in ctx.tags if x in other), *sorted(other - set(ctx.tags))]  # the same in every language
    topics_ = [(x, ctx.tags[x].name(ctx.lang) if x in ctx.tags else t.get(f"shop_tag_{x}", person(x))) for x in order]
    selects = "".join(
        f'<select name="{name}" aria-label="{e(t[f"shop_filter_{name}"])}"><option value="">{e(t[f"shop_filter_{name}"])}</option>'
        + "".join(f'<option value="{e(value)}">{e(label)}</option>' for value, label in options)
        + "</select>"
        for name, options in (("type", kinds), ("who", who), ("topic", topics_))
        if options
    )
    return f"""<div class="shop-bar">
    <form class="shop-filter shop-js" hidden data-filter data-version="{tags_index()["version"]}">{selects}<button type="reset" hidden aria-label="{e(t["shop_clear"])}" title="{e(t["shop_clear"])}">×</button></form>
    {share(b, ctx, "/shop/", t["shop_title"])}
  </div>
  <p class="shop-none" data-none hidden>{e(t["shop_none"])}</p>"""


def carousel(b: ModuleType, ctx: Any, items: list[Product]) -> str:
    """A card's pictures, to swipe or step through: each thing on the card, and the flat design where words run round
    it; a single thing shows all its pictures. A press leads to that thing's page."""
    e, t = b.esc, ctx.t
    shots: list[tuple[Product, dict[str, Any]]] = []
    for p in items:
        main = {"src": p.src, "width": p.width, "height": p.height}
        more = p.gallery if len(items) == 1 else [x for x in p.gallery if x.get("flat")]
        shots += [(p, x) for x in (main, *more)]
    slides = "".join(
        f'<a class="shop-shot shop-pic" href="{b.prefix(ctx.lang)}/shop/{p.id}/" data-p="{p.id}" data-shop="{p.id}" data-shop-at="shop"{"" if not n else " tabindex=" + chr(34) + "-1" + chr(34)}>'
        f'<img src="/images/shop/{x["src"]}" alt="{e(alt(ctx, p))}" width="{x["width"]}" height="{x["height"]}" loading="lazy" decoding="async"></a>'
        for n, (p, x) in enumerate(shots)
    )
    arrows = "".join(
        f'<button type="button" class="shop-arrow is-{way}" data-step="{step}" aria-label="{e(t[f"shop_{way}"])}" hidden>{sign}</button>'
        for way, step, sign in (("prev", -1, "‹"), ("next", 1, "›"))
    )
    return (f'<div class="shop-carousel" data-carousel><div class="shop-track">{slides}</div>{arrows}'
            '<span class="shop-dots" aria-hidden="true"></span></div>')


def shop_page(b: ModuleType, ctx: Any) -> str:
    """/shop/: everything on sale, by the Short or the article it comes from."""
    e = b.esc
    cards: list[str] = []
    anchored: set[str] = set()
    for items in rotate(groups()):
        first = items[0]
        to = f"{b.prefix(ctx.lang)}/shop/{first.id}/"
        held = e(json.dumps({x.id: filed(x) for x in items}))
        # A thing without words is named by its picture and its row: the name stays as the picture's own text.
        words = f'<a class="shop-words" href="{to}" tabindex="-1">{faces(b, items)}{quote(b, first, faced=True)}</a>' if first.line else ""
        # The first card of each line carries its name: the anchor the chips and the band's site link to.
        anchor = "" if first.product_line in anchored else f' id="{first.product_line}"'
        anchored.add(first.product_line)
        cards.append(f"""<li class="shop-card"{anchor} data-filed="{held}">
      {carousel(b, ctx, items)}
      {words}
      {rows(b, ctx, items, "shop", pictures=True, plain=True)}
    </li>""")
    grid = f'<ul class="shop-grid">{"".join(cards)}</ul>'  # one gallery, the filters do the grouping
    inner = f"""{filter_bar(b, ctx)}
  {grid}
  {note(b, ctx)}"""
    headline = ctx.t["shop_heading"].rstrip(".。")
    title = headline if seo.width(f"{headline} {b.SEP} {b.TITLE}") <= seo.TITLE_MAX else ctx.t["shop_title"]
    head = b.Head(title, ctx.t["shop_meta"], "/shop/", **(preview(b, ctx, PRODUCTS[0]) if PRODUCTS else {}))
    badge = f'<a class="chip shop-badge" href="{b.prefix(ctx.lang)}/dollars-into-tokens/">{e(ctx.t["shop_badge"])}</a>'
    return shell(b, ctx, head, ctx.t["shop_heading"], ctx.t["shop_intro"], inner, badge)


def strings(b: ModuleType, ctx: Any, keys: tuple[str, ...]) -> str:
    """The words shop.js writes, in the page's language, kept out of sight."""
    out = "".join(f'<span data-s="{k}">{b.esc(ctx.t[k].replace("{provider}", PROVIDER))}</span>' for k in keys)
    return f"<div hidden data-strings>{out}</div>"


def country_select(b: ModuleType, ctx: Any) -> str:
    """Where it is to go: shop.js names the countries in the page's language."""
    options = "".join(
        f'<option value="{c}"{" selected" if c == HOME_COUNTRY else ""}>{c}</option>' for c in SHOP.countries
    )
    return (
        f'<p class="shop-field shop-js" hidden><label>{b.esc(ctx.t["shop_country"])} '
        f'<select data-country>{options}<option value="">…</option></select></label></p>'
    )


def terms(b: ModuleType, ctx: Any, skip: str = "") -> str:
    """Who sells, how long it takes, how to withdraw; the same on every page that can lead to a purchase."""
    e = b.esc
    items = "".join(
        f"<li>{e(ctx.t[k].replace('{provider}', PROVIDER))}</li>"
        for k in ("shop_terms_seller", "shop_terms_delivery", "shop_terms_duty", "shop_terms_withdraw")
        if k != skip
    )
    return f'<div class="shop-terms"><ul>{items}</ul></div>'


def shipping_line(ctx: Any, p: Product) -> str:
    """Shipping for one to Germany, VAT included."""
    return ctx.t["shop_shipping_line"].replace("{price}", cost(ctx, gross(euro(SHOP.shipping[p.kind][HOME_COUNTRY]))))


def thumb(src: str) -> str:
    """The small file of a gallery picture (`<name>-t.jpg`, written by the import), else the picture itself."""
    small = f"{Path(src).stem}-t.jpg"
    return small if (MEDIA / small).is_file() else src


def gallery(b: ModuleType, ctx: Any, p: Product) -> str:
    """The thing from every side: a row of pictures to swipe or step through, thumbnails under it; a press on a
    picture opens it full screen (shop.js)."""
    e, t = b.esc, ctx.t
    shots = [{"src": p.src, "width": p.width, "height": p.height}, *p.gallery]
    slides, thumbs = [], []
    for n, x in enumerate(shots):
        words = f"{alt(ctx, p)} ({n + 1}/{len(shots)})" if n else alt(ctx, p)
        lazy = ' loading="lazy"' if n else ""
        flat = " is-flat" if x.get("flat") else ""
        slides.append(
            f'<a class="shop-slide{flat}" href="/images/shop/{x["src"]}" data-zoom="{n}"><img src="/images/shop/{x["src"]}" '
            f'alt="{e(words)}" width="{x["width"]}" height="{x["height"]}" decoding="async"{lazy}></a>'
        )
        thumbs.append(
            f'<button type="button" class="shop-thumb{flat}" data-go="{n}" aria-label="{e(t["shop_picture"])} {n + 1}"'
            f'{" aria-current=" + chr(34) + "true" + chr(34) if not n else ""}><img src="/images/shop/{thumb(x["src"])}" alt="" '
            f'width="{x["width"]}" height="{x["height"]}" decoding="async"></button>'
        )
    strip = f'<div class="shop-thumbs shop-js" hidden>{"".join(thumbs)}</div>' if len(shots) > 1 else ""
    return (
        f'<div class="shop-gallery" data-gallery>'
        f'<div class="shop-slides" tabindex="0">{"".join(slides)}</div>{strip}</div>'
    )


def topics(b: ModuleType, ctx: Any, p: Product) -> str:
    """The product's tags as felt labels, each leading on: a topic to its tag page, a Heinzel and the kind to their
    sets below, a series to its Shorts, the line to its part of the shop."""
    names = [person(x) for x in p.heinzels]
    out = []
    for tag in p.tags:
        if tag in ctx.tags:
            href, name = f"{b.prefix(ctx.lang)}/tags/{tag}/", ctx.tags[tag].name(ctx.lang)
        elif tag in p.heinzels:
            href, name = page_of(b, ctx, tag), person(tag)
        elif tag in LINES:
            href, name = f"{b.prefix(ctx.lang)}/shop/#{tag}", LINES[tag]
        elif tag == p.kind and any(x.kind == p.kind and x.source != p.source and not set(x.heinzels) & set(p.heinzels) for x in PRODUCTS):
            href, name = "#more-kind", ctx.t[f"shop_{tag}"]
        elif tag == SERIES_OF.get(p.heinzels[0] if names else "", "") or (p.short or "").startswith(f"{tag}/"):
            href, name = f"{b.prefix(ctx.lang)}/shorts/{tag}/", tag.replace("-", " ").title()
        else:
            continue
        out.append(f'<li><a class="chip" href="{href}">{b.esc(name)}</a></li>')
    return f'<ul class="chips shop-tags" aria-label="{b.esc(ctx.t["filed_under"])}">{"".join(out)}</ul>' if out else ""


def person(slug: str) -> str:
    """A Heinzel's public name from its slug."""
    return slug.replace("-", " ").title()


# Where a Heinzel without a page on the team is found: its series of Shorts.
SERIES_OF = {"pip": "pip-asks", "minimax": "amor-fati", "context": "attention", "guardrail": "snapshot",
             "gradient": "mostly-aligned", "adam": "mostly-aligned"}  # fmt: skip


def page_of(b: ModuleType, ctx: Any, who: str) -> str:
    """The page about a Heinzel: the team's, else its series, else the band's."""
    if who in b.AUTHORS:
        return b.team_href(ctx, who)
    if who in SERIES_OF:
        return f"{b.prefix(ctx.lang)}/shorts/{SERIES_OF[who]}/"
    return b.team_href(ctx, "latent-heinzels")


def face(b: ModuleType, who: str, size: int = 64) -> str:
    """A Heinzel's face: the close cut (tools/make_faces.py), else the team's portrait, else the face the Shorts use,
    else the picture on its sticker."""
    author = b.AUTHORS.get(who)
    name = str(author["portrait"]) if author else ""
    files = [f"/images/faces/{who}.jpg", *([f"/images/authors/{name}.jpg"] if name else [])]
    files += [f"/images/shorts-faces/{who}.jpg", f"/images/{who}.jpg"]
    files += [f"/images/shop/{x.src}" for x in PRODUCTS if x.kind == "sticker" and x.heinzels == [who]]
    src = next((f for f in files if f.startswith("/images/shop/") or (b.ROOT / f[1:]).is_file()), "")
    return f'<img class="shop-face" src="{src}" alt="" width="{size}" height="{size}" loading="lazy" decoding="async">' if src else ""


def faces(b: ModuleType, items: list[Product]) -> str:
    """The faces beside a card's words, where the card leads with a thing that does not show them itself (a mug)."""
    shown = [f for who in items[0].heinzels if (f := face(b, who, 44))] if items[0].kind == "mug" and not talk(items[0].line) else []  # a talk has them line by line
    return f'<span class="shop-faces is-{min(len(shown), 4)}">{"".join(shown)}</span>' if shown else ""


def bios(b: ModuleType, ctx: Any, p: Product) -> str:
    """Who is on the thing: face, name, two sentences, all of it a link. Team members in the words of the team's
    page, the others in ctx.t's own."""
    e = b.esc
    out = []
    for who in cast(p):
        if who in b.AUTHORS:
            author = b.AUTHORS[who]
            name = str(author["name"])
            said = [x for x in re.split(r"(?<=[.!?。])\s*", b.tr(author["bio"], ctx.lang)) if x]
            words = " ".join(said[: 1 if len(p.heinzels) > 2 else 2])
        else:
            words = ctx.t.get(f"shop_bio_{who.replace('-', '_')}", "")
            if not words:
                continue
            name = person(who)
        out.append(
            f'<li><a href="{page_of(b, ctx, who)}">{face(b, who)}<span><strong>{e(name)}</strong>'
            f'<span class="shop-bio-words">{e(words)}</span></span></a></li>'
        )
    if not out:
        return ""
    crowd = " is-crowd" if len(out) > 2 else ""
    return f'<ul class="shop-bios{crowd}">{"".join(out)}</ul>'


def product_cards(b: ModuleType, ctx: Any, items: list[Product]) -> str:
    """Things as calm cards: picture, what it is, its name, its price; a row to swipe on a phone."""
    e, t = b.esc, ctx.t
    cards = "".join(
        f'<li><a href="{b.prefix(ctx.lang)}/shop/{x.id}/" data-shop="{x.id}" data-shop-at="shop">'
        f'<img src="/images/shop/{x.src}" alt="" width="{x.width}" height="{x.height}" loading="lazy" decoding="async">'
        f'<span class="shop-rel-kind">{e(t[f"shop_{x.kind}"])}</span><span class="shop-rel-name" lang="en">{e(x.name)}</span>'
        f'<span class="shop-price">{price_html(b, ctx, x)}</span></a></li>'
        for x in items
    )
    return f'<ul class="shop-cards">{cards}</ul>'


def block(b: ModuleType, ctx: Any, title: str, items: list[Product], anchor: str = "") -> str:
    """One headed set of cards."""
    at = f' id="{anchor}"' if anchor else ""
    return f'<section class="shop-related"{at}><h2 class="frame-head">{b.esc(title)}</h2>{product_cards(b, ctx, items)}</section>'


def tag_block(b: ModuleType, ctx: Any, slug: str) -> str:
    """The shop's things filed under a tag, for that tag's page; nothing while the shop is shut."""
    items = [p for p in PRODUCTS if slug in p.tags]
    return block(b, ctx, ctx.t["shop_title"], mixed(items)) if items and is_open() else ""


def related(b: ModuleType, ctx: Any, p: Product) -> str:
    """What else to look at: the same words on other things, more from the same Heinzel, more of the same kind; with
    none of the last two, more of the line. All from the data, so a new product joins by itself."""
    t = ctx.t
    shown = {p.id}

    def take(found: list[Product]) -> list[Product]:
        out = mixed([x for x in found if x.id not in shown])
        shown.update(x.id for x in out)
        return out

    out = []
    if same := take([x for x in PRODUCTS if x.source == p.source]):
        out.append(block(b, ctx, t["shop_also"], same))
    mine = take([x for x in PRODUCTS if set(x.heinzels) & set(p.heinzels)])
    if mine:
        names = [person(x) for x in p.heinzels]
        who = LINES["latent-heinzels"] if len(names) > 2 else t["shop_and"].join(names)
        out.append(block(b, ctx, t["shop_more_from"].replace("{who}", who), mine))
    kin = take([x for x in PRODUCTS if x.kind == p.kind])
    if kin:
        out.append(block(b, ctx, t[f"shop_more_{p.kind}"], kin, "more-kind"))
    if not mine and not kin and (line := take([x for x in PRODUCTS if x.product_line == p.product_line])):
        out.append(block(b, ctx, t["shop_more_from"].replace("{who}", LINES[p.product_line]), line))
    return "".join(out)


def preview(b: ModuleType, ctx: Any, p: Product) -> dict[str, Any]:
    """What a shared link to a product shows: the 1200 by 630 card, large."""
    if not p.og:
        return {"image": b.Image(f"/images/shop/{p.src}", p.width, p.height, alt(ctx, p))}
    return {"image": b.Image(f"/images/shop/{p.og}", 1200, 630, alt(ctx, p)), "large": True}


def offer(b: ModuleType, ctx: Any, p: Product, heading: str, description: str) -> dict[str, Any]:
    """The product and its offer for search engines: the euro price with German VAT, made to order."""
    prices = [gross(euro(v.price)) for v in p.variants]
    sold: dict[str, Any] = {
        "priceCurrency": CHECKOUT,
        "availability": "https://schema.org/InStock",
        "url": f"{b.SITE}{b.prefix(ctx.lang)}/shop/{p.id}/",
    }
    if min(prices) == max(prices):
        sold = {"@type": "Offer", "price": f"{prices[0]:.2f}", **sold}
    else:
        sold = {"@type": "AggregateOffer", "lowPrice": f"{min(prices):.2f}", "highPrice": f"{max(prices):.2f}", "offerCount": len(prices), **sold}
    return {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": heading,
        "description": description,
        "image": [f"{b.SITE}/images/shop/{name}" for name in (p.src, p.og) if name],
        "category": ctx.t[f"shop_{p.kind}"],
        "offers": sold,
    }


def signature(b: ModuleType, ctx: Any, p: Product) -> str:
    """The signature under the words, each name that is one of ours linked to its page."""
    known = {person(who): who for who in p.heinzels}
    return "".join(
        f'<a href="{page_of(b, ctx, known[x])}">{b.esc(x)}</a>' if x in known else b.esc(x)
        for x in re.split(r"( and | · )", p.signer)
    )


def product_page(b: ModuleType, ctx: Any, p: Product) -> str:
    """/shop/<product>/: the pictures; the name, the words and where they come from; then price and basket; who is on
    it, what else there is, the tags, and the small print last."""
    e, t = b.esc, ctx.t
    kind = t[f"shop_{p.kind}"]
    heading = f"{kind}: {p.name}"
    if len(p.variants) > 1:
        options = "".join(f'<option value="{v.id}">{e(v.name)}</option>' for v in p.variants)
        select = f'<p class="shop-field"><label>{e(t["shop_variant"])} <select data-variant>{options}</select></label></p>'
    else:
        select = f'<input type="hidden" data-variant value="{p.variants[0].id}">'
    direct = "".join(
        f'<li><a href="{e(SHOP_URL)}/cart/checkout?products={v.id}:1&amp;currency={CHECKOUT}" rel="noopener"'
        f' data-shop="{p.id}" data-shop-at="shop">{e(t["shop_buy_now"])} · {e(v.name)} · {e(cost(ctx, gross(euro(v.price))))} ↗</a></li>'
        for v in p.variants
    )
    source = ""
    if p.short:
        source = f'<a class="shop-source" href="{b.prefix(ctx.lang)}/shorts/{p.short}/">{e(t["shop_watch"])} →</a>'
    elif p.article:
        source = f'<a class="shop-source" href="{b.prefix(ctx.lang)}/{p.article}/">{e(t["shop_read"])} →</a>'
    who = bios(b, ctx, p)
    said = quote(b, p, signature(b, ctx, p), signed=not who) if p.line else ""
    inner = f"""<p class="shop-crumb"><a href="{b.prefix(ctx.lang)}/shop/">{e(t["shop_title"])}</a> <span aria-hidden="true">/</span> {e(t[f"shop_plural_{p.kind}"])}</p>
  <div class="shop-item" data-product="{p.id}">
    {gallery(b, ctx, p)}
    <div class="shop-offer">
      <h1 class="post-title">{e(heading)}</h1>
      <div class="shop-story">
        {said}
        {who}
        <div class="shop-story-links">{source}{share(b, ctx, f"/shop/{p.id}/", heading, p.line or p.title)}</div>
      </div>
      <div class="shop-buybox">
        <p class="shop-total" data-total>{price_html(b, ctx, p)}</p>
        <p class="shop-tax"><span data-tax>{e(t["shop_tax_line"].replace("{vat}", f"{SHOP.countries[HOME_COUNTRY]:g}"))}</span> · <span data-ship>{e(shipping_line(ctx, p))}</span> · <span>{e(t["shop_counts"])}</span></p>
        <div class="shop-fields">
          {country_select(b, ctx)}
          {select}
          <p class="shop-field shop-js" hidden><label>{e(t["shop_qty"])} <input type="number" data-qty min="1" max="10" value="1"></label></p>
        </div>
        <p class="shop-js" hidden><button type="button" class="shop-add" data-add data-shop="{p.id}" data-shop-at="shop">{e(t["shop_add"])}</button></p>
        <p class="shop-added" data-added role="status"></p>
        <noscript><ul class="shop-direct">{direct}</ul></noscript>
        <p class="shop-made">{e(t["shop_made"])}</p>
      </div>
    </div>
  </div>
  {related(b, ctx, p)}
  {topics(b, ctx, p)}
  <div class="shop-small">
    {terms(b, ctx, "shop_terms_delivery")}
    {safety(b, ctx, p.kind)}
  </div>
  {drawer(b, ctx)}
  {strings(b, ctx, ("shop_about", "shop_tax_line", "shop_tax_other", "shop_tax_none", "shop_shipping_line", "shop_shipping_none", "shop_added", "shop_subtotal", "shop_qty", "shop_close", "shop_leaving"))}"""
    meta = t["shop_product_meta" if p.line else "shop_figure_meta"]
    for key, value in (("{kind}", kind), ("{line}", p.line or p.name), ("{signer}", p.signer), ("{provider}", PROVIDER)):
        meta = meta.replace(key, value)
    facts = [
        ("product:price:amount", f"{min(gross(euro(v.price)) for v in p.variants):.2f}"),
        ("product:price:currency", CHECKOUT),
        ("product:availability", "in stock"),
        ("product:category", p.kind),
    ]
    head = b.Head(title_of(b, heading, p.name, t["shop_title"]), meta, f"/shop/{p.id}/", kind="product", facts=facts, jsonld=[offer(b, ctx, p, heading, meta)], **preview(b, ctx, p))
    return shell(b, ctx, head, "", "", inner)


def title_of(b: ModuleType, heading: str, name: str, shop: str) -> str:
    """The longest form of a product page's title that still fits once the site's name is added."""
    room = seo.TITLE_MAX - seo.width(f" {b.SEP} {b.TITLE}")
    return next((form for form in (f"{heading} · {shop}", heading) if seo.width(form) <= room), name)


def cart_page(b: ModuleType, ctx: Any) -> str:
    """/shop/cart/: the basket, drawn by shop.js from the browser's own storage and /shop/catalog.json."""
    e, t = b.esc, ctx.t
    kinds = "".join(f'<span data-kind="{k}">{e(t[f"shop_{k}"])}</span>' for k in KINDS)
    back = f'{b.prefix(ctx.lang)}/shop/'
    inner = f"""<noscript><p class="shop-note">{e(t["shop_noscript"])}</p></noscript>
  <div class="shop-cart" data-cart>
    <div class="shop-empty" data-empty hidden>
      <p>{e(t["shop_empty"])}</p>
      <p><a class="shop-back" href="{back}">{e(t["shop_back"])}</a></p>
    </div>
    <div class="shop-empty" data-resume hidden>
      <p>{e(t["shop_resume"])}</p>
      <p><button type="button" class="shop-add" data-resume-go>{e(t["shop_resume_btn"])}</button></p>
    </div>
    <div class="shop-pay" data-sum hidden>
      <p class="shop-amount shop-grand"><span data-with-ship>{e(t["shop_grand_label"])}</span><span data-without-ship hidden>{e(t["shop_goods_label"])}</span> <strong data-grand></strong></p>
      <p class="shop-tax" data-tax></p>
      <p><button type="button" class="shop-add shop-go" data-checkout data-shop="checkout" data-shop-at="shop">{e(t["shop_checkout"])}</button></p>
      <p class="shop-note">{e(t["shop_checkout_note"].replace("{provider}", PROVIDER))}</p>
    </div>
    <div class="shop-basketful" data-sum hidden>
      <ul class="shop-lines" data-lines></ul>
      {country_select(b, ctx)}
      <p class="shop-amount"><span>{e(t["shop_goods_label"])}</span> <span data-subtotal></span></p>
      <p class="shop-amount"><span>{e(t["shop_shipping_label"])}</span> <span data-shipping></span></p>
      <p class="shop-note">{e(t["shop_single_note"])}</p>
      <p class="shop-textlink"><a href="{back}">{e(t["shop_back"])} →</a></p>
    </div>
  </div>
  {terms(b, ctx)}
  <div hidden data-kinds>{kinds}</div>
  {strings(b, ctx, ("shop_about", "shop_tax_line", "shop_tax_other", "shop_tax_none", "shop_counts", "shop_shipping_none", "shop_subtotal", "shop_remove", "shop_qty", "shop_gone", "shop_leaving"))}"""
    head = b.Head(t["shop_basket"], t["shop_cart_meta"], "/shop/cart/", robots="noindex")
    return shell(b, ctx, head, t["shop_basket"], "", inner)


def catalogue() -> str:
    """/shop/catalog.json: what shop.js needs to price a basket, the same for every language."""
    items = {
        v.id: {
            "p": p.id,
            "kind": p.kind,
            "name": p.name,
            "variant": v.name if len(p.variants) > 1 else "",
            "price": v.price,
            "src": f"/images/shop/{p.src}",
        }
        for p in PRODUCTS
        for v in p.variants
    }
    data = {
        "currency": CHECKOUT,
        "usdPerEur": SHOP.usd_per_eur,
        "shop": SHOP_URL,
        "token": SHOP.token,
        "countries": SHOP.countries,
        "shipping": SHOP.shipping,
        "items": items,
    }
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


def write_pages(b: ModuleType, ctx: Any) -> None:
    """Every shop page of one language; nothing while the shop is shut."""
    if not is_open():
        return
    pre = b.prefix(ctx.lang)
    b.write(f"{pre}/shop/index.html", shop_page(b, ctx))
    for p in PRODUCTS:
        b.write(f"{pre}/shop/{p.id}/index.html", product_page(b, ctx, p))
    b.write(f"{pre}/shop/cart/index.html", cart_page(b, ctx))
    if ctx.lang == "en":
        b.write("/shop/catalog.json", catalogue())
        b.write("/shop/tags.json", json.dumps(tags_index(), ensure_ascii=False, separators=(",", ":")) + "\n")


def rests(changed: str) -> list[tuple[str, str]]:
    """The shop's indexable pages for the sitemap."""
    if not is_open():
        return []
    return [("/shop/", changed), *((f"/shop/{p.id}/", changed) for p in PRODUCTS)]


def about(b: ModuleType, ctx: Any, inner: str) -> str:
    """The About page's words on the shop, before its last section (the licence); nothing while the shop is shut."""
    if not is_open():
        return inner
    e, t = b.esc, ctx.t
    shop_href = f"{b.prefix(ctx.lang)}/shop/"
    text = e(t["about_shop_text"]).replace("{link}", f'<a href="{shop_href}">{e(t["about_shop_link"])}</a>')
    article = f'<a href="{b.prefix(ctx.lang)}/dollars-into-tokens/">{e(t["about_shop_article"])}</a>'  # on the prices
    text = text.replace("{article}", article)
    picture = (f'<p class="about-shop-picture"><a href="{shop_href}" tabindex="-1" aria-hidden="true">'
               f'<img src="/images/shop-teaser.webp?v={b.file_version("images/shop-teaser.webp")}" alt="" width="410" height="250" loading="lazy"></a></p>')
    section = f'<h2 id="shop">{e(t["about_shop_head"])}</h2>\n<p>{text}</p>\n{picture}\n'
    at = inner.rfind("<h2")
    return inner[:at] + section + inner[at:]


def privacy(inner: str, lang: str, pages: Path) -> str:
    """The privacy notice with the shop's line in "In short" and its section before section 7; unchanged while the
    shop is shut."""
    if not is_open():
        return inner
    sub = "" if lang == "en" else f"{lang}/"
    part = (pages / sub / "privacy-shop.html").read_text(encoding="utf-8")
    short, mark, section = part.partition("<h2")
    if "<h2>7." not in inner:
        raise ValueError(f"pages/legal/{sub}privacy.html: no section 7 to put the shop's section before")
    return inner.replace("</ul>", short + "</ul>", 1).replace("<h2>7.", mark + section + "<h2>7.", 1)


def copy_media(b: ModuleType) -> None:
    """The pictures, to their address; the directory is the build's alone, so shutting the shop removes it."""
    out = b.ROOT / "images" / "shop"
    shutil.rmtree(out, ignore_errors=True)
    if not is_open():
        return
    out.mkdir(parents=True)
    for p in PRODUCTS:
        pictures = [p.src, *(x["src"] for x in p.gallery)]
        for name in {*pictures, *(thumb(x) for x in pictures if p.gallery), *([p.og] if p.og else [])}:
            shutil.copyfile(MEDIA / name, out / name)
