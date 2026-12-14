// The basket's red pill on every page that is not the shop's: shown while the basket in this browser's own storage
// holds something, or while a basket set aside at the checkout (24 hours) can still be put back. It runs right after
// a pill in the markup, before the first paint, so nothing moves. It reads storage only: no network, no cookie.
(() => {
  const els = [...document.querySelectorAll("[data-cart-fab]")]; // the line of sections, and the Shorts' own top bar
  const first = !window.hardfeltCartBadge;
  window.hardfeltCartBadge = true;
  const total = () => {
    try {
      const kept = JSON.parse(localStorage.getItem("hardfelt-cart"));
      let n = 0;
      for (const v of Object.values((kept && kept.items) || {})) if (Number.isInteger(v) && v > 0) n += Math.min(v, 10);
      return n;
    } catch {
      return 0;
    }
  };
  const resumable = () => {
    try {
      const kept = JSON.parse(localStorage.getItem("hardfelt-sent"));
      return !!(kept && Date.now() - kept.at < 24 * 60 * 60 * 1000 && kept.items && Object.keys(kept.items).length);
    } catch {
      return false;
    }
  };
  const draw = () => {
    const n = total();
    const live = [...document.querySelectorAll("[data-cart-fab]")];
    for (const el of live) {
      el.hidden = !n && !resumable();
      el.querySelector("[data-cart-n]").textContent = n || "";
      el.setAttribute("aria-label", n === 0 ? el.dataset.none : n === 1 ? el.dataset.one : el.dataset.many.replace("{n}", n));
    }
  };
  draw();
  if (first && els.length) {
    addEventListener("storage", draw); // another tab added, removed or sent the basket
    addEventListener("pageshow", draw); // back and forward restore a page as it was
  }
})();
