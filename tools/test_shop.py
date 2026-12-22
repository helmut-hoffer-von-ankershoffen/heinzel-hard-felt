"""The shop, built switched on from invented data, and its basket run in a browser.

    uv run --with markdown==3.11.4 --with pyyaml==6.0.5 --with pillow==13.0.0 --with playwright==1.65.2 python tools/test_shop.py

Works on a copy of the tree, so nothing of the fixtures reaches this repository's pages. Fourthwall is stood in for:
no request leaves the machine. `--keep DIR` leaves the built copy in DIR.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tools" / "fixtures" / "shop"
SITE = "https://hard-felt.com"
MUG15 = "00000000-0000-4000-8000-000000000015"


def run(tree: Path, *args: str) -> str:
    """A command in the copy; its output, or the test stops with it."""
    got = subprocess.run([sys.executable, *args], cwd=tree, capture_output=True, text=True, check=False)  # noqa: S603
    if got.returncode:
        raise SystemExit(f"{' '.join(args)}\n{got.stdout}{got.stderr}")
    return got.stdout


def build(tree: Path, token: str) -> None:
    """A copy of the tree with the shop open on the fixtures, with or without the public token."""
    shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns("node_modules", "__pycache__"), dirs_exist_ok=True)
    print(run(tree, "tools/shop_import.py", str(tree / "tools" / "fixtures" / "shop" / "products.yaml")).strip())
    listed = tree / "data" / "shop.json"
    data = json.loads(listed.read_text(encoding="utf-8"))
    data.pop("token", None)  # never this Mac's own
    if token:
        data["token"] = token
    listed.write_text(json.dumps(data), encoding="utf-8")
    run(tree, "build.py")
    run(tree, "tools/check_links.py")
    run(tree, "tools/check_languages.py")
    assert [p["id"] for p in data["products"]] == ["fixture-mug", "fixture-tee", "fixture-sticker"], "hidden left out"
    assert not (tree / "shop" / "fixture-hidden").exists()
    assert 'id="shop"' in (tree / "de" / "privacy" / "index.html").read_text(encoding="utf-8")
    if not json.loads((ROOT / "data" / "shop.json").read_text(encoding="utf-8")).get("products"):
        assert 'id="shop"' not in (ROOT / "privacy" / "index.html").read_text(encoding="utf-8"), "shut: no paragraph"
    page = (tree / "shop" / "cart" / "index.html").read_text(encoding="utf-8")
    assert ("storefront-api.fourthwall.com" in page) == bool(token), "the policy allows the API only with a token"


def photos() -> None:
    """The importer takes a product photo from the seller's hosts only."""
    sys.path.insert(0, str(ROOT / "tools"))
    import io  # noqa: PLC0415

    import shop_import  # noqa: PLC0415

    listed = FIXTURES / "products.yaml"
    got = shop_import.picture_bytes(listed, "https://cdn.fourthwall.com/a.webp", lambda *a, **k: io.BytesIO(b"x"))
    assert got == b"x"
    try:
        shop_import.picture_bytes(listed, "https://fourthwall.com.example.org/a.jpg", lambda *a, **k: io.BytesIO())
    except ValueError:
        return
    raise AssertionError("another host's picture was taken")


def gallery(page, base: str) -> None:
    """A product page's pictures: a press opens one full screen, Escape comes back."""
    page.goto(f"{base}/shop/fixture-sticker/")
    page.locator("[data-zoom]").first.click()
    assert page.locator("dialog.shop-zoom[open] img").count() >= 1
    page.keyboard.press("Escape")
    assert page.locator("dialog.shop-zoom[open]").count() == 0


def turns() -> None:
    """The kinds take turns, tote first, a Heinzel is not shown twice running where there is a choice, and a product
    added later is interleaved by the same rule."""
    sys.path.insert(0, str(ROOT))
    from types import SimpleNamespace as Thing  # noqa: PLC0415

    import shop  # noqa: PLC0415

    assert set(shop.ROTATION) == set(shop.KINDS), "every kind has a turn"

    def thing(kind: str, who: str) -> Thing:
        return Thing(kind=kind, heinzels=[who], id=f"{kind}-{who}")

    items = [thing(k, w) for k in ("mug", "sticker", "tote") for w in ("pip", "ada")]
    got = shop.mixed(items)
    assert [x.kind for x in got] == ["tote", "mug", "sticker"] * 2, got
    assert all(a.heinzels != b.heinzels for a, b in zip(got, got[1:], strict=False)), got
    assert [x.kind for x in shop.mixed([*items, thing("tee", "otto")])][:4] == ["tote", "mug", "sticker", "tee"]
    cards = shop.rotate([[thing("mug", "pip"), thing("tote", "pip")], [thing("mug", "ada")]])
    assert [c[0].kind for c in cards] == ["tote", "mug"], "a card leads with the kind whose turn it is"


