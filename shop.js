// The shop's basket. It lives in this browser's own storage; nothing is sent to anyone until the reader presses the
// checkout button. Then the items go to Fourthwall: as a cart made through its Storefront API when the site holds
// the shop's public token, else (or when that fails) by the direct checkout link. No third-party script, no cookie.
(() => {
  const KEY = "hardfelt-cart";
  const SENT = "hardfelt-sent"; // the basket that went to the checkout: kept aside, not in the basket
  const SENT_FOR = 24 * 60 * 60 * 1000;
  const COUNTRY = "hardfelt-country";
  const MAX = 10;
  const lang = document.documentElement.lang.slice(0, 2);
  const say = {};
  for (const el of document.querySelectorAll("[data-strings] [data-s]")) say[el.dataset.s] = el.textContent;
  for (const el of document.querySelectorAll(".shop-js")) el.hidden = false;

  const read = () => {
    try {
      const kept = JSON.parse(localStorage.getItem(KEY));
      const items = {};
      for (const [id, n] of Object.entries((kept && kept.items) || {})) {
        if (Number.isInteger(n) && n > 0) items[id] = Math.min(n, MAX);
      }
      return items;
    } catch {
      return {};
    }
  };
  let items = read();
  const save = () => {
    try {
      if (Object.keys(items).length) localStorage.setItem(KEY, JSON.stringify({ items }));
      else localStorage.removeItem(KEY);
    } catch {
      // Without storage the basket lasts for this page only.
    }
    count();
  };
  let held = null;
  const count = () => {
    const n = Object.values(items).reduce((a, b) => a + b, 0);
    const more = held !== null && n > held;
    held = n;
    for (const el of document.querySelectorAll("[data-cart-pill]")) {
      el.dataset.name ||= el.getAttribute("aria-label");
      el.querySelector("[data-cart-n]").textContent = n || "";
      el.setAttribute("aria-label", n ? `${el.dataset.name}: ${n}` : el.dataset.name);
      el.hidden = !n; // the way to the checkout shows once there is something to pay for
      if (more) {
        el.classList.remove("bump");
        void el.offsetWidth; // a second add bumps again
        el.classList.add("bump");
        el.addEventListener("animationend", () => el.classList.remove("bump"), { once: true });
      }
    }
  };

  // --- Money, as the build writes it (shop.py money, cost and gross) -------------------------------------------
  const round = (x) => Math.round((x + Number.EPSILON) * 100) / 100;
  const money = (amount, sign) => {
    const n = amount.toFixed(2);
    return lang === "de" || lang === "fr" ? `${n.replace(".", ",")} ${sign}` : `${sign}${n}`;
  };
  let data = null;
  let country = null;
  const euro = (usd) => round(usd / data.usdPerEur);
  const cost = (amount) => fill("shop_about", money(amount, "€"));
  const vat = () => data.countries[country] ?? null;
  const gross = (net) => (vat() === null ? net : round(Math.round(net * (100 + vat())) / 100));
  const fill = (key, value) => (say[key] || "").replace("{vat}", value).replace("{price}", value);
  const taxLine = () =>
    vat() === null ? say.shop_tax_none : fill(country === "DE" ? "shop_tax_line" : "shop_tax_other", vat());
  const shipping = (kind) => {
    const net = (data.shipping[kind] || {})[country];
    return net === undefined ? null : gross(euro(net));
  };

  const names = () => {
    let display = null;
    try {
      display = new Intl.DisplayNames([document.documentElement.lang], { type: "region" });
    } catch {
      // The codes stay.
    }
    for (const select of document.querySelectorAll("[data-country]")) {
      for (const option of select.options) {
        if (option.value && display) option.textContent = display.of(option.value);
      }
      select.value = country;
      select.addEventListener("change", () => {
        country = select.value;
        try {
          localStorage.setItem(COUNTRY, country);
        } catch {
          // As above.
        }
        draw();
      });
    }
  };

  // --- The product page ------------------------------------------------------------------------------------------
  const item = document.querySelector("[data-product]");
  const drawProduct = () => {
    const variant = item.querySelector("[data-variant]");
    const it = data.items[variant.value];
    if (!it) return;
    const amount = money(gross(euro(it.price)), "€");
    const [before, ...after] = cost(gross(euro(it.price))).split(amount);
    item.querySelector("[data-total]").replaceChildren(make("small", "", before), amount + after.join(amount));
    item.querySelector("[data-tax]").textContent = taxLine();
    const ship = shipping(it.kind);
    item.querySelector("[data-ship]").textContent =
      ship === null ? say.shop_shipping_none : fill("shop_shipping_line", cost(ship));
  };

  // --- The basket --------------------------------------------------------------------------------------------------
  const cart = document.querySelector("[data-cart]");
  const kinds = {};
  for (const el of document.querySelectorAll("[data-kinds] [data-kind]")) kinds[el.dataset.kind] = el.textContent;
  let gone = false;
  const make = (tag, cls, text) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined) el.textContent = text;
    return el;
  };
  const line = (id, n) => {
    const it = data.items[id];
    const li = make("li", "shop-row");
    const img = make("img");
    img.src = it.src;
    img.alt = "";
    img.width = img.height = 64;
    const what = make("a", "shop-kind", [kinds[it.kind], it.variant].filter(Boolean).join(" · "));
    what.href = `${lang === "en" ? "" : `/${lang}`}/shop/${it.p}/`;
    what.append(make("span", "shop-name", it.name));
    const label = make("label", "shop-n");
    const input = make("input");
    input.setAttribute("aria-label", say.shop_qty);
    input.type = "number";
    input.min = 1;
    input.max = MAX;
    input.value = n;
    input.addEventListener("change", () => {
      items[id] = Math.min(Math.max(parseInt(input.value, 10) || 1, 1), MAX);
      save();
      draw();
    });
    label.append(input);
    const price = make("span", "shop-price", cost(round(gross(euro(it.price)) * n)));
    const remove = make("button", "shop-remove", say.shop_remove);
    remove.type = "button";
    remove.addEventListener("click", () => {
      delete items[id];
      save();
      draw();
    });
    const pic = make("a", "shop-row-pic");
    pic.href = what.href;
    pic.tabIndex = -1;
    pic.append(img);
    li.append(pic, what, label, price, remove);
    return li;
  };
  const goods = () => {
    let sum = 0;
    for (const [id, n] of Object.entries(items)) if (data.items[id]) sum += gross(euro(data.items[id].price)) * n;
    return round(sum);
  };
  const drawer = document.querySelector("[data-drawer]");
  const openDrawer = (id, n) => {
    if (!drawer || !drawer.showModal) return;
    const it = data.items[id];
    const img = make("img");
    img.src = it.src;
    img.alt = "";
    img.width = img.height = 72;
    const what = make("p", "", [it.name, it.variant].filter(Boolean).join(" · "));
    what.append(make("span", "shop-name", `${say.shop_qty}: ${n}`));
    const pic = make("a");
    pic.href = location.pathname;
    pic.addEventListener("click", (ev) => {
      ev.preventDefault();
      drawer.close();
    });
    pic.append(img);
    drawer.querySelector("[data-drawer-item]").replaceChildren(pic, what);
    drawer.querySelector("[data-drawer-sum]").textContent = fill("shop_subtotal", cost(goods()));
    drawer.showModal();
  };
  const drawCart = () => {
    for (const id of Object.keys(items)) {
      if (!data.items[id]) {
        delete items[id];
        gone = true;
        save();
      }
    }
    const list = cart.querySelector("[data-lines]");
    const empty = cart.querySelector("[data-empty]");
    const sums = cart.querySelectorAll("[data-sum]");
    const entries = Object.entries(items);
    list.replaceChildren(...entries.map(([id, n]) => line(id, n)));
    if (gone) list.prepend(make("li", "shop-gone", say.shop_gone));
    empty.hidden = entries.length > 0;
    const resume = cart.querySelector("[data-resume]");
    if (resume) {
      resume.hidden = entries.length > 0 || !sentRead();
      empty.hidden = entries.length > 0 || !resume.hidden;
    }
    for (const sum of sums) sum.hidden = entries.length === 0;
    if (!entries.length) return;
    let ship = 0;
    for (const [id, n] of entries) {
      const it = data.items[id];
      const one = shipping(it.kind);
      ship = one === null || ship === null ? null : ship + one * n;
    }
    const total = goods();
    cart.querySelector("[data-subtotal]").textContent = cost(total);
    cart.querySelector("[data-shipping]").textContent = ship === null ? say.shop_shipping_none : cost(round(ship));
    cart.querySelector("[data-grand]").textContent = cost(ship === null ? total : round(total + ship));
    cart.querySelector("[data-with-ship]").hidden = ship === null;
    cart.querySelector("[data-without-ship]").hidden = ship !== null;
    cart.querySelector("[data-tax]").textContent = `${taxLine()} · ${say.shop_counts}`;
  };

  const draw = () => {
    if (item) drawProduct();
    if (cart) drawCart();
  };

  // --- The hand-over to the checkout -------------------------------------------------------------------------------
  const direct = () => {
    const products = Object.entries(items).map(([id, n]) => `${id}:${n}`).join(",");
    return `${data.shop}/cart/checkout?products=${products}&currency=${data.currency}`;
  };
  const viaApi = async () => {
    const api = "https://storefront-api.fourthwall.com/v1/carts";
    const res = await fetch(`${api}?storefront_token=${encodeURIComponent(data.token)}&currency=${data.currency}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: Object.entries(items).map(([variantId, quantity]) => ({ variantId, quantity })) }),
      referrerPolicy: "origin",
      signal: AbortSignal.timeout ? AbortSignal.timeout(8000) : undefined,
    });
    if (!res.ok) throw new Error(res.status);
    const { id } = await res.json();
    if (!id) throw new Error("no cart");
    return `${data.shop}/checkout/?${new URLSearchParams({ cartCurrency: data.currency, cartId: id })}`;
  };
  const sentRead = () => {
    try {
      const kept = JSON.parse(localStorage.getItem(SENT));
      if (kept && Date.now() - kept.at < SENT_FOR && kept.items && Object.keys(kept.items).length) return kept;
      localStorage.removeItem(SENT);
    } catch {
      // Nothing was set aside.
    }
    return null;
  };
  const setAside = () => {
    try {
      localStorage.setItem(SENT, JSON.stringify({ at: Date.now(), items }));
    } catch {
      return; // Without storage the basket stays where it is.
    }
    items = {};
    save();
  };
  const putBack = () => {
    const kept = sentRead();
    if (!kept) return;
    try {
      localStorage.removeItem(SENT);
    } catch {
      // The copy simply stays.
    }
    for (const [id, n] of Object.entries(kept.items)) items[id] = Math.min((items[id] || 0) + n, MAX);
    save();
    if (data) draw();
  };
  const checkout = async (button) => {
    if (!Object.keys(items).length) return;
    button.disabled = true;
    const label = button.textContent;
    button.textContent = say.shop_leaving;
    let url = direct();
    if (data.token) {
      try {
        url = await viaApi();
      } catch {
        // The direct link stands in.
      }
    }
    // The basket is on its way to the checkout, so it is no longer here: a finished order leaves no full basket behind.
    // Someone who did not finish gets it back with one click (or at once with the Back button).
    setAside();
    location.assign(url);
    // Coming back with the Back button must find a working button, and the basket.
    addEventListener("pageshow", () => { putBack(); button.disabled = false; button.textContent = label; }, { once: true });
  };

  // --- The gallery and its full screen --------------------------------------------------------------------------------
  const gallery = document.querySelector("[data-gallery]");
  const slideTo = (strip, n, how = "smooth") => strip.scrollTo({ left: n * strip.clientWidth, behavior: how });
  const nearest = (strip) => Math.round(strip.scrollLeft / Math.max(strip.clientWidth, 1));
  const keys = (strip) => (ev) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[ev.key];
    if (!step) return;
    ev.preventDefault();
    slideTo(strip, Math.max(0, Math.min(strip.children.length - 1, nearest(strip) + step)));
  };
  const look = () => {
    if (!gallery) return;
    const strip = gallery.querySelector(".shop-slides");
    const thumbs = [...gallery.querySelectorAll("[data-go]")];
    let box = null;
    let big = null;
    const mark = (n) => thumbs.forEach((t, i) => (i === n ? t.setAttribute("aria-current", "true") : t.removeAttribute("aria-current")));
    strip.addEventListener("scroll", () => mark(nearest(strip)), { passive: true });
    strip.addEventListener("keydown", keys(strip));
    for (const thumb of thumbs) thumb.addEventListener("click", () => slideTo(strip, Number(thumb.dataset.go)));
    const open = (n) => {
      if (!box) {
        box = make("dialog", "shop-zoom");
        const close = make("button", "shop-zoom-close", "×");
        close.type = "button";
        close.setAttribute("aria-label", say.shop_close);
        close.addEventListener("click", () => box.close());
        big = make("div", "shop-zoom-slides");
        for (const img of strip.querySelectorAll("img")) {
          const slide = make("div", "shop-zoom-slide");
          const copy = img.cloneNode();
          copy.loading = "lazy";
          slide.append(copy);
          slide.addEventListener("click", () => slide.classList.toggle("is-near")); // a press looks closer
          big.append(slide);
        }
        box.append(close, big);
        box.addEventListener("keydown", keys(big));
        box.addEventListener("close", () => slideTo(strip, nearest(big), "instant"));
        document.body.append(box);
      }
      box.showModal();
      for (const slide of big.children) slide.classList.remove("is-near");
      slideTo(big, n, "instant");
    };
    for (const slide of strip.querySelectorAll("[data-zoom]")) {
      slide.addEventListener("click", (ev) => {
        if (!window.HTMLDialogElement) return;
        ev.preventDefault();
        open(Number(slide.dataset.zoom));
      });
    }
  };

  // --- The cards' pictures --------------------------------------------------------------------------------------------
  const carousels = [...document.querySelectorAll("[data-carousel]")].map((box) => {
    const track = box.querySelector(".shop-track");
    const dots = box.querySelector(".shop-dots");
    const arrows = [...box.querySelectorAll("[data-step]")];
    const shown = () => [...track.children].filter((x) => !x.hidden);
    const at = () => Math.min(shown().length - 1, Math.round(track.scrollLeft / Math.max(track.clientWidth, 1)));
    const mark = () => {
      const n = at();
      shown().forEach((x, i) => (x.tabIndex = i === n ? 0 : -1));
      [...dots.children].forEach((d, i) => d.classList.toggle("is-on", i === n));
      arrows.forEach((a) => (a.disabled = Number(a.dataset.step) < 0 ? n <= 0 : n >= shown().length - 1));
    };
    const reset = () => {
      const many = shown().length > 1;
      dots.replaceChildren(...(many ? shown().map(() => document.createElement("i")) : []));
      arrows.forEach((a) => (a.hidden = !many));
      track.scrollLeft = 0;
      mark();
    };
    track.addEventListener("scroll", mark, { passive: true });
    for (const a of arrows) a.addEventListener("click", () => slideTo(track, at() + Number(a.dataset.step)));
    reset();
    return reset;
  });

  // --- The filters: every choice must hold ------------------------------------------------------------------------------
  const filters = () => {
    const form = document.querySelector("[data-filter]");
    if (!form) return;
    const selects = [...form.querySelectorAll("select")];
    const clear = form.querySelector("[type=reset]");
    // The bar stays under the navigation: its real height (one row, or two with "show everything") goes to the page's
    // CSS, so anchors land below it.
    const bar = form.closest(".shop-bar");
    // The navigation's own height is read too (a wide window's sections can wrap to two lines); CSS holds the same
    // values as the fallback before this runs.
    const nav = document.querySelector(".sitebar");
    // Docked = the bar is stuck under the navigation: a 1px sentinel just above it has gone up behind the navigation's
    // bottom edge. An IntersectionObserver says so (no scroll handler); it is made again when that edge moves.
    let sentinel = null;
    let watch = null;
    let edge = -1;
    const dock = () => {
      if (!bar || !window.IntersectionObserver) return;
      if (!sentinel) {
        sentinel = document.createElement("div");
        sentinel.className = "shop-bar-sentinel";
        sentinel.setAttribute("aria-hidden", "true");
        bar.parentNode.insertBefore(sentinel, bar);
      }
      if (watch) watch.disconnect();
      const top = Math.round(edge);
      watch = new IntersectionObserver(
        (entries) => {
          const e = entries[entries.length - 1];
          const docked = !e.isIntersecting && e.boundingClientRect.top < top && getComputedStyle(bar).position === "sticky";
          bar.classList.toggle("is-docked", docked);
          document.documentElement.classList.toggle("shop-docked", docked);
        },
        { rootMargin: `-${top}px 0px 0px 0px`, threshold: 0 },
      );
      watch.observe(sentinel);
    };
    const measure = () => {
      const root = document.documentElement.style;
      if (bar) root.setProperty("--shop-bar-h", bar.offsetHeight + "px");
      let top = 0;
      if (nav) {
        const st = getComputedStyle(nav);
        if (st.position === "sticky") top = (parseFloat(st.top) || 0) + nav.getBoundingClientRect().height;
        root.setProperty("--shop-top", top + "px");
      }
      if (top !== edge) {
        edge = top;
        dock();
      }
    };
    if (bar && window.ResizeObserver) {
      const ro = new ResizeObserver(measure);
      ro.observe(bar);
      if (nav) ro.observe(nav);
      addEventListener("resize", measure);
      addEventListener("orientationchange", measure);
    }
    measure();
    const cards = [...document.querySelectorAll(".shop-card")];
    const filed = Object.assign({}, ...cards.map((c) => JSON.parse(c.dataset.filed)));
    const has = (id, tags) => tags.every((t) => filed[id].includes(t));
    const chosen = () => selects.map((s) => s.value).filter(Boolean);
    const local = (tags) => Object.keys(filed).filter((id) => has(id, tags));
    // The database answers (infra/shop/); without it, or when it is behind this page, the page answers itself.
    const ask = async (tags) => {
      try {
        const query = tags.map((t) => `tag=${encodeURIComponent(t)}`).join("&");
        const res = await fetch(`/shop/api/find?${query}`, { signal: AbortSignal.timeout ? AbortSignal.timeout(2500) : undefined, credentials: "omit" });
        const found = await res.json();
        if (res.ok && found.v === form.dataset.version && Array.isArray(found.ids)) return found.ids;
      } catch {
        // The page's own answer stands in.
      }
      return local(tags);
    };
    let turn = 0;
    const apply = async () => {
      const mine = ++turn;
      const tags = chosen();
      const ids = new Set(tags.length ? await ask(tags) : Object.keys(filed));
      if (mine !== turn) return; // a later choice overtook this one
      for (const card of cards) {
        for (const el of card.querySelectorAll("[data-p]")) el.hidden = !ids.has(el.dataset.p);
        card.hidden = !card.querySelector(".shop-rows li:not([hidden])");
      }
      document.querySelector("[data-none]").hidden = cards.some((c) => !c.hidden);
      clear.hidden = !tags.length;
      for (const select of selects) {
        const rest = selects.filter((s) => s !== select).map((s) => s.value).filter(Boolean);
        for (const option of select.options) option.disabled = Boolean(option.value) && !local([...rest, option.value]).length;
        select.classList.toggle("is-set", Boolean(select.value));
      }
      for (const reset of carousels) reset();
      const url = new URL(location.href);
      for (const s of selects) s.value ? url.searchParams.set(s.name, s.value) : url.searchParams.delete(s.name);
      history.replaceState(history.state, "", url);
    };
    const asked = new URLSearchParams(location.search);
    // The band's site links to /shop/#latent-heinzels: its things are spread over the gallery, so the filter shows them.
    if (!asked.has("who") && location.hash === "#latent-heinzels") asked.set("who", "latent-heinzels");
    for (const s of selects) {
      const value = asked.get(s.name);
      if (value && [...s.options].some((o) => o.value === value)) s.value = value;
      s.addEventListener("change", apply);
    }
    form.addEventListener("submit", (ev) => ev.preventDefault());
    form.addEventListener("reset", () => setTimeout(apply));
    if (chosen().length) apply();
    else for (const select of selects) select.value = "";
  };

  const start = async () => {
    look();
    filters();
    count();
    if (!item && !cart) return;
    const res = await fetch("/shop/catalog.json?v=20261214a");
    data = await res.json();
    let kept = null;
    try {
      kept = localStorage.getItem(COUNTRY);
    } catch {
      // As above.
    }
    country = kept !== null && (kept === "" || kept in data.countries) ? kept : lang === "fr" ? "FR" : "DE";
    names();
    if (item) {
      item.querySelector("[data-variant]").addEventListener("change", drawProduct);
      item.querySelector("[data-add]").addEventListener("click", () => {
        const id = item.querySelector("[data-variant]").value;
        const n = Math.min(Math.max(parseInt(item.querySelector("[data-qty]").value, 10) || 1, 1), MAX);
        items[id] = Math.min((items[id] || 0) + n, MAX);
        save();
        item.querySelector("[data-added]").textContent = say.shop_added;
        openDrawer(id, n);
      });
    }
    for (const button of document.querySelectorAll("[data-resume-go]")) button.addEventListener("click", putBack);
    for (const button of document.querySelectorAll("[data-checkout]")) {
      button.addEventListener("click", (ev) => checkout(ev.currentTarget));
    }
    drawer?.querySelector("[data-keep]").addEventListener("click", () => drawer.close());
    drawer?.addEventListener("click", (ev) => ev.target === drawer && drawer.close()); // the dark around it
    draw();
  };

  addEventListener("storage", (ev) => {
    if (ev.key !== KEY) return;
    items = read();
    count();
    if (data) draw();
  });
  start();
})();
