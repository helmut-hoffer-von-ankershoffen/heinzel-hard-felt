// The Shorts: share buttons, likes and the full-screen vertical stream. No third-party code; nothing is fetched from
// anywhere but this site. Feature detection only, never the browser's name: the same code serves Safari on iPhone,
// iPad and Mac, Chrome on Android and the rest.
// Share: the system share sheet (Web Share) is called inside the click itself, so the gesture is not lost; the
// Short's picture goes along as a file where the browser allows it (fetched ahead, never during the click), else the
// address alone. Without Web Share the button opens a small panel: copy link, email, messages. Without script the
// button is a mail link.
// Likes: one count per Short on /likes (an aggregate number, nothing about the reader); whether I liked a Short is
// kept only in this browser (localStorage). No cookie.
// Daily totals (stats.js sends them): how often a Short was shown, how long it stayed, whether its film was played to
// the end and again, sound switched off and on, shares, likes.
// Stream: one Short per screen, snap; a film in view plays with sound. Where the browser refuses sound without a
// tap, the film does not run silently: its poster shows with a big play button, and one tap (or Enter, Space) plays it
// with sound. The sound button or a tap on the film mutes, for this visit only. One film at a time.
// The address follows the Short in view, so it can be forwarded; ?series= filters.
// A Short's own page carries only its neighbours: the others come from /shorts/ (data-rest) and take their places around
// them, so every page stays small and the stream is the same everywhere.
// A film plays once, then the stream moves on to the next Short (without motion where the reader asks for less). It
// stays where the reader is reading, sharing, touching or has scrolled; the last one stops. A film that stopped shows
// the play button and plays again on a tap.
// To stay ("Become a friend"): the hat beside heart and share opens one sheet for the whole stream, and the film waits;
// after the first heart of a visit the same ways stand small above it; after three films seen to the end they come once
// as a card between two Shorts. Who came from Instagram, YouTube or X finds that way first (stats.js knows the word).
// Nothing of it is stored; stats.js counts, for the Short in view.
(function () {
  "use strict";
  var files = {}; // picture address -> File, once fetched

  function prefetch(box) {
    var src = box && box.dataset.image;
    if (!src || src in files || !window.fetch || !navigator.canShare) return;
    files[src] = null;
    fetch(src)
      .then(function (r) { return r.ok ? r.blob() : null; })
      .then(function (b) {
        if (!b) { delete files[src]; return; }
        var name = src.split(/[?#]/)[0].split("/").pop().replace(/-[0-9a-f]{8}(\.\w+)$/, "$1"); // no ?v= cache mark in the name
        files[src] = new File([b], name, { type: b.type || "image/jpeg" });
      })
      .catch(function () { delete files[src]; });
  }

  function fallback(box) {
    var panel = box.querySelector(".share-fallback");
    if (panel) panel.hidden = !panel.hidden;
  }

  function copy(button) {
    var url = button.closest(".share").dataset.url;
    var label = button.textContent;
    function done(text) {
      button.textContent = text;
      setTimeout(function () { button.textContent = label; }, 2000);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () { done(button.dataset.done); noteShare(button, "copy"); },
        function () { done(button.dataset.failed); });
      return;
    }
    var field = document.createElement("textarea");
    field.value = url;
    field.setAttribute("readonly", "");
    field.className = "share-field";
    document.body.appendChild(field);
    field.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
    field.remove();
    done(ok ? button.dataset.done : button.dataset.failed);
    if (ok) noteShare(button, "copy");
  }

  var sharing = false; // the system sheet may hide the page: the visit goes on

  function share(box) {
    var data = { title: box.dataset.title, text: box.dataset.text, url: box.dataset.url };
    var file = files[box.dataset.image];
    if (file && navigator.canShare && navigator.canShare({ files: [file] })) data.files = [file];
    sharing = true;
    navigator.share(data).then(function () { sharing = false; noteShare(box, "native"); }, function (err) {
      sharing = false;
      if (err && err.name === "AbortError") return; // the reader closed the sheet
      fallback(box);
    });
  }

  function note(key, metric) {
    if (window.hfStats) window.hfStats.note(key, metric);
  }

  function noteShare(box, target) {
    var el = box.closest(".said-card") ? speaker : box.closest(".short");
    if (el) note(el.dataset.key, "share_" + target);
  }

  // --- Likes ---
  var LIKED = "hardfelt-liked";
  var liked = {};
  try { liked = JSON.parse(localStorage.getItem(LIKED) || "{}") || {}; } catch (err) { liked = {}; }
  var counts = {};

  function showLike(button) {
    var key = button.dataset.key;
    button.setAttribute("aria-pressed", String(!!liked[key]));
    var n = counts[key] || 0;
    button.querySelector(".short-count").textContent = n ? String(n) : "";
  }

  function allLikes() {
    [].forEach.call(document.querySelectorAll(".short-like"), showLike);
  }

  function like(button) {
    var key = button.dataset.key;
    // friend.js keeps the articles' hearts in the same entry: what stands there now, then this one.
    try { liked = JSON.parse(localStorage.getItem(LIKED)) || liked; } catch (err) { /* as it was */ }
    var on = !liked[key];
    if (on) liked[key] = 1; else delete liked[key];
    try { localStorage.setItem(LIKED, JSON.stringify(liked)); } catch (err) { /* private mode: not kept */ }
    counts[key] = Math.max((counts[key] || 0) + (on ? 1 : -1), 0);
    note(key, on ? "like" : "unlike");
    showLike(button);
    if (window.fetch) {
      fetch("/likes/" + key, { method: "POST", body: on ? "on" : "off", credentials: "omit" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) { if (d && typeof d.likes === "number") { counts[key] = d.likes; showLike(button); } })
        .catch(function () { /* offline: the count catches up later */ });
    }
    if (on) thank(button); // last: whatever happens there, the heart is given
  }

  if (document.querySelector(".short-like") && window.fetch) {
    allLikes();
    fetch("/likes", { credentials: "omit" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d && d.likes) { counts = d.likes; allLikes(); } })
      .catch(function () { /* no counts, the buttons still work */ });
  }

  // --- Clicks ---
  var stream = document.querySelector(".stream");
  var sound = true; // on unless the reader turns it off during this visit; never remembered
  var unlocked = false;

  // The small share panel of a Short: one at most; a tap outside, Escape or another Short closes it.
  function closePanels(keep) {
    var closed = null;
    [].forEach.call(document.querySelectorAll(":is(.short-share, .said-share) .share-fallback:not([hidden])"), function (panel) {
      if (panel.parentNode !== keep) { panel.hidden = true; closed = panel.parentNode; }
    });
    return closed;
  }

  document.addEventListener("click", function (ev) {
    if (thanks && !ev.target.closest(".stay-thanks, .short-like")) hush(); // a press elsewhere: it goes, the press counts
    if (closePanels(ev.target.closest(".share")) && !ev.target.closest("a, button, summary, select, label")) {
      ev.preventDefault();
      return;
    }
    var open = document.querySelector(".short-more[open]");
    if (open && !ev.target.closest(".short-sheet") && !ev.target.closest(".short-more > summary")) {
      open.open = false;
      ev.preventDefault();
      return;
    }
    var go = ev.target.closest(".share-go");
    if (go) {
      ev.preventDefault();
      var box = go.closest(".share");
      if (navigator.share) share(box); else fallback(box);
      return;
    }
    var button = ev.target.closest(".share-copy");
    if (button) { copy(button); return; }
    var sent = ev.target.closest(".share-fallback a");
    if (sent) { noteShare(sent, /^sms:/.test(sent.href) ? "messages" : "email"); return; }
    if (ev.target.closest(".short-stay")) { openStay(ev.target.closest(".short-stay")); return; }
    var heart = ev.target.closest(".short-like");
    if (heart) { like(heart); return; }
    if (ev.target.closest(".short-play, .short-film") && over()) { start(current); return; }
    if (ev.target.closest(".short-play")) { setSound(true); return; }
    var mute = ev.target.closest(".short-sound, .short-film");
    if (mute) { setSound(blocked() ? true : !sound); return; }
    var close = ev.target.closest(".short-sheet-close");
    if (close) { close.closest("details").open = false; return; }
    var back = ev.target.closest(".stream-back");
    if (back && document.referrer && document.referrer.indexOf(location.origin + "/") === 0 && history.length > 1) {
      ev.preventDefault();
      history.back();
    }
  });

  [].forEach.call(document.querySelectorAll(".share:not(.short-share)"), prefetch);

  // --- To stay: the ways of build.py's friend_ways, in the sheet, in the thanks after a heart and on the card. ---
  var stay = document.querySelector(".stay-sheet");
  var between = document.querySelector(".stay-between");
  var card = null; // between two Shorts, once in a visit; on the page of a film that speaks its words, from the start
  var onCard = false;
  var thanks = null;
  var thanked = false;

  // Where the visitor came from is the way that comes first and largest, else it is the letter, which otherwise goes last.
  // The card asks to follow, so there it is Instagram for whoever came from elsewhere, and the button says "Follow us".
  function firstWay(ways, call) {
    var from = window.hfStats && window.hfStats.from;
    from = /^(instagram|youtube|x)$/.test(from || "") ? from : call ? "instagram" : "";
    var way = ways && from && ways.querySelector('[data-friend="' + from + '"]');
    if (!way) return;
    var letter = ways.querySelector(".fw-letter");
    letter.classList.remove("fw-letter");
    ways.append(letter);
    var note = ways.querySelector(".fw-note"); // what a press on the letter opens stays under the letter
    if (note) letter.after(note);
    way.classList.add("fw-letter");
    if (call) way.querySelector("b").textContent = call.replace("{way}", { instagram: "Instagram", youtube: "YouTube", x: "X" }[from]);
    ways.prepend(way);
  }
  document.addEventListener("DOMContentLoaded", function () { // after friend.js, which has a word on the order, too
    [].forEach.call(document.querySelectorAll(".stay-sheet .fw, .friend-end .fw"), function (ways) { firstWay(ways); });
    if (between) firstWay(between.content.querySelector(".fw"), between.content.querySelector(".stay-card").dataset.call);
  });

  function tell(detail) {
    document.dispatchEvent(new CustomEvent("hardfelt:friend", { detail: detail }));
  }

  // The Short in view: for the counting, and in the letter's address, so that both know which one it was.
  function aim(box) {
    var key = current ? current.dataset.key : "";
    if (!key) return "";
    box.setAttribute("data-friend-key", key);
    [].forEach.call(box.querySelectorAll('[data-friend="newsletter"]'), function (a) {
      a.href = a.href.replace(/utm_campaign=[^&]*/, "utm_campaign=" + key.replace("/", "-"));
    });
    return key;
  }

  // To a friend goes the Short in view, not the page's first one: caught on the way down, before friend.js.
  function send(ev) {
    var button = ev.target.closest('[data-friend="share"]');
    if (!button || !current) return;
    ev.stopPropagation();
    var box = current.querySelector(".share");
    var data = { title: box.dataset.title, text: box.dataset.text, url: box.dataset.url + "?utm_source=friend" };
    var label = button.querySelector("b");
    var word = label.textContent;
    function copyIt() {
      var said = JSON.parse(button.dataset.strings).done;
      var done = navigator.clipboard && navigator.clipboard.writeText
        ? navigator.clipboard.writeText(data.text + " " + data.url) : Promise.reject(new Error("no clipboard"));
      done.catch(function () { said = box.dataset.url.replace(/^https:\/\//, ""); }).then(function () {
        label.textContent = said;
        setTimeout(function () { label.textContent = word; }, 2600);
      });
    }
    if (!navigator.share) { copyIt(); return; }
    sharing = true;
    navigator.share(data).then(function () { sharing = false; }, function (err) {
      sharing = false;
      if (!err || err.name !== "AbortError") copyIt();
    });
  }

  function ready(box) {
    [].forEach.call(box.querySelectorAll('[data-friend="share"]'), function (b) { b.hidden = false; });
    box.addEventListener("click", send, true);
  }

  function hush() {
    if (!thanks) return;
    clearTimeout(thanks.timer);
    thanks.remove();
    thanks = null;
  }

  // Small, above the heart, after the first one of this visit. It goes by itself unless a hand or the focus is on it.
  function thank(button) {
    if (thanked || !stay || !current || !current.contains(button)) return;
    thanked = true;
    thanks = document.createElement("div");
    thanks.className = "stay-thanks";
    var line = document.createElement("p");
    line.setAttribute("role", "status");
    line.textContent = stay.dataset.thanks;
    thanks.append(line, stay.querySelector(".fw").cloneNode(true));
    [].forEach.call(thanks.querySelectorAll(".fw > :not([data-friend])"), function (more) { more.remove(); }); // signs only
    thanks.querySelector(".fw").classList.remove("typing"); // the sheet's form may be open: here is none
    [].forEach.call(thanks.querySelectorAll(".fw > [data-friend]"), function (way) {
      if (!way.hasAttribute("aria-label")) way.setAttribute("aria-label", way.querySelector("b").textContent);
    });
    ready(thanks);
    var key = aim(thanks);
    button.closest(".short-actions").append(thanks);
    var mine = thanks;
    function later() {
      mine.timer = setTimeout(function () {
        if (mine.matches(":hover, :focus-within")) later(); else if (thanks === mine) hush();
      }, 8000);
    }
    later();
    tell({ what: "open", at: "short", how: "heart", key: key });
  }

  var waiting = false; // a film stopped for the sheet goes on after it
  function openStay(button) {
    if (!stay || stay.open || !current) return;
    hush();
    closePanels();
    var v = current.querySelector("video.short-film");
    waiting = !!v && !v.paused && !v.ended;
    if (waiting) v.pause();
    pause();
    var key = aim(stay);
    stay.style.translate = "";
    if (stay.showModal) stay.showModal(); else stay.setAttribute("open", "");
    stay.querySelector("h2").focus({ preventScroll: true }); // its name is read first; no ring around the closing cross
    stay.back = button;
    tell({ what: "open", at: "short", how: "press", key: key });
  }
  if (stay) {
    ready(stay);
    stay.addEventListener("close", function () {
      resume();
      if (waiting) start(current);
      waiting = false;
      if (stay.back) stay.back.focus({ preventScroll: true });
    });
    var shut = function () { if (stay.close) stay.close(); else stay.removeAttribute("open"); };
    stay.querySelector(".stay-close").addEventListener("click", shut);
    // A press beside the sheet falls on the dialog itself, outside its box.
    stay.addEventListener("click", function (ev) {
      var box = stay.getBoundingClientRect();
      if (ev.target === stay && (ev.clientY < box.top || ev.clientX < box.left || ev.clientX > box.right)) shut();
    });
    // Down with a finger: the sheet follows it and goes, or springs back.
    var from = null;
    var by = 0;
    stay.addEventListener("touchstart", function (ev) {
      from = ev.touches.length === 1 && stay.scrollTop <= 0 ? ev.touches[0].clientY : null;
      by = 0;
    }, { passive: true });
    stay.addEventListener("touchmove", function (ev) {
      if (from === null) return;
      by = Math.max(0, ev.touches[0].clientY - from);
      stay.style.translate = "0 " + by + "px";
    }, { passive: true });
    ["touchend", "touchcancel"].forEach(function (type) {
      stay.addEventListener(type, function () {
        if (from === null) return;
        from = null;
        if (type === "touchend" && by > 70) shut(); else stay.style.translate = "";
      }, { passive: true });
    });
  }

  if (!stream) return;

  // --- The stream ---
  document.documentElement.classList.add("stream-on");
  var shorts = [].slice.call(stream.querySelectorAll(".short"));

  // The band at a Short's foot tells the frame its height, so the film above never lies under it (style.css).
  function band(el) {
    var b = el.querySelector(".short-band");
    var f = el.querySelector(".short-frame");
    if (b && f && b.offsetHeight) f.style.setProperty("--band", Math.ceil(b.offsetHeight) + "px");
  }
  var sized = window.ResizeObserver && new ResizeObserver(function (entries) {
    entries.forEach(function (en) { band(en.target.closest(".short")); });
  });
  if (!sized) window.addEventListener("resize", function () { shorts.forEach(band); });
  var select = document.querySelector(".stream-filter select");
  var current = null;
  var params = new URLSearchParams(location.search);
  var filter = params.get("series") || "";
  if (!select.querySelector('option[value="' + filter.replace(/[^a-z0-9-]/g, "") + '"]')) filter = "";
  select.value = filter;

  function blocked() {
    var b = current && current.querySelector(".short-play");
    return !!b && !b.hidden;
  }

  // The film in view has played to its end and rests there.
  function over() {
    var v = current && current.querySelector("video.short-film");
    return !!v && v.ended;
  }

  // Inside a tap or key press: Safari on iPhone allows sound per film, so every waiting film is loaded once here.
  function unlock() {
    if (unlocked) return;
    unlocked = true;
    [].forEach.call(stream.querySelectorAll("video.short-film"), function (v) {
      if (v.paused && !(current && current.contains(v))) v.load();
    });
  }

  function start(el) {
    var v = el && el.querySelector("video.short-film");
    if (!v) return;
    var button = el.querySelector(".short-play");
    if (!v.src) v.src = v.dataset.src; // taken away after a refusal; set again inside the tap
    v.muted = !sound || "silent" in v.dataset;
    button.hidden = true;
    var playing = v.play();
    if (!playing) return;
    playing.then(function () { if (current !== el) v.pause(); }, function (err) {
      if (current !== el || !err || err.name !== "NotAllowedError") return;
      button.hidden = false;
      // WebKit fetches the whole film although it refused to play it: drop it until the tap.
      if (!played) { v.removeAttribute("src"); v.load(); }
    });
  }

  function setPressed() {
    [].forEach.call(document.querySelectorAll(".short-sound"), function (b) { b.setAttribute("aria-pressed", String(sound)); });
  }

  function setSound(on) {
    if (visit && on !== sound) note(visit.key, on ? "sound_on" : "sound_off");
    sound = on;
    setPressed();
    unlock();
    start(current);
  }

  // A neighbour of the Short in view gets its pictures; its film waits for wake().
  function near(el) {
    if (!el) return;
    [].forEach.call(el.querySelectorAll("img[loading=lazy]"), function (i) { i.loading = "eager"; });
    var v = el.querySelector("video.short-film[data-poster]");
    if (v) { v.poster = v.dataset.poster; v.removeAttribute("data-poster"); }
  }

  // Until a film has played on this visit nothing is read ahead: play() loads the one in view, and where the browser
  // refuses it, no byte of the film is fetched before the tap (preload "metadata" alone would take half of it).
  var played = false;

  function wake(el) {
    if (!el) return;
    near(el);
    var v = el.querySelector("video.short-film");
    if (v && !v.src) { v.preload = played ? "auto" : "none"; v.src = v.dataset.src; }
  }

  // The films. Safari's work on each step grows with the number of film elements on a page, loaded or not: with 93 of
  // them a step took a second and more (measured on 24 December 2026). So a few Shorts around the one in view have one,
  // the others keep a note of theirs. The elements move along and are never made anew: on an iPhone the permission for
  // sound belongs to the element.
  var SEATS = 5;
  var seats = []; // [film element, its Short]

  function unseat(el) {
    var v = el.querySelector("video.short-film");
    if (!v) return;
    var slot = document.createElement("span");
    slot.className = "short-film";
    el.film = {};
    [].forEach.call(v.attributes, function (a) { if (a.name !== "src") el.film[a.name] = a.value; });
    v.pause();
    v.replaceWith(slot);
  }

  function away(el) {
    var list = visible(), k = list.indexOf(el);
    return k < 0 ? Infinity : Math.abs(k - list.indexOf(current));
  }

  function seat(el) {
    if (!el || !el.film) return;
    var from = seats.reduce(function (a, b) { return away(b[1]) > away(a[1]) ? b : a; });
    if (away(from[1]) <= away(el)) return;
    var v = from[0];
    unseat(from[1]);
    while (v.attributes.length) v.removeAttribute(v.attributes[0].name);
    for (var name in el.film) v.setAttribute(name, el.film[name]);
    v.load(); // lets go of the film it had
    el.querySelector("span.short-film").replaceWith(v);
    el.film = null;
    from[1] = el;
  }

  // The Short in view and two on each side; what stands further away lets go of its file.
  function settle() {
    [0, 1, -1, 2, -2].forEach(function (d) { seat(neighbour(d)); });
    seats.forEach(function (s) {
      if (away(s[1]) <= 2 || !s[0].hasAttribute("src")) return;
      s[0].pause();
      s[0].removeAttribute("src");
      s[0].load();
    });
  }

  function after(el) {
    var list = visible();
    return list[list.indexOf(el) + 1];
  }

  function neighbour(d) {
    var list = visible();
    return list[list.indexOf(current) + d];
  }

  // The film in view runs: now the next one may load, and the picture to share may be fetched.
  function running(ev) {
    if (!current || !current.contains(ev.target)) return;
    played = true;
    wake(after(current));
    prefetch(current.querySelector(".share"));
  }
  stream.addEventListener("playing", running, true); // a film's events do not bubble: caught on the way down
  stream.addEventListener("pointerdown", function (ev) {
    var box = ev.target.closest(".share");
    if (box) prefetch(box);
  }, { passive: true });

  function visible() {
    return shorts.filter(function (el) { return !el.hidden; });
  }

  // --- One visit: from a Short coming into view until another does, or the page is hidden or left. ---
  var visit = null;

  function viewed(v) {
    if (v.viewed) return;
    v.viewed = true;
    note(v.key, "view");
  }

  function resume() {
    if (!visit || visit.since || document.visibilityState !== "visible") return;
    var v = visit;
    v.since = performance.now();
    if (!v.viewed) v.timer = setTimeout(function () { viewed(v); }, Math.max(500 - v.ms, 0));
  }

  function pause() {
    if (!visit || !visit.since) return;
    visit.ms += performance.now() - visit.since;
    visit.since = 0;
    clearTimeout(visit.timer);
  }

  // Under half a second is a scroll passing by: not counted.
  function leave() {
    if (!visit) return;
    pause();
    if (visit.viewed || visit.ms >= 500) {
      viewed(visit);
      var s = visit.ms / 1000;
      note(visit.key, "watch_" + (s < 5 ? "0-5" : s < 15 ? "5-15" : s < 30 ? "15-30" : s < 60 ? "30-60" : "60+"));
    }
    visit = null;
  }

  function arrive(el) {
    leave();
    visit = { key: el.dataset.key, el: el, ms: 0, since: 0, viewed: false, timer: 0, loops: 0 };
    resume();
  }

  var calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  var touching = false;
  ["touchstart", "touchend", "touchcancel"].forEach(function (type) {
    stream.addEventListener(type, function (ev) { touching = ev.touches.length > 0; }, { passive: true });
  });

  // Three different films seen to the end: the card comes once, where the next Short would have been.
  var whole = {};
  function carding(el) {
    whole[el.dataset.key] = true;
    if (card || !between || Object.keys(whole).length < 3 || !after(el)) return;
    card = document.importNode(between.content, true).firstElementChild;
    ready(card);
    aim(card);
    el.after(card);
    watch(card);
  }

  function watch(card) {
    new IntersectionObserver(function (entries) {
      onCard = entries[entries.length - 1].isIntersecting;
      if (!onCard) return;
      leave();
      hush();
      var v = current && current.querySelector("video.short-film");
      if (v) v.pause();
      if (card !== said) tell({ what: "card", key: card.getAttribute("data-friend-key") });
      steps();
    }, { root: stream, threshold: 0.6 }).observe(card);
  }

  // The words of a film that speaks, under it: they belong to their Short, wherever the others are put.
  var said = stream.querySelector(".said-card");
  var speaker = said && said.previousElementSibling;
  if (said) { card = said; watch(said); }

  // The reader is busy with this Short or has moved off it: the stream stays where it is.
  function held(el) {
    return touching || sharing || !!(stay && stay.open) || !!thanks || document.visibilityState !== "visible" ||
      !!el.querySelector(".short-more[open], .share-fallback:not([hidden])") ||
      Math.abs(el.getBoundingClientRect().top - stream.getBoundingClientRect().top) > 8;
  }

  function ended(ev) {
    var v = ev.target;
    if (!current || !current.contains(v)) return;
    if (visit && visit.el === current) {
      note(visit.key, visit.loops ? "repeat" : "complete");
      visit.loops += 1;
    }
    carding(current);
    var next = (card && current.nextElementSibling === card && card) || after(current) || stream.querySelector(".stream-end");
    if (next && !held(current)) {
      // After the last Short the stream moves on to its end, which opens with the question to stay.
      next.scrollIntoView({ behavior: calm.matches ? "auto" : "smooth", block: "start" });
      // A swipe or a tap may stop the scroll on the way: then the old film can still be played again.
    }
    current.querySelector(".short-play").hidden = false;
  }

  stream.addEventListener("ended", ended, true);

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") { resume(); return; }
    if (sharing) return;
    if (visit && (visit.viewed || visit.ms + (visit.since ? performance.now() - visit.since : 0) >= 500)) leave();
    else pause();
  });
  window.addEventListener("pagehide", function () {
    leave();
    if (window.hfStats) window.hfStats.flush();
  });

  function enter(el) {
    if (current === el) return;
    closePanels();
    hush();
    arrive(el);
    current = el;
    steps();
    shorts.forEach(function (x) {
      var v = x.querySelector("video.short-film");
      if (v && x !== el) v.pause();
    });
    settle();
    wake(el);
    var list = visible();
    near(list[list.indexOf(el) - 1]);
    near(list[list.indexOf(el) + 1]);
    // A card has no film to wait for; its picture is the one to share.
    if (!el.querySelector(".short-film")) {
      if (played) wake(after(el));
      var pic = el.querySelector("img.short-pic");
      var fetchShare = function () { if (current === el) prefetch(el.querySelector(".share")); };
      if (!pic || pic.complete) fetchShare(); else pic.addEventListener("load", fetchShare, { once: true });
    }
    start(el);
    var q = filter ? "?series=" + filter : "";
    history.replaceState(null, "", el.dataset.path + q);
    document.title = el.dataset.title;
  }

  var seen = new IntersectionObserver(function (entries) {
    entries.forEach(function (en) { if (en.isIntersecting) enter(en.target); });
  }, { root: stream, threshold: 0.6 });

  // A Short joins the stream: its band is measured, it is watched for coming into view, and the filter holds for it.
  function join(el) {
    var b = el.querySelector(".short-band");
    var v = el.querySelector("video.short-film");
    if (v && seats.length < SEATS) seats.push([v, el]); else unseat(el);
    band(el);
    if (sized && b) sized.observe(b);
    el.hidden = !!filter && el.dataset.series !== filter;
    seen.observe(el);
  }
  shorts.forEach(join);

  function applyFilter(keepStart) {
    shorts.forEach(function (el) { el.hidden = !!filter && el.dataset.series !== filter; });
    if (said) said.hidden = speaker.hidden;
    if (!keepStart) {
      var first = visible()[0];
      if (first) { first.scrollIntoView({ block: "start" }); current = null; enter(first); }
    }
  }

  // One tap on a Short's series name shows only that series; the × beside the filter shows all again.
  var unfilter = document.querySelector(".stream-unfilter");
  function setFilter(value) {
    filter = value;
    select.value = value;
    if (unfilter) unfilter.hidden = !value;
    applyFilter(false);
  }
  select.addEventListener("change", function () { setFilter(select.value); });
  if (unfilter) {
    unfilter.hidden = !filter;
    unfilter.addEventListener("click", function (ev) { ev.preventDefault(); setFilter(""); });
  }
  stream.addEventListener("click", function (ev) {
    var a = ev.target.closest(".short-series");
    if (!a || !select.querySelector('option[value="' + a.dataset.series + '"]')) return;
    ev.preventDefault();
    setFilter(filter === a.dataset.series ? "" : a.dataset.series);
  });

  // The gallery pages: dots follow the sideways scroll.
  stream.addEventListener("scroll", function (ev) {
    var row = ev.target;
    if (!row.classList || !row.classList.contains("short-pages")) return;
    var k = Math.round(row.scrollLeft / Math.max(row.clientWidth, 1));
    [].forEach.call(row.parentNode.querySelectorAll(".short-dot"), function (d, j) { d.classList.toggle("on", j === k); });
  }, { capture: true, passive: true });

  // Previous and next beside the film (desktop). Past the last Short stands the end of the stream.
  var end = stream.querySelector(".stream-end");
  var prev = document.querySelector(".stream-prev");
  var forth = document.querySelector(".stream-next");
  var atEnd = false;
  function steps() {
    if (!prev) return;
    prev.disabled = !atEnd && !onCard && visible().indexOf(current) <= 0;
    forth.disabled = atEnd;
    stream.parentNode.classList.toggle("at-end", atEnd);
  }
  if (prev) {
    prev.addEventListener("click", function () { go(-1); });
    forth.addEventListener("click", function () { go(1); });
    new IntersectionObserver(function (entries) {
      atEnd = entries[entries.length - 1].isIntersecting;
      steps();
    }, { root: stream, threshold: 0.5 }).observe(end);
  }

  // The player changes height when the consent question comes or goes: the Short in view stays in view.
  if (window.ResizeObserver) {
    new ResizeObserver(function () {
      if (current && !atEnd) (onCard ? card : current).scrollIntoView({ block: "start" });
    }).observe(stream);
  }

  function go(d) {
    var list = visible();
    var k = list.indexOf(current);
    if ((atEnd || onCard) && d < 0) k += 1;
    var next = d > 0 && said && !onCard && !atEnd && current === speaker ? said : list[k + d];
    if (next) next.scrollIntoView({ behavior: "smooth", block: "start" });
    else if (d > 0) stream.querySelector(".stream-end").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // Sideways: through a Short's pictures first, past the first or last one to the Short before or after.
  function page(d) {
    var row = current && current.querySelector(".short-pages");
    if (row) {
      var w = Math.max(row.clientWidth, 1);
      var k = Math.round(row.scrollLeft / w) + d;
      if (k >= 0 && k < row.children.length) { row.scrollTo({ left: k * w, behavior: "smooth" }); return; }
    }
    go(d);
  }

  // A sideways swipe does what the arrow keys do. Between a Short's pictures the browser scrolls by itself; only a
  // swipe that starts on the first or last one (or a Short without pictures to page) moves to another Short.
  var swipe = null;
  stream.addEventListener("touchstart", function (ev) {
    swipe = null;
    var p = ev.touches[0];
    // Not from the screen's edge (the browser's own back and forward) and not on the sheet, a panel or a control.
    if (ev.touches.length !== 1 || p.clientX < 24 || p.clientX > window.innerWidth - 24) return;
    if (ev.target.closest(".short-sheet, .share-fallback, .stream-end, a, button, summary, input, select, textarea")) return;
    var row = ev.target.closest(".short-pages");
    swipe = { x: p.clientX, y: p.clientY, back: true, on: true };
    if (row) {
      swipe.back = row.scrollLeft <= 1;
      swipe.on = row.scrollLeft >= row.scrollWidth - row.clientWidth - 1;
    }
  }, { passive: true });
  stream.addEventListener("touchcancel", function () { swipe = null; }, { passive: true });
  stream.addEventListener("touchend", function (ev) {
    if (!swipe || ev.touches.length) return;
    var dx = ev.changedTouches[0].clientX - swipe.x;
    var dy = ev.changedTouches[0].clientY - swipe.y;
    var d = dx < 0 ? 1 : -1;
    if (Math.abs(dx) >= 60 && Math.abs(dx) > 1.5 * Math.abs(dy) && (d > 0 ? swipe.on : swipe.back)) go(d);
    swipe = null;
  }, { passive: true });

  document.addEventListener("keydown", function (ev) {
    if (ev.altKey || ev.ctrlKey || ev.metaKey) return;
    if (ev.key === "Escape") {
      var sheet = document.querySelector(".short-more[open]");
      var from = closePanels();
      if (sheet) { sheet.open = false; sheet.querySelector("summary").focus(); ev.preventDefault(); }
      else if (from) { from.querySelector(".share-go").focus(); ev.preventDefault(); }
      return;
    }
    var t = ev.target.tagName;
    if (t === "INPUT" || t === "TEXTAREA" || t === "SELECT" || ev.target.isContentEditable) return;
    if (ev.target.closest && ev.target.closest("dialog")) return; // the player's sheet has its own keys
    if (ev.shiftKey && /^Arrow/.test(ev.key)) return;
    if ((ev.key === "Enter" || ev.key === " ") && blocked() && !ev.target.closest("a, button, summary")) {
      if (over()) start(current); else setSound(true);
      ev.preventDefault(); return;
    }
    if (ev.key === "ArrowDown" || ev.key === "PageDown" || ev.key === "j") { go(1); ev.preventDefault(); }
    else if (ev.key === "ArrowUp" || ev.key === "PageUp" || ev.key === "k") { go(-1); ev.preventDefault(); }
    else if (ev.key === "ArrowRight") { page(1); ev.preventDefault(); }
    else if (ev.key === "ArrowLeft") { page(-1); ev.preventDefault(); }
  });

  applyFilter(true);
  var first = stream.dataset.start && document.getElementById(stream.dataset.start);
  if (first && first.hidden) first = null;
  first = first || visible()[0];
  if (first) {
    first.scrollIntoView({ block: "start" });
    enter(first);
  }
  stream.focus({ preventScroll: true });

  // The other Shorts, from the page that holds them all, each at its place. The Short in view does not move.
  function fill(all) {
    if (touching) { setTimeout(function () { fill(all); }, 200); return; }
    var was = current ? current.getBoundingClientRect().top : 0;
    var place = shorts[0]; // what a new one goes before, until the first one already here is met
    var last = null;
    var fresh = [];
    all.forEach(function (el) {
      var here = document.getElementById(el.id);
      if (here) { last = said && here === speaker ? said : here; return; }
      el = document.importNode(el, true);
      if (last) last.after(el); else place.before(el);
      if (last) last = el;
      fresh.push(el);
    });
    shorts = [].slice.call(stream.querySelectorAll(".short"));
    fresh.forEach(join);
    allLikes();
    if (sound !== true) setPressed();
    if (current) stream.scrollTop += current.getBoundingClientRect().top - was;
    if (current) { settle(); near(neighbour(-1)); near(neighbour(1)); }
    steps();
  }

  if (stream.dataset.rest && window.fetch && window.DOMParser) {
    fetch(stream.dataset.rest)
      .then(function (r) { return r.ok ? r.text() : ""; })
      .then(function (text) {
        if (text) fill([].slice.call(new DOMParser().parseFromString(text, "text/html").querySelectorAll(".stream .short")));
      })
      .catch(function () { /* offline: the neighbours are here */ });
  }
})();
