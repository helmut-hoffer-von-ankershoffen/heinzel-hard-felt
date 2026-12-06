// Otto reads: one hidden <audio> for the whole page, so only one thing plays at a time. What exists is read from
// /audio/latest.json; every trigger (Otto's speech tag on a teaser, a page's listen box, a row on /listen/) stays
// hidden until there is something to play, and no audio is fetched before somebody presses play. Triggers only
// play, pause and show state; scrubbing, skipping and speed live in the full player the felt bar opens.
// Everything from the manifest is set as text; progress reaches the stylesheet through --p (the CSP allows
// style.setProperty, not style attributes).
(function () {
  "use strict";
  var dock = document.querySelector(".dock");
  var sheet = document.querySelector("dialog.sheet");
  if (!dock || !sheet || !window.fetch) return;
  var audio = dock.querySelector("audio");
  var root = document.documentElement;
  var lang = root.lang.slice(0, 2);
  var T = JSON.parse(dock.dataset.strings);
  var SVG = "http://www.w3.org/2000/svg";
  var KEEP = "hardfelt-listen";
  var RATE = "hardfelt-listen-rate";
  var RATES = [0.75, 1, 1.25, 1.5, 1.75, 2];
  var phone = window.matchMedia("(max-width: 760px)");

  var items = {}; // key ("2026-12-05/timeline") -> what can be played
  var newest = null; // the newest episode's key
  var pos = {}; // key -> seconds, the place kept for everything that was started
  var cur = null; // the key in the player
  var loaded = null; // the key whose file is in the audio element
  var state = "paused"; // of cur: loading, playing, paused, error
  var want = 0; // where to start once the file's length is known
  var painters = []; // one per trigger
  var boxes = []; // the page's own listen boxes: {key, open}
  var offer = null; // what the idle bar offers
  var rate = 1;
  var knotted = null;
  var saved = 0;

  // ----- small tools -----
  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  }
  function ic(name, line) {
    var svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("class", "ic i-" + name + (line ? " ln" : ""));
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    var use = document.createElementNS(SVG, "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }
  function pp(parent) {
    parent.appendChild(ic("play"));
    parent.appendChild(ic("pause"));
    return parent;
  }
  function fill(text, values) {
    return text.replace(/\{(\w+)\}/g, function (_, name) {
      return values[name];
    });
  }
  function day(iso) {
    return new Intl.DateTimeFormat(lang === "en" ? "en-GB" : root.lang, {
      day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
    }).format(new Date(iso + "T12:00:00Z"));
  }
  function clock(s) {
    s = Math.max(0, Math.floor(s));
    return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2);
  }
  function minutes(s) {
    return Math.max(1, Math.round(s / 60));
  }
  function mins(s) {
    return minutes(s) + " " + T.min;
  }
  function spoken(s) {
    var n = minutes(s);
    return n === 1 ? T.minute : fill(T.minutes, { n: n });
  }
  function read(key) {
    try {
      return window.localStorage.getItem(key);
    } catch (e) {
      return null;
    }
  }
  function write(key, value) {
    try {
      if (value === null) window.localStorage.removeItem(key);
      else window.localStorage.setItem(key, value);
    } catch (e) { /* private mode or a full store: the player works without its memory */ }
  }
  function set(node, name, value) {
    if (node.style.getPropertyValue(name) !== value) node.style.setProperty(name, value);
  }
  function text(node, value) {
    if (node.textContent !== value) node.textContent = value;
  }
  // ----- above the browser's own bars -----
  // What is fixed to the foot is laid out against the layout viewport. A phone's browser can draw less than that
  // (Safari on iOS 26 cuts fixed content off at its bottom toolbar when the two disagree), and then the bar's
  // controls are out of sight. The visual viewport says what is drawn: whatever the layout viewport reaches below
  // it is handed to the stylesheet as --vv-lift, which raises the bar, the full player and the consent banner.
  // Nothing while zoomed in (the visual viewport is then a part of the page) or while a keyboard is up.
  var gauge = document.body.appendChild(el("i", "vv-gauge"));
  var lifting = 0;
  function lift() {
    lifting = 0;
    var view = window.visualViewport, gap = 0;
    if (view && Math.abs(view.scale - 1) < 0.01) {
      gap = Math.round(gauge.getBoundingClientRect().bottom - (view.offsetTop + view.height));
      if (gap < 2 || gap > 160) gap = 0;
    }
    set(root, "--vv-lift", gap + "px");
  }
  function relift() {
    if (!lifting) lifting = window.requestAnimationFrame ? window.requestAnimationFrame(lift) : window.setTimeout(lift, 50);
  }
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", relift);
    window.visualViewport.addEventListener("scroll", relift);
  }
  window.addEventListener("resize", relift);
  window.addEventListener("orientationchange", relift);
  window.addEventListener("pageshow", relift);
  lift();

  function attr(node, name, value) {
    if (value === null) node.removeAttribute(name);
    else if (node.getAttribute(name) !== value) node.setAttribute(name, value);
  }

  // ----- what there is to play -----
  function catalogue(editions) {
    editions.forEach(function (edition) {
      var when = day(edition.date);
      if (!edition.src || !edition.src[lang]) return;
      var key = edition.date + "/episode";
      items[key] = {
        key: key, date: edition.date, title: T.episode_name + " " + when, label: T.episode_name + " · " + when,
        name: "", seconds: edition.seconds[lang], src: edition.src[lang],
        parts: edition.parts.map(function (p) {
          return { title: p.title[lang], seconds: p.seconds[lang] };
        }),
      };
      if (!newest) newest = key;
      edition.parts.forEach(function (p) {
        if (!p.src || !p.src[lang]) return;
        var k = edition.date + "/" + p.id;
        items[k] = {
          key: k, date: edition.date, title: p.title[lang], name: p.title[lang], kind: p.kind,
          label: p.kind === "article" ? T.article + " · " + when : when,
          seconds: p.seconds[lang], src: p.src[lang], parts: null,
        };
      });
    });
  }
  // The newest edition that has what a box or tag asks for: "episode", or a part's id.
  function find(editions, what) {
    for (var i = 0; i < editions.length; i++) {
      var key = editions[i].date + "/" + what;
      if (items[key]) return key;
    }
    return null;
  }
  function length(key) {
    var it = items[key];
    return key === loaded && isFinite(audio.duration) && audio.duration > 0 ? audio.duration : it.seconds;
  }
  // The part of an episode a moment falls in. The manifest gives each part's length, not its start, and the lengths
  // leave out the pauses between parts, so they are scaled to the file's real length.
  function starts(key) {
    var it = items[key], total = 0, at = 0;
    it.parts.forEach(function (p) {
      total += p.seconds;
    });
    return it.parts.map(function (p) {
      var start = total ? at / total : 0;
      at += p.seconds;
      return start;
    });
  }
  function partAt(key, t) {
    var it = items[key];
    if (!it.parts) return it.name;
    var marks = starts(key), share = t / length(key), name = it.parts.length ? it.parts[0].title : "";
    marks.forEach(function (start, i) {
      if (share >= start) name = it.parts[i].title;
    });
    return name;
  }

  // ----- what a trigger shows -----
  function view(key, idle) {
    var it = items[key], t = pos[key] || 0, on = key === cur;
    var st = on && state !== "paused" ? state : t > 1 ? "paused" : "idle";
    var out = { state: st, p: Math.min(100, (t / length(key)) * 100), t: t, part: partAt(key, t) };
    if (st === "idle") {
      out.verb = idle || T.part;
      out.meta = mins(it.seconds);
      out.aria = fill(T.aria, { title: it.title, length: spoken(it.seconds), name: T.name });
    } else if (st === "loading") {
      out.verb = "…";
      out.meta = "";
      out.aria = T.loading;
    } else if (st === "error") {
      out.verb = T.error;
      out.meta = "";
      out.aria = T.error;
    } else {
      out.verb = st === "playing" ? T.pause : T.resume;
      out.meta = clock(t);
      out.aria = st === "playing" ? T.pause : T.resume + " · " + clock(t);
    }
    return out;
  }
  function trigger(button, key, paint) {
    button.addEventListener("click", function () {
      start(key);
    });
    painters.push(function () {
      var v = view(key);
      attr(button, "data-state", v.state);
      attr(button, "aria-label", v.aria);
      set(button, "--p", v.p.toFixed(2) + "%");
      paint(v);
    });
  }

  // ----- playing -----
  function keep(now) {
    if (!cur) return write(KEEP, null);
    var stamp = Date.now();
    if (!now && stamp - saved < 1000) return;
    saved = stamp;
    write(KEEP, JSON.stringify({ key: cur, t: Math.floor(pos[cur] || 0) }));
  }
  function speed() {
    audio.defaultPlaybackRate = rate;
    audio.playbackRate = rate;
  }
  function failed(key) {
    if (cur !== key) return;
    state = "error";
    render();
  }
  function start(key) {
    var it = items[key];
    if (!it) return;
    if (cur === key && loaded === key && (state === "loading" || !audio.paused)) {
      state = "paused";
      audio.pause();
      return render();
    }
    if (cur && cur !== key) keep(true);
    var fresh = loaded !== key || state === "error";
    cur = key;
    if (fresh) {
      if (!audio.paused) audio.pause();
      state = "loading";
      loaded = key;
      want = pos[key] > 1 ? pos[key] : 0;
      audio.src = it.src;
      speed();
      text(dock.querySelector("[role=status]"), fill(T.playing, { title: it.title }));
    }
    var playing = audio.play();
    if (playing && playing.catch) {
      playing.catch(function (error) {
        if (cur !== key || error.name === "AbortError") return;
        if (error.name === "NotAllowedError") state = "paused";
        else state = "error";
        render();
      });
    }
    keep(true);
    render();
  }
  function toggle() {
    if (cur) start(cur);
    else if (offer) start(offer);
  }
  function seek(t) {
    if (!cur) return;
    t = Math.max(0, Math.min(length(cur) - 1, t));
    pos[cur] = t;
    if (loaded === cur && audio.readyState > 0) audio.currentTime = t;
    else want = t;
    keep(true);
    render();
  }
  function ended() {
    if (!cur) return;
    pos[cur] = 0;
    cur = null;
    loaded = null;
    state = "paused";
    keep(true);
    if (sheet.open) sheet.close();
    render();
  }

  audio.addEventListener("loadedmetadata", function () {
    if (want > 1 && want < audio.duration - 1) audio.currentTime = want;
    want = 0;
    speed();
  });
  audio.addEventListener("playing", function () {
    if (!cur) return;
    state = "playing";
    speed();
    render();
  });
  audio.addEventListener("pause", function () {
    if (!cur || audio.ended || state === "loading") return;
    state = "paused";
    pos[cur] = audio.currentTime;
    keep(true);
    render();
  });
  audio.addEventListener("timeupdate", function () {
    if (!cur || loaded !== cur || state === "loading" || want) return;
    pos[cur] = audio.currentTime;
    keep(false);
    render();
  });
  audio.addEventListener("durationchange", render);
  audio.addEventListener("ended", ended);
  audio.addEventListener("error", function () {
    failed(loaded);
  });
  window.addEventListener("pagehide", function () {
    if (cur && loaded === cur && state !== "loading") pos[cur] = audio.currentTime || pos[cur];
    keep(true);
  });

  // ----- the bar at the foot, and the full player -----
  var dk = {
    main: dock.querySelector(".dk-main"), title: dock.querySelector(".dk-txt b"),
    sub: dock.querySelector(".dk-txt span"), play: dock.querySelector(".dk-play"), open: dock.querySelector(".dk-open"),
  };
  var pl = {
    tag: sheet.querySelector(".pl-tag"), part: sheet.querySelector(".pl-part b"), range: sheet.querySelector("input"),
    knots: sheet.querySelector(".knots"), cur: sheet.querySelector(".pl-cur"), rem: sheet.querySelector(".pl-rem"),
    play: sheet.querySelector(".pl-play"), select: sheet.querySelector("select"), thread: sheet.querySelector(".thread"),
  };
  function open() {
    if (!cur || sheet.open) return;
    if (phone.matches) sheet.showModal();
    else sheet.show();
    root.classList.add("listen-open");
    render();
  }
  function close() {
    root.classList.remove("listen-open");
    if (sheet.open) sheet.close();
  }
  sheet.addEventListener("close", function () {
    root.classList.remove("listen-open");
    render();
    // Browsers that do not focus a button on a tap have nowhere to return the focus to: give it to the bar.
    var at = document.activeElement;
    var back = window.getComputedStyle(dock).display !== "none" ? dk.main : document.querySelector(".lb-open:not([hidden])");
    if (back && (!at || at === document.body || sheet.contains(at))) back.focus();
  });
  sheet.addEventListener("click", function (event) {
    if (event.target === sheet) close();
  });
  sheet.querySelector(".sheet-close").addEventListener("click", close);
  dk.main.addEventListener("click", function () {
    if (cur) open();
    else toggle();
  });
  dk.play.addEventListener("click", toggle);
  dk.open.addEventListener("click", open);
  pl.play.addEventListener("click", toggle);
  pl.range.addEventListener("input", function () {
    seek(Number(pl.range.value));
  });
  Array.prototype.forEach.call(sheet.querySelectorAll("[data-skip]"), function (button) {
    button.addEventListener("click", function () {
      seek((pos[cur] || 0) + Number(button.dataset.skip));
    });
  });
  pl.select.addEventListener("change", function () {
    rate = Number(pl.select.value);
    write(RATE, String(rate));
    speed();
    render();
  });
  // K, J and L and the arrows, only with the focus inside the player or the bar; Space is left to the page.
  function keys(event) {
    if (event.altKey || event.ctrlKey || event.metaKey || !cur) return;
    var key = event.key.toLowerCase();
    if (key === "escape" && sheet.open) return close();
    var field = /^(select|input)$/i.test(event.target.tagName);
    var step = { j: -15, l: 30, arrowleft: -5, arrowright: 5 }[key];
    if (key === "k") toggle();
    else if (step && !(field && key.indexOf("arrow") === 0)) seek((pos[cur] || 0) + step);
    else return;
    event.preventDefault();
  }
  sheet.addEventListener("keydown", keys);
  dock.addEventListener("keydown", keys);
  // Nothing here offers the file itself: no menu on the player.
  function plain(node) {
    node.addEventListener("contextmenu", function (event) {
      event.preventDefault();
    });
  }
  plain(dock);
  plain(sheet);

  function knots(key) {
    if (knotted === key) return;
    knotted = key;
    pl.knots.textContent = "";
    if (!items[key].parts) return;
    starts(key).forEach(function (start, i) {
      if (!i) return;
      var knot = el("i");
      set(knot, "--at", (start * 100).toFixed(2) + "%");
      pl.knots.appendChild(knot);
    });
  }
  function session(v) {
    if (!("mediaSession" in navigator) || !window.MediaMetadata) return;
    var it = items[cur], title = v.part || it.title;
    var now = navigator.mediaSession.metadata;
    if (!now || now.title !== title || now.album !== it.label) {
      navigator.mediaSession.metadata = new window.MediaMetadata({
        title: title, artist: T.name, album: it.parts ? it.title + " · " + T.site : it.label + " · " + T.site,
        artwork: [{ src: "/images/authors/otto.jpg", sizes: "600x600", type: "image/jpeg" }],
      });
    }
    navigator.mediaSession.playbackState = v.state === "playing" ? "playing" : "paused";
  }
  function handlers() {
    if (!("mediaSession" in navigator)) return;
    var all = {
      play: toggle,
      pause: function () {
        audio.pause();
      },
      seekbackward: function () {
        seek((pos[cur] || 0) - 15);
      },
      seekforward: function () {
        seek((pos[cur] || 0) + 30);
      },
      seekto: function (details) {
        seek(details.seekTime);
      },
    };
    Object.keys(all).forEach(function (name) {
      try {
        navigator.mediaSession.setActionHandler(name, all[name]);
      } catch (e) { /* an action this browser does not know */ }
    });
  }

  function room() {
    var style = window.getComputedStyle(dock);
    var shown = !dock.hidden && style.display !== "none" && style.visibility !== "hidden";
    set(root, "--dock-room", (shown ? dock.offsetHeight + (phone.matches ? 0 : 28) : 0) + "px");
  }
  function render() {
    painters.forEach(function (paint) {
      paint();
    });
    root.classList.toggle("listen-active", !!cur);
    boxes.forEach(function (box) {
      box.open.hidden = box.key !== cur;
    });
    var shown = cur || offer;
    if (!shown) return;
    var it = items[shown], v = view(shown);
    attr(dock, "data-state", cur ? v.state : "idle");
    attr(dk.play, "data-state", cur ? v.state : "idle");
    set(dock, "--p", (cur ? v.p : 0).toFixed(2) + "%");
    if (cur) {
      text(dk.title, v.part || it.title);
      var line = v.state === "paused" ? T.resume + " · " + clock(v.t) : v.state === "playing"
        ? clock(v.t) + " · −" + clock(length(cur) - v.t) + (rate === 1 ? "" : " · " + rate + "×") : v.verb;
      text(dk.sub, line + " · " + it.label);
      attr(dk.main, "aria-label", T.open);
      attr(dk.play, "aria-label", v.aria);
      attr(dk.play, "aria-hidden", null);
      attr(dk.play, "tabindex", null);
    } else {
      text(dk.title, (shown === newest ? T.today : T.part) + " · " + mins(it.seconds));
      text(dk.sub, (it.parts ? day(it.date) : it.title) + " · " + fill(T.reader, { name: T.name }));
      attr(dk.main, "aria-label", v.aria);
      attr(dk.play, "aria-hidden", "true");
      attr(dk.play, "tabindex", "-1");
      attr(dk.play, "aria-label", null);
    }
    if (cur) {
      var total = length(cur);
      knots(cur);
      text(pl.tag, it.label);
      text(pl.part, v.part || it.title);
      attr(pl.range, "max", String(Math.floor(total)));
      if (document.activeElement !== pl.range || state === "playing") pl.range.value = String(Math.floor(v.t));
      attr(pl.range, "aria-valuetext", clock(v.t) + " / " + clock(total));
      set(pl.thread, "--p", v.p.toFixed(2) + "%");
      text(pl.cur, clock(v.t));
      text(pl.rem, "−" + clock(total - v.t));
      attr(pl.play, "data-state", v.state);
      attr(pl.play, "aria-label", v.state === "playing" ? T.pause : v.state === "loading" ? T.loading : T.play);
      if (pl.select.value !== String(rate)) pl.select.value = String(rate);
      session(v);
    }
    room();
  }

  // ----- the triggers -----
  function tag(slot, key) {
    var button = slot.querySelector("button");
    var verb = button.querySelector("b"), meta = button.querySelector(".otto-meta");
    trigger(button, key, function (v) {
      text(verb, v.verb);
      text(meta, v.state === "idle" ? v.meta : v.state === "paused" ? "· " + v.meta : "");
    });
    plain(button);
    slot.hidden = false;
  }
  function box(node, key) {
    var it = items[key], button = node.querySelector(".ringbtn");
    var verb = node.querySelector(".lb-verb b"), time = node.querySelector(".lb-time");
    var entry = { key: key, open: node.querySelector(".lb-open") };
    text(node.querySelector(".pl-tag"), it.label);
    trigger(button, key, function (v) {
      text(verb, v.state === "idle" ? (it.parts ? T.episode : T.part) : v.state === "paused" ? T.resume + " · " + clock(v.t) : v.verb);
      text(time, v.state === "idle" ? mins(it.seconds) : (it.parts && v.part ? v.part + " · " : "") + clock(v.t) + " / " + clock(length(key)));
    });
    entry.open.addEventListener("click", open);
    plain(node);
    boxes.push(entry);
    node.hidden = false;
  }
  function chip(list, icon, label, none) {
    var item = el("li"), mark = el("span", "chip ep-chip" + (none ? " none" : ""));
    mark.appendChild(ic(icon, true));
    mark.appendChild(document.createTextNode(label));
    item.appendChild(mark);
    list.appendChild(item);
  }
  function row(list, key, kind) {
    var it = items[key], item = el("li"), button = el("button");
    button.type = "button";
    var name = el("span", "nm");
    if (kind) name.appendChild(el("small", "", kind));
    name.appendChild(document.createTextNode(it.title));
    var meta = el("span", "d");
    button.appendChild(pp(el("span", "pp")));
    button.appendChild(name);
    button.appendChild(el("span", "dots"));
    button.appendChild(meta);
    trigger(button, key, function (v) {
      text(meta, v.state === "idle" ? v.meta : v.state === "paused" ? v.verb + " · " + v.meta : v.meta || v.verb);
    });
    item.appendChild(button);
    list.appendChild(item);
  }
  function all(node, editions) {
    var cards = el("div", "eps");
    editions.forEach(function (edition, index) {
      var key = edition.date + "/episode", it = items[key];
      if (!it) return;
      var card = el("article", "ep"), top = el("div", "ep-top"), play = pp(el("button", "fb"));
      play.type = "button";
      var now = el("p", "ep-now");
      top.appendChild(play);
      top.appendChild(el("h2", "", day(edition.date)));
      top.appendChild(el("span", "ep-dur", mins(it.seconds)));
      card.appendChild(top);
      trigger(play, key, function (v) {
        now.hidden = v.state === "idle";
        text(now, v.state === "idle" ? "" : (v.part ? v.part + " · " : "") + (v.state === "paused" ? T.resume + " · " : "")
          + (v.meta ? v.meta + " / " + clock(length(key)) : v.verb));
      });
      var parts = edition.parts.filter(function (p) {
        return p.kind !== "opening" && p.kind !== "closing" && items[edition.date + "/" + p.id];
      });
      var articles = parts.filter(function (p) {
        return p.kind === "article";
      });
      var inside = el("ul", "ep-inside");
      inside.setAttribute("aria-label", T.inside);
      if (articles.length) chip(inside, "page", articles.length === 1 ? T.article_one : fill(T.articles, { n: articles.length }));
      else chip(inside, "page", T.no_article, true);
      parts.forEach(function (p) {
        if (p.kind !== "article") chip(inside, p.kind === "wos" ? "broom" : p.kind === "timeline" ? "line" : "page", p.title[lang]);
      });
      card.appendChild(inside);
      card.appendChild(now);
      var fold = el("details", "listen-fold");
      fold.open = index === 0;
      fold.appendChild(el("summary", "", T.parts));
      var toc = el("ol", "ep-toc");
      parts.forEach(function (p) {
        row(toc, edition.date + "/" + p.id, p.kind === "article" ? T.article : "");
      });
      fold.appendChild(toc);
      card.appendChild(fold);
      var along = el("details", "listen-fold");
      along.appendChild(el("summary", "", T.text));
      edition.parts.forEach(function (p) {
        ((edition.text[p.id] || {})[lang] || "").split("\n").forEach(function (line) {
          if (line) along.appendChild(el("p", "", line));
        });
      });
      card.appendChild(along);
      cards.appendChild(card);
    });
    plain(cards);
    node.appendChild(cards);
    node.hidden = false;
  }

  fetch("/audio/latest.json")
    .then(function (response) {
      return response.ok ? response.json() : { editions: [] };
    })
    .then(function (manifest) {
      var editions = manifest.editions || [];
      catalogue(editions);
      if (!newest) return;
      rate = Number(read(RATE));
      if (RATES.indexOf(rate) < 0) rate = 1;
      Array.prototype.forEach.call(document.querySelectorAll("[data-listen-tag]"), function (slot) {
        var key = find(editions, slot.dataset.listenTag);
        if (key) tag(slot, key);
      });
      Array.prototype.forEach.call(document.querySelectorAll("[data-listen]"), function (node) {
        if (node.dataset.listen === "all") return all(node, editions);
        var key = find(editions, node.dataset.listen);
        if (key) box(node, key);
      });
      offer = boxes.length ? boxes[0].key : newest;
      // What was playing on the page before: back in the bar, paused, one tap from going on.
      try {
        var kept = JSON.parse(read(KEEP) || "null");
        if (kept && items[kept.key] && kept.t >= 0) {
          cur = kept.key;
          pos[cur] = Math.min(Number(kept.t) || 0, items[cur].seconds);
        }
      } catch (e) { /* a store somebody else wrote to */ }
      handlers();
      dock.hidden = false;
      root.classList.add("listen-on");
      render();
      if (window.ResizeObserver) new window.ResizeObserver(room).observe(dock);
      window.addEventListener("resize", room);
    })
    .catch(function () {});
})();
