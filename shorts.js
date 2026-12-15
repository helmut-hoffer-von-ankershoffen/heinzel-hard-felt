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
// A film plays once, then the stream moves on to the next Short (without motion where the reader asks for less). It
// stays where the reader is reading, sharing, touching or has scrolled; the last one stops. A film that stopped shows
// the play button and plays again on a tap.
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
    var el = box.closest(".short");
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
    [].forEach.call(document.querySelectorAll(".short-share .share-fallback:not([hidden])"), function (panel) {
      if (panel.parentNode !== keep) { panel.hidden = true; closed = panel.parentNode; }
    });
    return closed;
  }

  document.addEventListener("click", function (ev) {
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
  shorts.forEach(band);
  if (window.ResizeObserver) {
    var sized = new ResizeObserver(function (entries) {
      entries.forEach(function (en) { band(en.target.closest(".short")); });
    });
    shorts.forEach(function (el) { var b = el.querySelector(".short-band"); if (b) sized.observe(b); });
  } else {
    window.addEventListener("resize", function () { shorts.forEach(band); });
  }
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
    var v = current && current.querySelector(".short-film");
    return !!v && v.ended;
  }

  // Inside a tap or key press: Safari on iPhone allows sound per film, so every waiting film is loaded once here.
  function unlock() {
    if (unlocked) return;
    unlocked = true;
    [].forEach.call(stream.querySelectorAll(".short-film"), function (v) {
      if (v.paused && !(current && current.contains(v))) v.load();
    });
  }

  function start(el) {
    var v = el && el.querySelector(".short-film");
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

  function setSound(on) {
    if (visit && on !== sound) note(visit.key, on ? "sound_on" : "sound_off");
    sound = on;
    [].forEach.call(document.querySelectorAll(".short-sound"), function (b) { b.setAttribute("aria-pressed", String(on)); });
    unlock();
    start(current);
  }

  // A neighbour of the Short in view gets its pictures; its film waits for wake().
  function near(el) {
    if (!el) return;
    [].forEach.call(el.querySelectorAll("img[loading=lazy]"), function (i) { i.loading = "eager"; });
    var v = el.querySelector(".short-film[data-poster]");
    if (v) { v.poster = v.dataset.poster; v.removeAttribute("data-poster"); }
  }

  // Until a film has played on this visit nothing is read ahead: play() loads the one in view, and where the browser
  // refuses it, no byte of the film is fetched before the tap (preload "metadata" alone would take half of it).
  var played = false;

  function wake(el) {
    if (!el) return;
    near(el);
    var v = el.querySelector(".short-film");
    if (v && !v.src) { v.preload = played ? "auto" : "none"; v.src = v.dataset.src; }
  }

  function after(el) {
    var list = visible();
    return list[list.indexOf(el) + 1];
  }

  // The film in view runs: now the next one may load, and the picture to share may be fetched.
  function running(ev) {
    if (!current || !current.contains(ev.target)) return;
    played = true;
    wake(after(current));
    prefetch(current.querySelector(".share"));
  }
  [].forEach.call(stream.querySelectorAll(".short-film"), function (v) { v.addEventListener("playing", running); });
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

  // The reader is busy with this Short or has moved off it: the stream stays where it is.
  function held(el) {
    return touching || sharing || document.visibilityState !== "visible" ||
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
    var next = after(current) || stream.querySelector(".stream-end");
    if (next && !held(current)) {
      // After the last Short the stream moves on to its end, which opens with the shop.
      next.scrollIntoView({ behavior: calm.matches ? "auto" : "smooth", block: "start" });
      // A swipe or a tap may stop the scroll on the way: then the old film can still be played again.
    }
    current.querySelector(".short-play").hidden = false;
  }

  [].forEach.call(stream.querySelectorAll(".short-film"), function (v) { v.addEventListener("ended", ended); });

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
    arrive(el);
    current = el;
    steps();
    shorts.forEach(function (x) {
      var v = x.querySelector(".short-film");
      if (v && x !== el) v.pause();
    });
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
  shorts.forEach(function (el) { seen.observe(el); });

  function applyFilter(keepStart) {
    shorts.forEach(function (el) { el.hidden = !!filter && el.dataset.series !== filter; });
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
  [].forEach.call(stream.querySelectorAll(".short-series"), function (a) {
    a.addEventListener("click", function (ev) {
      if (!select.querySelector('option[value="' + a.dataset.series + '"]')) return;
      ev.preventDefault();
      setFilter(filter === a.dataset.series ? "" : a.dataset.series);
    });
  });

  // The gallery pages: dots follow the sideways scroll.
  [].forEach.call(stream.querySelectorAll(".short-pages"), function (row) {
    var dots = row.parentNode.querySelectorAll(".short-dot");
    row.addEventListener("scroll", function () {
      var k = Math.round(row.scrollLeft / Math.max(row.clientWidth, 1));
      [].forEach.call(dots, function (d, j) { d.classList.toggle("on", j === k); });
    }, { passive: true });
  });

  // Previous and next beside the film (desktop). Past the last Short stands the end of the stream.
  var end = stream.querySelector(".stream-end");
  var prev = document.querySelector(".stream-prev");
  var forth = document.querySelector(".stream-next");
  var atEnd = false;
  function steps() {
    if (!prev) return;
    prev.disabled = !atEnd && visible().indexOf(current) <= 0;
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
      if (current && !atEnd) current.scrollIntoView({ block: "start" });
    }).observe(stream);
  }

  function go(d) {
    var list = visible();
    var k = list.indexOf(current);
    if (atEnd && d < 0) k += 1;
    var next = list[k + d];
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
})();
