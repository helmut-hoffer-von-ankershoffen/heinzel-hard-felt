// "Become a friend": the small felt button at the foot of every page, beside "Listen", and the same four ways once more
// at the end of an article (build.py, friend_ways). Without script the button is a plain fold-out. With it: a mouse
// opens it by resting on it, a finger or a key by a press; "Send it to a friend" opens the system's share sheet with a
// sentence, or copies sentence and link where there is none. This button and the small player beside it come only when
// somebody reads (`html.stay`, below). Nothing is stored and nobody is asked anything. Counting is not done here: a
// press is marked with data-friend and data-friend-at, and opening is told by the event "hardfelt:friend", for whoever
// counts.
(() => {
  "use strict";
  const box = document.querySelector("details.friend");
  if (!box) return;
  const summary = box.querySelector("summary");
  const mouse = matchMedia("(hover: hover) and (pointer: fine)");
  let timer = 0;
  let held = false; // opened by a press: it stays until a press closes it

  const tell = how => document.dispatchEvent(new CustomEvent("hardfelt:friend", { detail: { what: "open", at: "foot", how } }));
  function open(how) {
    clearTimeout(timer);
    if (box.open) return;
    box.open = true;
    tell(how);
  }
  function close(focus) {
    clearTimeout(timer);
    held = false;
    box.open = false;
    if (focus) summary.focus({ preventScroll: true });
  }

  summary.addEventListener("click", event => {
    event.preventDefault();
    if (box.open && held) close();
    else { held = true; open("press"); }
  });
  box.addEventListener("pointerenter", event => {
    if (event.pointerType !== "mouse" || !mouse.matches) return;
    clearTimeout(timer);
    timer = setTimeout(() => open("hover"), 90);
  });
  box.addEventListener("pointerleave", event => {
    if (event.pointerType !== "mouse" || held) return;
    clearTimeout(timer);
    timer = setTimeout(() => close(), 320); // a hand that slips off for a moment does not lose it
  });
  document.addEventListener("pointerdown", event => { if (box.open && !box.contains(event.target)) close(); });
  document.addEventListener("keydown", event => { if (event.key === "Escape" && box.open) close(box.contains(document.activeElement)); });
  box.addEventListener("focusout", event => { if (box.open && event.relatedTarget && !box.contains(event.relatedTarget)) close(); });

  // ----- to a friend: a sentence and this page's own address -----
  const page = document.querySelector('link[rel="canonical"]')?.href || location.href.split("#")[0];
  const url = `${page}?utm_source=friend`; // one word, so that we see how many a friend has brought
  const title = document.querySelector(".post-title")?.textContent.trim() || document.title;
  const about = document.querySelector('meta[name="description"]')?.content || "";
  const text = document.querySelector("article[data-send]")?.dataset.send || about.split(/(?<=[^\d][.!?…])\s+|(?<=[。！？])/)[0];
  for (const button of document.querySelectorAll("button[data-friend='share']")) {
    button.hidden = false;
    const label = button.querySelector("b");
    const word = label.textContent;
    const copy = () => (navigator.clipboard?.writeText ? navigator.clipboard.writeText(`${text} ${url}`) : Promise.reject(new Error("no clipboard")))
      .then(() => JSON.parse(button.dataset.strings).done, () => page.replace(/^https:\/\//, ""))
      .then(said => { label.textContent = said; setTimeout(() => { label.textContent = word; }, 2600); });
    button.addEventListener("click", () => {
      if (typeof navigator.share !== "function") { copy(); return; }
      navigator.share({ title, text, url }).catch(error => { if (error?.name !== "AbortError") copy(); });
    });
  }

  // ----- when the two small buttons are there -----
  // On an article once a quarter of its text has been read, on another page after one screen; never in the first screen,
  // not while the consent question is open (html.asking) and not while the question at the end is on the screen.
  const root = document.documentElement;
  const body = document.querySelector("article.post .post-body");
  const end = document.querySelector(".friend-end");
  let reached = false;
  let due = 0;
  function look() {
    due = 0;
    const high = innerHeight;
    if (!reached) {
      const box = body?.getBoundingClientRect();
      reached = box?.height
        ? (high - box.top) / box.height >= 0.25 && scrollY > 0
        : scrollY >= Math.min(high, root.scrollHeight - high - 60); // a page shorter than two screens: at its foot
    }
    const first = scrollY < Math.min(high * 0.6, root.scrollHeight - high - 60);
    const foot = end?.getBoundingClientRect();
    const asked = !!foot?.height && foot.top < high && foot.bottom > 0;
    root.classList.toggle("stay", reached && !first && !asked && !root.classList.contains("asking"));
  }
  const soon = () => { due ||= requestAnimationFrame(look); };
  addEventListener("scroll", soon, { passive: true });
  addEventListener("resize", soon);
  addEventListener("load", soon);
  document.addEventListener("hardfelt:consent", () => setTimeout(look)); // analytics.js closes the question after it tells
  look();
})();
