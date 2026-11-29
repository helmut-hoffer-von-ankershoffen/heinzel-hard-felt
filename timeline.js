// The timeline, made explorable: tag toggles, a text filter, folding, keys, deep links and the current month on the
// overview, and the order (newest first by default; ?order=asc or the toggle turns it round, and the choice is
// remembered in this browser). Without this script the page is a complete list, newest first, and the overview's
// months are plain links. No libraries, nothing fetched, nothing sent anywhere.
(() => {
  const root = document.querySelector(".tl");
  if (!root) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const say = (key, n, total) => (root.dataset[key] || "").replace("{n}", n).replace("{total}", total);
  const fold = (s) => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");

  const events = [...root.querySelectorAll(".tl-event")].map((li) => {
    const id = li.id.slice(2);
    const detail = li.querySelector(".tl-detail");
    const anchor = li.querySelector(".tl-anchor");
    // The headline becomes the button that opens the entry; a small link keeps the entry's address.
    const button = document.createElement("button");
    button.type = "button";
    button.className = "tl-toggle";
    button.setAttribute("aria-expanded", "false");
    button.setAttribute("aria-controls", detail.id);
    button.textContent = anchor.textContent;
    const perma = document.createElement("a");
    perma.className = "tl-perma";
    perma.href = `#${li.id}`;
    perma.setAttribute("aria-label", root.dataset.perma || "Link");
    perma.textContent = "#";
    anchor.replaceWith(button);
    button.after(perma);
    detail.hidden = true;
    return {
      li,
      id,
      button,
      detail,
      month: li.closest(".tl-month"),
      tags: (li.dataset.tags || "").split(" ").filter(Boolean),
      covered: li.classList.contains("is-covered"),
      words: fold(li.textContent),
      dot: root.querySelector(`.ov-dot[data-id="${CSS.escape(id)}"]`),
    };
  });
  const byId = new Map(events.map((e) => [e.id, e]));
  const months = [...root.querySelectorAll(".tl-month")];
  const years = [...root.querySelectorAll(".tl-year")];

  const controls = root.querySelector(".tl-controls");
  const q = root.querySelector(".tl-q");
  const tagButtons = [...root.querySelectorAll(".tl-tag")];
  const coveredButton = root.querySelector(".tl-covered-only");
  const status = root.querySelector(".tl-status");
  const clearButton = root.querySelector(".tl-clear");
  const foldButton = root.querySelector(".tl-fold");
  const select = root.querySelector(".tl-month-select");
  const empty = root.querySelector(".tl-empty");
  controls.hidden = false;
  root.classList.add("tl-js");

  const state = { tags: new Set(), words: [], covered: false };

  // Order: the list is built newest first; turning it round reverses years, months and events in place.
  const list = root.querySelector(".tl-list");
  const orderButtons = [...root.querySelectorAll(".tl-order")];
  let order = "desc";
  function flip() {
    for (const y of [...list.querySelectorAll(":scope > .tl-year")].reverse()) list.append(y);
    for (const y of years) for (const m of [...y.querySelectorAll(":scope > .tl-month")].reverse()) y.append(m);
    for (const ol of root.querySelectorAll(".tl-events")) for (const li of [...ol.children].reverse()) ol.append(li);
    events.reverse();
    months.reverse();
  }
  function setOrder(next, remember) {
    if (next !== "asc") next = "desc";
    if (next !== order) {
      flip();
      order = next;
    }
    for (const b of orderButtons) b.setAttribute("aria-pressed", String(b.dataset.order === order));
    if (!remember) return;
    try {
      localStorage.setItem("hardfelt-tl-order", order);
    } catch (e) {}
    const url = new URL(location.href);
    if (order === "asc") url.searchParams.set("order", "asc");
    else url.searchParams.delete("order");
    history.replaceState(history.state, "", url);
  }
  for (const b of orderButtons) b.addEventListener("click", () => setOrder(b.dataset.order, true));
  let wanted = new URLSearchParams(location.search).get("order");
  if (!wanted) {
    try {
      wanted = localStorage.getItem("hardfelt-tl-order");
    } catch (e) {}
  }
  setOrder(wanted, false);

  function open(e, yes) {
    e.detail.hidden = !yes;
    e.button.setAttribute("aria-expanded", String(yes));
    e.li.classList.toggle("is-open", yes);
  }

  function matches(e) {
    if (state.covered && !e.covered) return false;
    if (state.tags.size && !e.tags.some((t) => state.tags.has(t))) return false;
    return state.words.every((w) => e.words.includes(w));
  }

  function apply() {
    let shown = 0;
    for (const e of events) {
      const ok = matches(e);
      e.li.hidden = !ok;
      if (e.dot) e.dot.classList.toggle("is-off", !ok);
      if (ok) shown += 1;
    }
    for (const m of months) m.hidden = !m.querySelector(".tl-event:not([hidden])");
    for (const y of years) y.hidden = !y.querySelector(".tl-month:not([hidden])");
    const filtered = state.tags.size || state.words.length || state.covered;
    status.textContent = filtered ? say("showing", shown, events.length) : say("showingAll", shown, events.length);
    clearButton.hidden = !filtered;
    empty.hidden = shown > 0;
    root.classList.toggle("is-filtered", Boolean(filtered));
  }

  function clearAll() {
    state.tags.clear();
    state.words = [];
    state.covered = false;
    q.value = "";
    pressTags();
    coveredButton.setAttribute("aria-pressed", "false");
    apply();
  }

  // Tags: the row of labels at the top (All first) and the labels on every entry filter the list to one tag; the
  // address follows (?tag=slug), so a filtered view can be linked. Without this script they are links to
  // /timeline/tag/<slug>/.
  function pressTags() {
    for (const b of tagButtons) {
      const on = b.dataset.tag ? state.tags.has(b.dataset.tag) : state.tags.size === 0;
      b.setAttribute("aria-pressed", String(on));
    }
  }
  function setTag(tag, remember) {
    state.tags.clear();
    if (tag) state.tags.add(tag);
    pressTags();
    apply();
    if (!remember) return;
    const url = new URL(location.href);
    if (tag) url.searchParams.set("tag", tag);
    else url.searchParams.delete("tag");
    url.hash = "";
    history.replaceState(history.state, "", url);
  }
  for (const b of tagButtons) b.setAttribute("role", "button");
  root.addEventListener("click", (ev) => {
    const a = ev.target.closest(".tl-tag, .tl-chip");
    if (!a || ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
    ev.preventDefault();
    const tag = a.dataset.tag || "";
    const again = tag && state.tags.size === 1 && state.tags.has(tag);
    setTag(again ? "" : tag, true);
    if (a.classList.contains("tl-chip")) {
      root.querySelector(".tl-row-tags").scrollIntoView({ behavior: reduce.matches ? "auto" : "smooth", block: "start" });
    }
  });
  coveredButton.addEventListener("click", () => {
    state.covered = !state.covered;
    coveredButton.setAttribute("aria-pressed", String(state.covered));
    apply();
  });
  let timer = 0;
  q.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      state.words = fold(q.value).split(/\s+/).filter(Boolean);
      apply();
    }, 120);
  });
  q.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
      q.value = "";
      state.words = [];
      apply();
    }
  });
  clearButton.addEventListener("click", () => {
    clearAll();
    q.focus();
  });
  foldButton.addEventListener("click", () => {
    const all = foldButton.getAttribute("aria-pressed") !== "true";
    for (const e of events) open(e, all);
    foldButton.setAttribute("aria-pressed", String(all));
    foldButton.textContent = all ? root.dataset.collapse : root.dataset.expand;
  });
  for (const e of events) e.button.addEventListener("click", () => open(e, e.detail.hidden));

  // Where to go: a month (#2026-07) or an event (#e-...). A filter that hides the target is cleared first.
  function go(hash, focus) {
    const id = decodeURIComponent(hash.replace(/^#/, ""));
    if (!id) return;
    const target = document.getElementById(id);
    if (!target || !root.contains(target)) return;
    if (target.closest("[hidden]")) clearAll();
    const e = id.startsWith("e-") ? byId.get(id.slice(2)) : null;
    if (e) open(e, true);
    target.scrollIntoView({ behavior: reduce.matches ? "auto" : "smooth", block: e ? "center" : "start" });
    if (e) {
      e.li.classList.remove("is-flash");
      void e.li.offsetWidth;
      e.li.classList.add("is-flash");
      if (focus) e.button.focus({ preventScroll: true });
    }
  }
  addEventListener("hashchange", () => go(location.hash, true));
  select.addEventListener("change", () => {
    if (select.value) location.hash = select.value;
    select.value = "";
  });

  // A dot on the overview goes to its own event, not only to its month.
  root.querySelector(".ov")?.addEventListener("click", (ev) => {
    const dot = ev.target.closest(".ov-dot");
    if (!dot) return;
    ev.preventDefault();
    location.hash = `e-${dot.dataset.id}`;
  });

  // Keys: j and k move between the visible events, / goes to the filter.
  document.addEventListener("keydown", (ev) => {
    if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement?.tagName || "");
    if (ev.key === "/" && !typing) {
      ev.preventDefault();
      q.focus();
      return;
    }
    if (typing || (ev.key !== "j" && ev.key !== "k")) return;
    const visible = events.filter((e) => !e.li.hidden && !e.month.hidden);
    if (!visible.length) return;
    const at = visible.findIndex((e) => e.li.contains(document.activeElement));
    let next;
    if (at < 0) {
      const y = innerHeight / 3;
      next = visible.findIndex((e) => e.li.getBoundingClientRect().bottom > y);
      if (next < 0) next = visible.length - 1;
    } else {
      next = Math.max(0, Math.min(visible.length - 1, at + (ev.key === "j" ? 1 : -1)));
    }
    ev.preventDefault();
    visible[next].button.focus({ preventScroll: true });
    visible[next].li.scrollIntoView({ behavior: reduce.matches ? "auto" : "smooth", block: "nearest" });
  });

  // The current month, marked on the overview as the list scrolls.
  const links = new Map([...root.querySelectorAll(".ov-month")].map((a) => [a.dataset.month, a]));
  let current = null;
  if ("IntersectionObserver" in window) {
    const seen = new Map();
    const watch = new IntersectionObserver(
      (entries) => {
        for (const en of entries) seen.set(en.target.dataset.month, en.isIntersecting);
        const first = months.find((m) => seen.get(m.dataset.month));
        const month = first?.dataset.month;
        if (month === current) return;
        if (current) links.get(current)?.classList.remove("is-current");
        current = month;
        if (month) links.get(month)?.classList.add("is-current");
      },
      { rootMargin: "-30% 0px -60% 0px" },
    );
    for (const m of months) watch.observe(m);
  }

  const wantedTag = new URLSearchParams(location.search).get("tag");
  setTag(tagButtons.some((b) => b.dataset.tag === wantedTag) ? wantedTag : "", false);
  if (location.hash) go(location.hash, false);
})();