def grouped(tree: Path) -> None:
    """/shop/ keeps an anchor for each line, the blog's and the band's."""
    page = (tree / "shop" / "index.html").read_text(encoding="utf-8")
    assert page.index('id="hard-felt"') < page.index('id="latent-heinzels"') < page.index("/shop/fixture-sticker/")


def player(page, base: str, shots: Path | None) -> None:
    """A Short with a product has the quiet pill beside its title; it opens that Short's products."""
    page.goto(f"{base}/shorts/pip-asks/1/")
    short = page.locator('article.short[data-key="pip-asks/1"]')
    button = short.locator(".short-keep > summary")
    assert button.is_visible() and button.get_attribute("aria-label") == "Buy or gift this"
    if shots:
        page.screenshot(path=str(shots / "player.png"))
    button.click()
    assert short.locator(".short-keep a.shop-buy").count() == 2
    if shots:
        page.wait_for_timeout(600)
        page.screenshot(path=str(shots / "player-sheet.png"))


def browse(tree: Path, token: str, shots: Path | None) -> None:
    """Pick, add, price, check out: with the public token (a cart through the API) and without (the direct link)."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    sent: list[dict[str, object]] = []
    gone: list[str] = []
    errors: list[str] = []

    def site(route, request) -> None:
        path = urlsplit(request.url).path
        file = tree / path.lstrip("/")
        if file.is_dir():
            file = file / "index.html"
        if file.is_file():
            route.fulfill(path=str(file), content_type=mimetypes.guess_type(file.name)[0] or "application/octet-stream")
        else:
            route.fulfill(status=404, body="")

    def api(route, request) -> None:
        query = parse_qs(urlsplit(request.url).query)
        sent.append({"token": query["storefront_token"][0], "body": request.post_data_json})
        route.fulfill(
            json={"id": "cart-1", "items": []}, headers={"Access-Control-Allow-Origin": "*"}
        )

    def checkout(route, request) -> None:
        gone.append(request.url)
        route.fulfill(body="<p>checkout stand-in</p>", content_type="text/html")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 375, "height": 800}, service_workers="block")
        context.route("**/*", lambda route, request: route.abort())
        context.route(f"{SITE}/**", site)
        context.route("https://storefront-api.fourthwall.com/**", api)
        context.route("https://shop.hard-felt.com/**", checkout)
        context.add_init_script("localStorage.setItem('hardfelt-analytics', 'decline')")
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and "Failed to load" not in m.text and errors.append(m.text))
        # what the site itself lacks in this stand-in is an error; the audio and the counter live elsewhere
        page.on(
            "response",
            lambda r: r.status >= 400  # noqa: PLR2004
            and not urlsplit(r.url).path.startswith(("/audio/", "/likes", "/count", "/stats"))
            and errors.append(f"{r.status} {r.url}"),
        )

        page.goto(f"{SITE}/de/shop/fixture-mug/")
        total = page.locator("[data-total]")
        assert total.inner_text() == "~ 19,14 €", total.inner_text()  # 17 $ -> 16.08 € + 19 %, as the checkout
        assert "19 %" in page.locator("[data-tax]").inner_text()
        assert "6,07 €" in page.locator("[data-ship]").inner_text()  # 5.39 $ -> 5.10 € + 19 %
        assert "Fixture Maker" in page.locator(".shop-safety").text_content()
        assert not sent and not gone, "nothing goes to Fourthwall before the checkout"
        page.select_option("[data-variant]", MUG15)
        assert total.inner_text() == "~ 21,38 €", total.inner_text()
        page.fill("[data-qty]", "2")
        page.click("[data-add]")
        drawer = page.locator("[data-drawer]")
        assert drawer.is_visible() and drawer.locator("img").count() == 1, "the sheet after adding"
        assert "42,76 €" in drawer.inner_text(), drawer.inner_text()  # 2 x 21.38
        go = drawer.locator("[data-checkout]").bounding_box()
        assert go["y"] + go["height"] <= 800, go  # noqa: PLR2004
        if shots:
            page.screenshot(path=str(shots / f"drawer-{'api' if token else 'link'}.png"))
        page.click("[data-keep]")
        assert not drawer.is_visible() and page.locator("[data-cart-n]").inner_text() == "2"
        assert page.locator(".sitebar [data-cart-pill]").get_attribute("aria-label").endswith(": 2"), "the basket in the line of sections"
        if shots:
            page.screenshot(path=str(shots / f"product-{'api' if token else 'link'}.png"), full_page=True)

        page.goto(f"{SITE}/de/shop/cart/")
        page.locator(".shop-row").wait_for()
        go = page.locator("[data-cart] [data-checkout]").bounding_box()
        assert go["y"] + go["height"] <= 667, f"the checkout is below the fold: {go}"  # noqa: PLR2004
        grand = page.locator("[data-grand]")
        assert "54,90 €" in grand.inner_text(), grand.inner_text()  # 2 x 21.38 + 2 x 6.07 shipping
        page.select_option("[data-country]", "CH")
        assert "ohne die Steuer" in page.locator("[data-tax]").inner_text()
        page.select_option("[data-country]", "DE")
        width = page.evaluate("document.documentElement.scrollWidth")
        assert width <= 375, f"the basket scrolls sideways: {width}"  # noqa: PLR2004
        if shots:
            page.screenshot(path=str(shots / f"cart-{'api' if token else 'link'}.png"), full_page=True)
        page.click("[data-checkout]")
        page.wait_for_url("https://shop.hard-felt.com/**")
        if token:
            assert sent == [{"token": token, "body": {"items": [{"variantId": MUG15, "quantity": 2}]}}], sent
            assert gone[-1] == "https://shop.hard-felt.com/checkout/?cartCurrency=EUR&cartId=cart-1", gone
        else:
            assert not sent
            assert gone[-1] == f"https://shop.hard-felt.com/cart/checkout?products={MUG15}:2&currency=EUR", gone

        page.goto(f"{SITE}/shop/cart/")
        page.locator(".shop-remove").click()
        assert page.locator("[data-empty]").is_visible()
        assert page.evaluate("localStorage.getItem('hardfelt-cart')") is None
        player(page, SITE, shots)
        gallery(page, SITE)
        browser.close()
    assert not errors, errors


def talks() -> None:
    """The published pages: in a talk every face is the speaker's, line by line, and who is on the thing is listed
    in the order they speak; in all four languages."""
    sys.path.insert(0, str(ROOT))
    import re  # noqa: PLC0415

    import shop  # noqa: PLC0415

    listed = json.loads((ROOT / "data" / "shop.json").read_text(encoding="utf-8")).get("products") or []
    cards = 0
    for p in (p for p in listed if shop.talk(p.get("line", ""))):
        order = [who.lower() for who, _ in shop.talk(p["line"])]
        first = [who for who in dict.fromkeys(order) if who in p["heinzels"]]
        for lang in ("", "de", "fr", "zh"):
            grid = (ROOT / lang / "shop" / "index.html").read_text(encoding="utf-8")
            for card in re.findall(rf'<a class="shop-words" href="[^"]*/shop/{p["id"]}/".*?</a>', grid, re.S):
                said = re.findall(r'<span class="shop-say"><img [^>]*?/([a-z-]+)\.jpg[^>]*><span><b>(\w+):', card)
                assert [f for f, _ in said] == [w.lower() for _, w in said] == order, (lang, p["id"], said)
                assert 'class="shop-faces' not in card, (lang, p["id"])
                cards += 1
            page = (ROOT / lang / "shop" / p["id"] / "index.html").read_text(encoding="utf-8")
            bios = re.search(r'<ul class="shop-bios[^"]*">.*?</ul>', page, re.S)
            assert bios and re.findall(r'class="shop-face" src="[^"]*/([a-z-]+)\.jpg', bios[0]) == first, (lang, p["id"])
    if any(shop.talk(p.get("line", "")) for p in listed):
        assert cards, "a talk's card carries its speakers' faces"


def main() -> int:
    """Build, then browse both ways."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--keep", type=Path, help="leave the built copy and screenshots here")
    args = parser.parse_args()
    photos()
    turns()
    talks()
    with tempfile.TemporaryDirectory() as scratch:
        base = args.keep or Path(scratch)
        for token, name in (("ptkn_fixture", "api"), ("", "link")):
            build(base / name, token)
            grouped(base / name)
            browse(base / name, token, args.keep)
    print("shop: built in four languages, links and languages clean, basket and both checkout hand-overs pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
