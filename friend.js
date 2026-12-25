// "Become a friend": the small felt button at the foot of every page, beside "Listen", and the same four ways once more
// at the end of an article (build.py, friend_ways). Without script the button is a plain fold-out. With it: a mouse
// opens it by resting on it, a finger or a key by a press; "Send it to a friend" opens the system's share sheet, or
// copies the link where there is none; and once, when a reader comes to the end of a text, the button nods.
// Nothing is stored and nobody is asked anything. Counting is not done here: a press is marked with data-friend and
// data-friend-at, and opening is told by the event "hardfelt:friend", for whoever counts.
(() => {
  "use strict";
  const box = document.querySelector("details.friend");
  if (!box) return;
  const summary = box.querySelector("summary");
  const mouse = matchMedia("(hover: hover) and (pointer: fine)");
  const still = matchMedia("(prefers-reduced-motion: reduce)");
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

  // ----- to a friend: this page's own address and title -----
  const page = document.querySelector('link[rel="canonical"]')?.href || location.href.split("#")[0];
  const url = `${page}?utm_source=friend`; // one word, so that we see how many a friend has brought
  const title = document.querySelector(".post-title")?.textContent.trim() || document.title;
  for (const button of document.querySelectorAll("button[data-friend='share']")) {
    button.hidden = false;
    const label = button.querySelector("b");
    const word = label.textContent;
    const copy = () => (navigator.clipboard?.writeText ? navigator.clipboard.writeText(url) : Promise.reject(new Error("no clipboard")))
      .then(() => JSON.parse(button.dataset.strings).done, () => page.replace(/^https:\/\//, ""))
      .then(text => { label.textContent = text; setTimeout(() => { label.textContent = word; }, 2600); });
    button.addEventListener("click", () => {
      if (typeof navigator.share !== "function") { copy(); return; }
      navigator.share({ title, url }).catch(error => { if (error?.name !== "AbortError") copy(); });
    });
  }

  // ----- the end of a text: it nods once -----
  const end = document.querySelector(".friend-end");
  if (end && !still.matches && "IntersectionObserver" in window) {
    const text = document.querySelector(".post-body");
    const eye = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting || entry.boundingClientRect.bottom < innerHeight) || box.open) return;
      eye.disconnect();
      box.classList.add("nods");
      box.addEventListener("animationend", () => box.classList.remove("nods"), { once: true });
    });
    const last = text?.lastElementChild;
    if (last) eye.observe(last);
  }
})();
