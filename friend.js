// "Become a friend": the small felt button at the foot of every page, beside "Listen", and the same four ways once more
// at the end of an article (build.py, friend_ways). Without script the button is a plain fold-out. With it: a mouse
// opens it by resting on it, a finger or a key by a press; "Send it to a friend" opens the system's share sheet with a
// sentence, or copies sentence and link where there is none; the letter's button opens Substack's form in place. This button and the small player beside it come only when
// somebody reads (`html.stay`, below). Nothing is stored and nobody is asked anything. Counting is not done here: a
// press is marked with data-friend and data-friend-at, and opening and a heart are told by the event "hardfelt:friend", for
// whoever counts.
(() => {
  "use strict";
  const box = document.querySelector("details.friend");
  if (!box) return;
  const summary = box.querySelector("summary");
  const mouse = matchMedia("(hover: hover) and (pointer: fine)");
  let timer = 0;
  let held = false; // opened by a press: it stays until a press closes it

  const say = detail => document.dispatchEvent(new CustomEvent("hardfelt:friend", { detail }));
  const line = box.querySelector(".friend-in > p");
  const usual = line.textContent;
  function open(how) {
    clearTimeout(timer);
    line.textContent = how === "heart" ? box.dataset.thanks : usual;
    if (box.open) return;
    box.open = true;
    say({ what: "open", at: "foot", how });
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
  document.addEventListener("pointerdown", event => { if (box.open && !box.contains(event.target) && !event.target.closest?.(".heart")) close(); });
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
    const words = JSON.parse(button.dataset.strings);
    let back = 0;
    const done = () => {
      button.style.minHeight = `${button.offsetHeight}px`; // it keeps its shape while it says so
      label.textContent = words.done;
      clearTimeout(back);
      back = setTimeout(() => { label.textContent = word; }, 2600);
    };
    // The clipboard may refuse, or never answer, inside another app's browser: then the address stands there, selected.
    const field = () => {
      const row = button.closest(".fw") || button.parentNode;
      let box_ = row.querySelector(".fw-copy");
      if (!box_) {
        box_ = document.createElement("div");
        box_.className = "fw-copy";
        const input = document.createElement("input");
        input.readOnly = true;
        input.value = url;
        input.setAttribute("aria-label", word);
        const press = document.createElement("button");
        press.type = "button";
        press.textContent = words.copy;
        press.addEventListener("click", () => {
          input.focus({ preventScroll: true });
          input.setSelectionRange(0, url.length);
          let ok = false;
          try { ok = document.execCommand("copy"); } catch { /* it stays selected: the reader's own copy works */ }
          if (ok) { done(); press.textContent = words.done; }
        });
        box_.append(input, press);
        row.append(box_);
      }
      const input = box_.querySelector("input");
      input.focus({ preventScroll: true });
      input.setSelectionRange(0, url.length);
    };
    const copy = () => new Promise((yes, no) => {
      setTimeout(no, 900);
      if (navigator.clipboard?.writeText) navigator.clipboard.writeText(`${text} ${url}`).then(yes, no); else no();
    }).then(done, field);
    button.addEventListener("click", () => {
      if (typeof navigator.share !== "function") { copy(); return; }
      navigator.share({ title, text, url }).catch(error => { if (error?.name !== "AbortError") copy(); });
    });
  }

  // ----- the letter: Substack's own form in place -----
  // The frame is made at the press and never before: until then nothing of Substack is loaded. A press with a modifier key
  // or the middle button, a page without script and the small link under the form lead to Substack's page, as ever.
  const said = JSON.parse(box.dataset.formStrings);
  for (const link of document.querySelectorAll("a[data-friend='newsletter']")) {
    let made = null;
    link.addEventListener("click", event => {
      if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      if (link.closest(".friend")) held = true; // the card stays while somebody types
      if (made) { made.querySelector("iframe, a").focus({ preventScroll: true }); return; }
      const row = link.closest(".fw");
      made = document.createElement("div");
      made.className = "fw-form";
      const line_ = document.createElement("p");
      line_.textContent = said.say;
      const frame = document.createElement("iframe");
      frame.title = said.title;
      frame.width = "100%";
      const own = document.createElement("a");
      own.href = link.href;
      own.rel = "noopener";
      own.textContent = `${said.own} \u2197\uFE0E`;
      made.append(line_, frame, own);
      if (row) { row.classList.add("typing"); link.after(made); } else (link.closest(".keep-row") || link).after(made);
      link.setAttribute("aria-expanded", "true");
      // It answers within four seconds, or the plain link takes the frame's place.
      const late = setTimeout(() => { frame.remove(); own.classList.add("alone"); own.focus({ preventScroll: true }); }, 4000);
      frame.addEventListener("load", () => {
        clearTimeout(late);
        frame.focus({ preventScroll: true });
        const card = link.closest(".friend-in");
        if (card) card.scrollTop = card.scrollHeight; // a small phone: the field is what counts
        say({ what: "form", at: link.dataset.friendAt || "foot" });
      }, { once: true });
      frame.src = box.dataset.form;
      made.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    });
  }

  // ----- which way is the large one -----
  // Where somebody comes from is where he follows most easily: from Instagram or YouTube that way is the large button, for
  // everybody else, in every language, the letter. Then "Follow us" and why stand above it, and the letter comes second,
  // smaller, with its own words. The large one is always the first in its `.fw` and has the class `fw-letter`. stats.js
  // knows where from; it runs after this script. The Shorts have an order of their own (shorts.js) for the question at
  // their end.
  const NAMES = { instagram: "Instagram", youtube: "YouTube" };
  function enlarge(ways, name) {
    const way = ways.querySelector(`[data-friend='${name}']`);
    const letter = ways.querySelector(".fw-letter");
    if (!way || !letter || way === letter || !box.dataset.call) return; // all of it or nothing: never a torn row
    const after = [letter, ways.querySelector(".fw-note")]; // what a press on the letter opens stays under it
    const asks = ways.closest(".friend-end");
    if (asks) {
      const call = document.createElement("h2");
      call.textContent = box.querySelector(".friend-call").textContent;
      ways.before(call, ways.querySelector(".fw-why"));
      ways.querySelector(".fw-or").remove(); // "Or follow us": here that comes first
      after.unshift(...asks.querySelectorAll(":scope > h2:not(:has(+ .fw-why)), :scope > p:not(.fw-why)")); // the letter's own two lines
    }
    letter.classList.remove("fw-letter");
    ways.append(...after.filter(Boolean));
    way.classList.add("fw-letter");
    way.querySelector("b").textContent = box.dataset.call.replace("{way}", NAMES[name]);
    ways.prepend(way);
  }
  document.addEventListener("DOMContentLoaded", () => {
    const name = window.hfStats?.from;
    if (!NAMES[name]) return;
    for (const ways of document.querySelectorAll(".friend-in .fw, article.post[data-article] .friend-end .fw")) enlarge(ways, name);
  });

  // ----- the article's heart -----
  // One count per article on /likes, the same in every language. That I gave it stays in this browser, in the one entry the
  // Shorts keep theirs in (shorts.js): read again before every change, so that neither wipes the other's.
  const hearts = [...document.querySelectorAll(".heart[data-key]")];
  if (hearts.length && window.fetch) {
    const LIKED = "hardfelt-liked";
    const key = hearts[0].dataset.key;
    const kept = () => { try { return JSON.parse(localStorage.getItem(LIKED)) || {}; } catch { return {}; } };
    let mine = !!kept()[key];
    let count = 0;
    let thanked = false; // whoever gives it is asked once, no more
    const show = () => {
      for (const heart of hearts) {
        heart.hidden = false;
        heart.setAttribute("aria-pressed", String(mine));
        const number = heart.querySelector(".heart-n");
        if (number) number.textContent = count > 0 ? String(count) : "";
      }
    };
    const take = answer => { if (typeof answer?.likes === "number") { count = answer.likes; show(); } };
    show();
    fetch("/likes", { credentials: "omit" }).then(r => (r.ok ? r.json() : null)).then(d => take({ likes: d?.likes?.[key] })).catch(() => {});
    for (const heart of hearts) heart.addEventListener("click", () => {
      mine = !mine;
      const all = kept();
      if (mine) all[key] = 1; else delete all[key];
      try { localStorage.setItem(LIKED, JSON.stringify(all)); } catch { /* private mode: not kept */ }
      count = Math.max(0, count + (mine ? 1 : -1));
      show();
      say({ what: "heart", on: mine });
      fetch(`/likes/${key}`, { method: "POST", body: mine ? "on" : "off", credentials: "omit" })
        .then(r => (r.ok ? r.json() : null)).then(take).catch(() => {}); // no answer: it is given all the same
      if (!mine || thanked) { if (box.open && !mine) close(); return; }
      thanked = true;
      const asked = heart.closest(".friend-end");
      if (asked) { // the ways stand here already: the question alone changes
        asked.querySelector("h2").textContent = box.dataset.thanks;
        say({ what: "open", at: "end", how: "heart" });
      } else {
        held = true;
        open("heart");
      }
    });
  }

  // ----- when the two small buttons are there -----
  // On an article once a quarter of its text has been read, on another page after one screen; never in the first screen,
  // not while the consent question is open (html.asking) and not while the question at the end is on the screen. In an
  // article on a narrow screen, where they would lie on the text, only while the reader goes back up a little (or uses the
  // Tab key): reading on takes them away, looking for something brings them.
  const root = document.documentElement;
  const body = document.querySelector("article.post .post-body");
  const end = document.querySelector(".friend-end");
  const narrow = matchMedia("(max-width: 1099px)");
  let reached = false;
  let due = 0;
  let turn = scrollY; // where the reader last turned round
  let up = false;
  function look() {
    due = 0;
    const high = innerHeight;
    if (up ? scrollY < turn : scrollY > turn) turn = scrollY;
    else if (Math.abs(scrollY - turn) > (up ? 12 : 32)) { up = !up; turn = scrollY; }
    if (!reached) {
      const box = body?.getBoundingClientRect();
      reached = box?.height
        ? (high - box.top) / box.height >= 0.25 && scrollY > 0
        : scrollY >= Math.min(high, root.scrollHeight - high - 60); // a page shorter than two screens: at its foot
    }
    const first = scrollY < Math.min(high * 0.6, root.scrollHeight - high - 60);
    const foot = end?.getBoundingClientRect();
    const asked = !!foot?.height && foot.top < high && foot.bottom > 0;
    root.classList.toggle("aside", asked); // the consent question steps aside, unanswered: it lay on the buttons of this one
    root.classList.toggle("stay", reached && (up || !body || !narrow.matches) && !first && !asked && !root.classList.contains("asking"));
  }
  const soon = () => { due ||= requestAnimationFrame(look); };
  addEventListener("scroll", soon, { passive: true });
  addEventListener("resize", soon);
  addEventListener("load", soon);
  addEventListener("keydown", event => { if (event.key === "Tab" && !up) { up = true; turn = scrollY; look(); } });
  document.addEventListener("hardfelt:consent", () => setTimeout(look)); // analytics.js closes the question after it tells
  look();
})();
