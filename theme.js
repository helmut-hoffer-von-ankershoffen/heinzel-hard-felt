// Light paper by default. Dark only when the reader presses the switch at the top; the choice is kept here.
// Without this script the page is light. Nothing is sent anywhere.
(() => {
  const KEY = "hardfelt-theme";
  const root = document.documentElement;
  let kept = null;
  try {
    kept = localStorage.getItem(KEY);
  } catch {
    // No storage: the choice lasts for this page only.
  }
  if (kept === "light" || kept === "dark") root.dataset.theme = kept;
  root.classList.add("js");

  // Whoever comes from outside (a post, a search, an app that names nothing) finds "The facts, briefly" open; who comes from
  // another page of ours finds it closed. Decided while the page is still being read, so nothing moves afterwards.
  let before = "";
  try {
    before = new URL(document.referrer).hostname;
  } catch {
    // Nobody says where from: outside.
  }
  if (before !== location.hostname && !/(^|\.)hard-felt\.com$/.test(before)) {
    const reading = new MutationObserver(() => {
      const brief = document.querySelector("details.brief");
      if (!brief) return;
      brief.open = true;
      reading.disconnect();
    });
    reading.observe(root, { childList: true, subtree: true });
    document.addEventListener("DOMContentLoaded", () => reading.disconnect());
  }

  // The browser bar takes the paper's colour of the theme in use (data-light and data-dark on the meta tag).
  function paint() {
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", meta.dataset[current()] || meta.content);
  }
  paint();

  function current() {
    return root.dataset.theme === "dark" ? "dark" : "light";
  }

  // The top bar's stamp links to the change list at the foot of the front page: open it when the link lands there.
  function openChanges() {
    if (location.hash !== "#changed-when") return;
    const more = document.querySelector("#changed-when details");
    if (more) more.open = true;
  }
  window.addEventListener("hashchange", openChanges);
  document.addEventListener("DOMContentLoaded", openChanges);

  // A link to one article's judgment (Benchmark page, #<slug>) opens that fold-out and scrolls to it.
  function openJudgment() {
    const id = decodeURIComponent(location.hash.slice(1));
    const box = id && document.getElementById(id);
    if (!box || !box.matches("details.score-detail")) return;
    box.open = true;
    box.scrollIntoView();
  }
  window.addEventListener("hashchange", openJudgment);
  document.addEventListener("DOMContentLoaded", openJudgment);

  document.addEventListener("DOMContentLoaded", () => {
    const button = document.querySelector(".theme-switch");
    if (!button) return;
    const label = () => button.setAttribute("aria-pressed", String(current() === "dark"));
    label();
    button.addEventListener("click", () => {
      const next = current() === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      paint();
      try {
        localStorage.setItem(KEY, next);
      } catch {
        // As above.
      }
      label();
    });
  });

  // The sections are one line. Where a phone cannot hold it, the line scrolls: the page in view is brought into
  // sight, and an edge with more behind it fades.
  document.addEventListener("DOMContentLoaded", () => {
    const nav = document.querySelector(".sitenav");
    if (!nav) return;
    const fade = () => {
      nav.classList.toggle("more-left", nav.scrollLeft > 1);
      nav.classList.toggle("more-right", nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 1);
    };
    // On the shop's pages the basket takes room in the line: the last sections step back, whole, until the rest
    // fit, so no word is ever cut (the footer and the front page hold them all).
    const basket = nav.parentElement.querySelector(".nav-basket");
    const fit = () => {
      if (!basket || basket.matches(".nav-basket-fab")) return; // elsewhere the line scrolls and keeps every section
      const links = [...nav.querySelectorAll("a")];
      for (const a of links) a.classList.remove("nav-cut");
      const spare = links.filter((a) => !a.matches('.nav-home, [aria-current="page"], [href$="/shop/"]')).reverse();
      while (nav.scrollWidth > nav.clientWidth + 1 && spare.length) spare.shift().classList.add("nav-cut");
    };
    if (basket) new MutationObserver(() => { if (basket.matches(".nav-basket-fab")) show(); else { fit(); fade(); } }).observe(basket, { attributes: true, attributeFilter: ["hidden"] });
    const show = () => {
      fit();
      const on = nav.querySelector('[aria-current="page"]');
      nav.scrollLeft = 0; // from the start, unless the page in view is then out of sight (behind the fade)
      if (on && nav.scrollWidth > nav.clientWidth && on.getBoundingClientRect().right > nav.getBoundingClientRect().right - 28) {
        const a = on.getBoundingClientRect(), n = nav.getBoundingClientRect();
        nav.scrollLeft += a.left + a.width / 2 - (n.left + n.width / 2);
      }
      fade();
    };
    nav.addEventListener("scroll", fade, { passive: true });
    window.addEventListener("resize", show);
    window.addEventListener("load", show);
    show();
  });
})();
