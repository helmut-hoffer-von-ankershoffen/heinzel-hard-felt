// Otto reads: one hidden <audio> for the whole page, so only one thing plays at a time. What exists is read from
// /audio/latest.json; every trigger (Otto's speech tag on a teaser or under a title, a row on /listen/) stays
// hidden until there is something to play, and no audio is fetched before somebody presses play. Triggers only
// play, pause and show state; scrubbing, skipping and speed live in the full player the felt bar opens.
// Everything from the manifest is set as text; progress reaches the stylesheet through --p (the CSP allows
// style.setProperty, not style attributes).
// The captions ("CC" in the full player) are on unless the reader switched them off, and are fetched once an item
// plays: a panel in the full player that follows the audio, and one line on the bar. The full player opens
// whenever playback starts, unless the reader collapsed it; both choices are kept on the device.
(function () {
  "use strict";
  var dock = document.querySelector(".dock");
  var sheet = document.querySelector("dialog.sheet");
  if (!dock || !sheet || !window.fetch) return;
  // The Shorts stream hides the player bar: nothing to read the manifest for.
  if (document.querySelector(".stream-app")) return;
  var audio = dock.querySelector("audio");
  var root = document.documentElement;
  var lang = root.lang.slice(0, 2);
  var T = JSON.parse(dock.dataset.strings);
  var SVG = "http://www.w3.org/2000/svg";
  var KEEP = "hardfelt-listen";
  var RATE = "hardfelt-listen-rate";
  var RATES = [0.75, 1, 1.25, 1.5, 1.75, 2];
  var TEXT = "hardfelt-listen-text";
  var still = window.matchMedia("(prefers-reduced-motion: reduce)");
  var phone = window.matchMedia("(max-width: 760px)");

  var items = {}; // key ("2026-12-05/timeline") -> what can be played
  var newest = null; // the newest episode's key
  var pos = {}; // key -> seconds, the place kept for everything that was started
  var cur = null; // the key in the player
  var loaded = null; // the key whose file is in the audio element
  var state = "paused"; // of cur: loading, playing, paused, error
  var want = 0; // where to start once the file's length is known
  var painters = []; // one per trigger
  var offer = null; // what the idle bar offers
  var held = null; // the place as it was found in the store: written back as it is until something is played or moved
  var lent = false; // the bar offers this page's own piece, not started: that is no place to keep
  var rate = 1;
  var knotted = null;
  var saved = 0;
  var wanted = true; // the captions: on unless switched off, kept on the device
  var shut = false; // the full player collapsed by the reader: kept on the device (in KEEP)
  var caps = {}; // key -> {state: "loading" | "ready" | "none", cues: [{s, e, t}], parts: [{id, s}]}
  var listed = null; // the key whose cues are in the panel
  var nodes = []; // the cues' buttons
  var at = -1; // the cue being read
  var stop = null; // the one cue Tab stops at: the arrows walk the rest
  var follow = true; // the panel keeps the cue being read in the middle, until the reader scrolls it
  var frame = 0;
  var quiet = false; // a focus set from here, not by the reader
  var cut = { key: null, i: -1, width: 0, lines: [], ends: [] }; // the cue on the bar, cut into lines that fit
  var wide = 0; // the width of the bar's line, measured once per size
  var pen = null;
  var told = { key: null, play: false, half: false }; // what analytics.js was told about the file in the element

  // ----- what the measurement may hear -----
  // Only a DOM event on the document: analytics.js decides whether anything goes to Google (only with consent).
  // Once per file loaded: its first play, its half and its end. No place, no speed, nothing about the reader.
  function tell(what) {
    if (!loaded) return;
    if (told.key !== loaded) told = { key: loaded, play: false, half: false };
    if (what !== "complete" && told[what]) return;
    if (what !== "complete") told[what] = true;
    var it = items[loaded] || {};
    document.dispatchEvent(new CustomEvent("hardfelt:audio", { detail: {
      what: what, id: loaded, kind: it.parts ? "episode" : it.kind || "part", lang: lang,
      seconds: Math.round(audio.duration || it.seconds || 0),
    } }));
  }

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
  // What is fixed to the foot stands there by the stylesheet alone (bottom: 0). Safari itself can draw less than it
  // lays out (iOS 26 cut fixed content off at its bottom toolbar when its two viewports disagreed), and then the bar's
  // controls are out of sight: there whatever the layout viewport reaches below the visual one is handed to the
  // stylesheet as --vv-lift, which raises the bar, the full player and the consent banner.
  // Only there. Chrome and every other browser on an iPhone keep fixed content above their own toolbars, but lay the
  // page out under them for a moment while it opens and correct that without an event: a lift taken in that moment
  // stayed, and the bars hung a hand's breadth too high until the first scroll (the owner's iPhone, 24 December 2026).
  // For the same reason a gap in Safari counts only once it has held, and is looked at again as long as it is there.
  // Nothing while zoomed in (the visual viewport is then a part of the page) or while a keyboard is up.
  var gauge = document.body.appendChild(el("i", "vv-gauge"));
  var safari = /\bVersion\/[\d.]+.* Safari\//.test(navigator.userAgent); // the others name themselves (CriOS, FxiOS) or nothing
  var HELD = 200; // milliseconds
  var lifting = 0, last = 0, since = 0, again = 0;
  function lift() {
    lifting = 0;
    var view = window.visualViewport, gap = 0;
    if (safari && view && Math.abs(view.scale - 1) < 0.01) {
      gap = Math.round(gauge.getBoundingClientRect().bottom - (view.offsetTop + view.height));
      if (gap < 2 || gap > 160) gap = 0;
    }
    var now = Date.now();
    if (gap !== last) { last = gap; since = now; }
    if (!gap || now - since >= HELD) set(root, "--vv-lift", gap + "px");
    window.clearTimeout(again);
    if (gap) again = window.setTimeout(relift, 250);
  }
  function relift() {
    if (!lifting) lifting = window.requestAnimationFrame ? window.requestAnimationFrame(lift) : window.setTimeout(lift, 50);
  }
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", relift);
    window.visualViewport.addEventListener("scroll", relift);
  }
  if (safari && window.ResizeObserver) new ResizeObserver(relift).observe(gauge); // the layout viewport changes without an event, too
  window.addEventListener("resize", relift);
  window.addEventListener("orientationchange", relift);
  window.addEventListener("pageshow", relift);
  lift();

  function attr(node, name, value) {
    if (value === null) node.removeAttribute(name);
    else if (node.getAttribute(name) !== value) node.setAttribute(name, value);
  }

  // ----- what there is to play -----
  // A caption file of this site, in this language; anything else is no captions.
  function file(captions) {
    var url = captions && captions[lang];
    return typeof url === "string" && url.charAt(0) === "/" && url.charAt(1) !== "/" ? url : null;
  }
  // Where each part of an episode starts, in seconds, when the manifest says so for every part.
  function marks(list, count) {
    if (!Array.isArray(list) || list.length !== count) return null;
    return list.every(function (start, i) {
      return typeof start === "number" && isFinite(start) && start >= 0 && (!i || start >= list[i - 1]);
    }) ? list : null;
  }
  function catalogue(editions) {
    editions.forEach(function (edition) {
      var when = day(edition.date);
      if (!edition.src || !edition.src[lang]) return;
      var key = edition.date + "/episode";
      items[key] = {
        key: key, date: edition.date, title: T.episode_name + " " + when, label: T.episode_name + " · " + when,
        name: "", seconds: edition.seconds[lang], src: edition.src[lang], captions: file(edition.captions),
        parts: edition.parts.map(function (p) {
          return { id: p.id, title: p.title[lang], seconds: p.seconds[lang] };
        }),
        marks: marks((edition.starts || {})[lang], edition.parts.length),
      };
      if (!newest) newest = key;
      edition.parts.forEach(function (p) {
        if (!p.src || !p.src[lang]) return;
        var k = edition.date + "/" + p.id;
        items[k] = {
          key: k, date: edition.date, title: p.title[lang], name: p.title[lang], kind: p.kind,
          label: p.kind === "article" ? T.article + " · " + when : when,
          seconds: p.seconds[lang], src: p.src[lang], parts: null, captions: file(p.captions), ep: key, id: p.id,
        };
      });
    });
  }
  // The newest edition that has what a tag asks for: "episode", or a part's id; on a given day, when it names one.
  function find(editions, what, day) {
    for (var i = 0; i < editions.length; i++) {
      if (day && editions[i].date !== day) continue;
      var key = editions[i].date + "/" + what;
      if (items[key]) return key;
    }
    return null;
  }
  function length(key) {
    var it = items[key];
    return key === loaded && isFinite(audio.duration) && audio.duration > 0 ? audio.duration : it.seconds;
  }
  // The part of an episode a moment falls in, as shares of the file: from the manifest's starts, else from the
  // parts' lengths, which leave out the pauses between parts and so are scaled to the file's real length.
  function starts(key) {
    var it = items[key], total = 0, sum = 0;
    if (it.marks) {
      total = length(key);
      return it.marks.map(function (start) {
        return Math.min(1, start / total);
      });
    }
    it.parts.forEach(function (p) {
      total += p.seconds;
    });
    return it.parts.map(function (p) {
      var start = total ? sum / total : 0;
      sum += p.seconds;
      return start;
    });
  }
  // The same in seconds of this language's file.
  function begins(key) {
    var it = items[key], total = length(key);
    return it.marks ? it.marks.slice() : starts(key).map(function (share) {
      return share * total;
    });
  }
  function index(key, t) {
    var found = 0;
    begins(key).forEach(function (from, i) {
      if (t >= from - 0.05) found = i;
    });
    return found;
  }
  function partAt(key, t) {
    var it = items[key];
    if (!it.parts) return it.name;
    return it.parts.length ? it.parts[index(key, t)].title : "";
  }
  // A place is kept as the piece it is in and the seconds into that piece: every language's episode has the same
  // pieces at other times, so seconds into a file say something else in each language.
  function place(key, t) {
    var it = items[key];
    if (!it.parts || !it.parts.length) return { p: it.id || "", s: Math.round(t * 10) / 10 };
    var i = index(key, t);
    return { p: it.parts[i].id, s: Math.max(0, Math.round((t - begins(key)[i]) * 10) / 10) };
  }
  // Where that is in this language's file; null for a piece this episode does not have.
  function spot(key, id, s) {
    var it = items[key];
    if (!it.parts || !it.parts.length) return Math.min(s, Math.max(0, it.seconds - 1));
    var from = begins(key), found = null;
    it.parts.forEach(function (p, i) {
      var to = i + 1 < from.length ? from[i + 1] : length(key);
      if (p.id === id && found === null) found = Math.max(from[i], Math.min(from[i] + s, to - 1));
    });
    return found;
  }

  // A part plays inside its day's episode when there is one: the player is the episode's, put at the part's start.
  // Where the part is in the episode, in seconds; null for what is its own file.
  function span(key) {
    var it = items[key], ep = it.ep && items[it.ep];
    if (!ep) return null;
    var i = -1;
    ep.parts.forEach(function (p, n) {
      if (p.id === it.id) i = n;
    });
    if (i < 0) return null;
    var from = begins(it.ep);
    return { ep: it.ep, from: from[i], to: i + 1 < from.length ? from[i + 1] : length(it.ep) };
  }
  // Whether a trigger's thing is what the player is on: the file itself, or the part's stretch of the episode.
  function within(key) {
    if (key === cur) return true;
    var sp = cur && span(key);
    return !!sp && sp.ep === cur && (pos[cur] || 0) >= sp.from - 0.5 && (pos[cur] || 0) < sp.to;
  }
  // ----- what a trigger shows -----
  function view(key, idle) {
    var it = items[key], t = pos[key] || 0, on = within(key), sp = span(key), total = length(key);
    if (sp && on && key !== cur) {
      t = Math.max(0, (pos[cur] || 0) - sp.from);
      total = sp.to - sp.from;
    }
    var st = on && state !== "paused" ? state : t > 1 ? "paused" : "idle";
    var out = { state: st, p: Math.min(100, (t / total) * 100), t: t, total: total, part: partAt(key, t) };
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
      play(key);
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
  // What is kept: the episode (or the file of a piece that has none), the piece the place is in (p), the seconds
  // into that piece (s), and for older readers of the store the seconds into this language's file (t, l).
  function keep(now) {
    if (held) {
      held.o = shut ? 0 : 1; // a visit moves nothing: the place stays as it was written, in whatever language
      return write(KEEP, JSON.stringify(held));
    }
    if (!cur || lent) return write(KEEP, shut ? '{"o":0}' : null); // nothing to resume, but a collapsed player stays collapsed
    var stamp = Date.now();
    if (!now && stamp - saved < 1000) return;
    saved = stamp;
    var key = cur, t = pos[cur] || 0, sp = span(cur);
    if (sp) {
      key = sp.ep; // a piece of an episode is kept as a place in the episode
      t = Math.min(sp.from + t, sp.to - 1);
    }
    var at = place(key, t);
    write(KEEP, JSON.stringify({ key: key, t: Math.floor(t), o: shut ? 0 : 1, l: lang, p: at.p, s: at.s }));
  }
  // The place the store holds, in this language's file. One written before places were kept by piece has only
  // seconds into a file: they are read as this page's language, once, and kept by piece from then on.
  function recall(kept) {
    var it = kept && typeof kept.key === "string" && items[kept.key];
    if (!it || !(kept.t >= 0)) return;
    var key = kept.key, id = kept.p, s = Number(kept.s), whole = typeof id === "string" && s >= 0 && typeof kept.l === "string";
    if (it.ep && items[it.ep]) { // a piece that was played as its own file
      if (!whole && !(kept.t >= 1)) return; // or only offered, on its own page: that was no place
      if (!whole) {
        id = it.id;
        s = Number(kept.t) || 0;
      }
      key = it.ep;
      whole = false;
    }
    var t = typeof id === "string" && s >= 0 ? spot(key, id, s) : null;
    if (t === null) {
      t = Math.min(Number(kept.t) || 0, items[key].seconds);
      whole = false;
    }
    cur = key;
    pos[key] = t;
    if (whole) held = { key: key, t: kept.t, o: shut ? 0 : 1, l: kept.l, p: id, s: s };
    else {
      var at = place(key, t);
      held = { key: key, t: Math.floor(t), o: shut ? 0 : 1, l: lang, p: at.p, s: at.s };
      keep(true);
    }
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
    held = null;
    lent = false;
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
    if (phone.matches || !shut) open(); // a phone's player always opens on a play: it is the player, the bar its mini form
  }
  // What a tag or row asks for. A part plays inside its day's episode, at the part's start, and goes on with
  // the next part when it ends; a part with no episode plays as its own file and stops.
  function play(key) {
    var sp = items[key] && span(key), into = 0;
    if (sp && cur === key) { // this page's own piece, offered by the bar and not started
      into = Math.min(pos[key] || 0, Math.max(0, sp.to - sp.from - 1));
      cur = null;
    }
    if (!sp || within(key)) return start(sp ? sp.ep : key);
    var ep = sp.ep, going = cur === ep && loaded === ep && state !== "error";
    pos[ep] = sp.from + into;
    if (!going) return start(ep);
    if (audio.readyState > 0) audio.currentTime = sp.from;
    else want = sp.from;
    if (audio.paused && state !== "loading") return start(ep);
    keep(true);
    render();
    if (phone.matches || !shut) open(); // a phone's player always opens on a play: it is the player, the bar its mini form
  }
  function toggle() {
    if (cur) play(cur);
    else if (offer) play(offer);
  }
  function seek(t, edge) {
    if (!cur) return;
    t = Math.max(0, Math.min(length(cur) - (edge || 1), t));
    held = null;
    lent = false;
    pos[cur] = t;
    if (loaded === cur && audio.readyState > 0) audio.currentTime = t;
    else want = t;
    keep(true);
    render();
  }
  function ended() {
    if (!cur) return;
    tell("complete");
    told = { key: null, play: false, half: false };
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
    tell("play");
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
    if (audio.duration && audio.currentTime >= audio.duration / 2) tell("half");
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
    line: dock.querySelector(".dk-cc"), word: dock.querySelector(".dk-short i"), length: dock.querySelector(".dk-short span"), less: dock.querySelector(".dk-less"),
  };
  // The bar is a small button until somebody wants to hear something (owner, 25 December 2026): a press plays and
  // opens it, and its own arrow makes it small again, also while it plays.
  var small = true;
  function shrink(on) {
    small = on;
    root.classList.toggle("listen-small", on);
    wide = 0;
    render();
  }
  root.classList.add("listen-small");
  audio.addEventListener("play", function () {
    if (small) shrink(false);
  });
  dock.addEventListener("click", function (event) {
    if (!small) return;
    if (event.target.closest(".dk-open")) { // only looked at: the full player, nothing starts
      shrink(false);
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    shrink(false);
    if (state === "paused") toggle();
    dk.main.focus({ preventScroll: true });
  }, true);
  dk.less.addEventListener("click", function () {
    shrink(true);
    dk.main.focus({ preventScroll: true });
  });
  var pl = {
    tag: sheet.querySelector(".pl-when"), part: sheet.querySelector(".pl-part b"), range: sheet.querySelector("input"),
    knots: sheet.querySelector(".knots"), cur: sheet.querySelector(".pl-cur"), rem: sheet.querySelector(".pl-rem"),
    play: sheet.querySelector(".pl-play"), select: sheet.querySelector("select"), thread: sheet.querySelector(".thread"),
  };
  var tx = {
    button: sheet.querySelector(".cc-btn"), panel: sheet.querySelector(".cc"), scroll: sheet.querySelector(".cc-scroll"),
    list: sheet.querySelector(".cc-list"), note: sheet.querySelector(".cc-note"), follow: sheet.querySelector(".cc-follow"),
  };
  function open() {
    if (!cur || sheet.open) return;
    if (shut) {
      shut = false;
      keep(true);
    }
    if (phone.matches) sheet.showModal();
    else sheet.show();
    root.classList.add("listen-open");
    resume();
    render();
    settle(true);
  }
  function close() {
    root.classList.remove("listen-open");
    if (sheet.open) sheet.close();
  }
  sheet.addEventListener("close", function () {
    root.classList.remove("listen-open");
    if (cur && !shut) {
      shut = true; // collapsed by the reader (the end of an episode closes it with nothing in the player)
      keep(true);
    }
    if (state === "paused") shrink(true); // nothing plays: the button again; while it plays the bar stays, with its arrow
    else render();
    // Browsers that do not focus a button on a tap have nowhere to return the focus to: give it to the bar.
    var at = document.activeElement;
    var back = window.getComputedStyle(dock).display !== "none" ? dk.main : null;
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
  dk.line.addEventListener("click", open);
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

  // ----- the text as it is read -----
  function load(key) {
    var entry = caps[key] = { state: "loading", cues: [], parts: [] };
    fetch(items[key].captions)
      .then(function (response) {
        if (!response.ok) throw new Error("no captions");
        return response.json();
      })
      .then(function (doc) {
        var cues = [];
        (Array.isArray(doc.cues) ? doc.cues : []).forEach(function (cue) {
          if (!cue || typeof cue.s !== "number" || !isFinite(cue.s) || typeof cue.t !== "string" || !cue.t.trim()) return;
          cues.push({ s: cue.s, e: typeof cue.e === "number" && cue.e > cue.s ? cue.e : cue.s + 4, t: cue.t.trim() });
        });
        if (!cues.length) throw new Error("no captions");
        cues.sort(function (a, b) {
          return a.s - b.s;
        });
        entry.cues = cues;
        entry.parts = (Array.isArray(doc.parts) ? doc.parts : []).filter(function (part) {
          return part && typeof part.id === "string" && typeof part.s === "number" && isFinite(part.s);
        });
        entry.state = "ready";
      })
      .catch(function () {
        entry.state = "none"; // said nowhere; the audio plays on
      })
      .then(render);
  }
  // The cues as a list of buttons, an episode's with a sewn label where each part begins.
  function list(key) {
    if (listed === key) return;
    listed = key;
    nodes = [];
    at = -1;
    stop = null;
    tx.list.textContent = "";
    var it = items[key], heads = it.parts ? caps[key].parts.slice() : [];
    caps[key].cues.forEach(function (cue, i) {
      while (heads.length && cue.s >= heads[0].s - 0.05) {
        var id = heads.shift().id, title = "";
        it.parts.forEach(function (p) {
          if (p.id === id) title = p.title;
        });
        if (!title) continue;
        var head = el("li", "cc-part");
        head.appendChild(el("span", "pl-tag", title));
        tx.list.appendChild(head);
      }
      var item = el("li"), button = el("button", "cue", cue.t);
      button.type = "button";
      button.dataset.i = String(i);
      button.dataset.s = String(cue.s);
      button.tabIndex = -1;
      item.appendChild(button);
      tx.list.appendChild(item);
      nodes.push(button);
    });
  }
  function moment() {
    return cur === loaded && state === "playing" ? audio.currentTime : pos[cur] || 0;
  }
  // The last cue that has begun: a pause between two sentences keeps the one just read.
  function cueAt(cues, t) {
    var lo = 0, hi = cues.length - 1, found = -1;
    while (lo <= hi) {
      var mid = (lo + hi) >> 1;
      if (cues[mid].s <= t) {
        found = mid;
        lo = mid + 1;
      } else hi = mid - 1;
    }
    return found;
  }
  function mark(i) {
    var from = Math.max(0, Math.min(at, i)), to = Math.min(nodes.length - 1, Math.max(at, i));
    for (var n = from; n <= to; n++) {
      nodes[n].classList.toggle("past", n < i);
      attr(nodes[n], "aria-current", n === i ? "true" : null);
    }
    at = i;
    if (!tx.list.contains(document.activeElement)) tab(nodes[Math.max(i, 0)]);
  }
  function tab(node) {
    if (stop === node || !node) return;
    if (stop) stop.tabIndex = -1;
    stop = node;
    node.tabIndex = 0;
  }
  // The cue being read to the middle of the panel. The panel is scrolled, never the page.
  function settle(jump) {
    var node = nodes[Math.max(at, 0)];
    if (!node || !follow || !sheet.open || tx.panel.hidden || tx.scroll.hidden) return;
    var top = Math.max(0, Math.round(node.offsetTop - (tx.scroll.clientHeight - node.offsetHeight) / 2));
    if (Math.abs(tx.scroll.scrollTop - top) < 2) return;
    if (!tx.scroll.scrollTo) tx.scroll.scrollTop = top;
    else tx.scroll.scrollTo({ top: top, behavior: jump || still.matches ? "instant" : "smooth" });
  }
  function hold() {
    if (!follow || quiet) return;
    follow = false;
    tx.follow.hidden = false;
  }
  function resume() {
    follow = true;
    tx.follow.hidden = true;
  }
  // A long sentence does not fit the bar's one line: it is cut into lines that do, each shown for its share of
  // the sentence's time.
  function fits(words, glue, width) {
    var lines = [], line = "";
    words.forEach(function (word) {
      var longer = line ? line + glue + word : word;
      if (line && pen.measureText(longer).width > width && !/^[，。、；：！？”’）》,.;:!?)]+$/.test(word)) {
        lines.push(line);
        line = word;
      } else line = longer;
    });
    if (line) lines.push(line);
    return lines;
  }
  function lines(textOf, width) {
    var style = window.getComputedStyle(dk.line);
    pen = pen || document.createElement("canvas").getContext("2d");
    if (!pen || !pen.measureText) return [textOf];
    pen.font = style.fontStyle + " " + style.fontWeight + " " + style.fontSize + " " + style.fontFamily;
    var cjk = lang === "zh", glue = cjk ? "" : " ";
    var words = cjk ? textOf.match(/[\uD800-\uDBFF][\uDC00-\uDFFF]|[A-Za-z0-9.%-]+|[\s\S]/g) : textOf.split(/\s+/);
    var greedy = fits(words, glue, width);
    if (greedy.length < 2) return greedy;
    // The same number of lines, of even length: no last line of one word.
    var even = fits(words, glue, Math.min(width, (pen.measureText(textOf).width / greedy.length) * 1.12));
    return even.length === greedy.length ? even : greedy;
  }
  function caption(entry, i) {
    if (i < 0) {
      dk.line.hidden = true;
      return;
    }
    dk.line.hidden = false;
    if (!wide) wide = dk.line.clientWidth;
    if (wide < 60) return; // the bar is not laid out (behind the open player on a wide screen)
    var cue = entry.cues[i];
    if (cut.key !== cur || cut.i !== i || cut.width !== wide) {
      var parts = lines(cue.t, wide - 4), total = 0, sum = 0;
      parts.forEach(function (part) {
        total += part.length;
      });
      cut = { key: cur, i: i, width: wide, lines: parts, ends: parts.map(function (part) {
        sum += part.length;
        return sum / total;
      }) };
    }
    var share = (moment() - cue.s) / (cue.e - cue.s), n = 0;
    while (n < cut.lines.length - 1 && share >= cut.ends[n]) n++;
    text(dk.line, cut.lines[n]);
  }
  // The cue being read, in the panel and on the bar. Touches the page only when the cue or the bar's line changes.
  function sync() {
    var entry = caps[cur];
    var i = cueAt(entry.cues, moment());
    if (i !== at) {
      mark(i);
      settle(false);
    }
    caption(entry, i);
  }
  function tick() {
    frame = 0;
    if (!wanted || !cur || state !== "playing" || document.hidden || !caps[cur] || caps[cur].state !== "ready") return;
    sync();
    frame = window.requestAnimationFrame(tick);
  }
  function words() {
    // Captions that are not there (no file named, or it fails): no toggle, no panel, no line, no message.
    var has = !!(cur && items[cur].captions && !(caps[cur] && caps[cur].state === "none")), on = has && wanted;
    tx.button.hidden = !has;
    attr(tx.button, "aria-pressed", wanted ? "true" : "false");
    tx.panel.hidden = !on;
    sheet.classList.toggle("cc-on", on);
    // Fetched only for what is in the player, once it plays or the full player is open.
    if (on && !caps[cur] && (state === "playing" || state === "loading" || sheet.open)) load(cur);
    var entry = on ? caps[cur] : null, ready = !!entry && entry.state === "ready";
    if (on) {
      tx.scroll.hidden = !ready;
      tx.note.hidden = ready;
      text(tx.note, ready ? "" : T.loading);
      if (!ready) resume();
    }
    if (!ready) {
      dk.line.hidden = true;
      return;
    }
    var fresh = listed !== cur;
    list(cur);
    sync();
    if (fresh) settle(true);
    if (!frame && state === "playing" && !document.hidden && window.requestAnimationFrame) frame = window.requestAnimationFrame(tick);
  }
  tx.button.addEventListener("click", function () {
    wanted = !wanted;
    write(TEXT, wanted ? null : "0");
    if (wanted) {
      Object.keys(caps).forEach(function (key) {
        if (caps[key].state === "none") delete caps[key]; // asked for again: tried again
      });
      resume();
    }
    render();
    settle(true);
  });
  tx.list.addEventListener("click", function (event) {
    var button = event.target.closest ? event.target.closest(".cue") : null;
    if (!button || !cur || !caps[cur]) return;
    resume();
    seek(caps[cur].cues[Number(button.dataset.i)].s + 0.01, 0.25);
    settle(false);
  });
  tx.follow.addEventListener("click", function () {
    var focused = document.activeElement === tx.follow;
    resume();
    settle(false);
    if (focused && nodes[Math.max(at, 0)]) {
      quiet = true;
      nodes[Math.max(at, 0)].focus({ preventScroll: true });
      quiet = false;
    }
  });
  // The reader scrolls the panel: it stops following until "Follow". Told from what the reader does, since a
  // scroll event also comes from the panel following.
  tx.scroll.addEventListener("wheel", hold, { passive: true });
  tx.scroll.addEventListener("touchmove", hold, { passive: true });
  tx.scroll.addEventListener("pointerdown", function (event) {
    if (event.target === tx.scroll) hold(); // its scrollbar
  });
  tx.scroll.addEventListener("keydown", function (event) {
    if (/^(ArrowUp|ArrowDown|PageUp|PageDown|Home|End)$/.test(event.key)) hold();
  });
  // One Tab stop for the whole text, at the cue being read; Up, Down, Home and End walk the cues.
  tx.list.addEventListener("keydown", function (event) {
    var i = nodes.indexOf(document.activeElement);
    var to = { ArrowUp: i - 1, ArrowDown: i + 1, Home: 0, End: nodes.length - 1 }[event.key];
    if (i < 0 || to === undefined || !nodes[to] || event.altKey || event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    tab(nodes[to]);
    nodes[to].focus();
  });
  tx.list.addEventListener("focusout", function (event) {
    if (!tx.list.contains(event.relatedTarget)) tab(nodes[Math.max(at, 0)]);
  });
  tx.scroll.addEventListener("focusin", function (event) {
    if (event.target.matches && event.target.matches(":focus-visible")) hold(); // walking the cues with Tab
  });
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && cur) render();
  });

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
    set(root, "--dock-room", (shown ? dock.offsetHeight + (small ? 20 : phone.matches ? 0 : 28) : 0) + "px");
  }
  function resized() {
    wide = 0;
    room();
  }
  function render() {
    painters.forEach(function (paint) {
      paint();
    });
    root.classList.toggle("listen-active", !!cur);
    var shown = cur || offer;
    if (!shown) return;
    var it = items[shown], v = view(shown);
    attr(dock, "data-state", cur ? v.state : "idle");
    attr(dk.play, "data-state", cur ? v.state : "idle");
    set(dock, "--p", (cur ? v.p : 0).toFixed(2) + "%");
    var going = cur && v.t > 1;
    text(dk.word, cur && v.state === "playing" ? "" : (going ? T.resume : cur || shown !== newest ? T.part : T.today) + " · ");
    text(dk.length, going || (cur && v.state === "playing") ? clock(v.t) : mins(it.seconds));
    if (cur) {
      text(dk.title, v.part || it.title);
      var line = v.state === "paused" ? T.resume + " · " + clock(v.t) : v.state === "playing"
        ? clock(v.t) + " · −" + clock(length(cur) - v.t) + (rate === 1 ? "" : " · " + rate + "×") : v.verb;
      text(dk.sub, line);
      attr(dk.main, "aria-label", small ? v.aria : T.open);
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
    words();
    room();
  }

  // ----- the triggers -----
  function tag(slot, key) {
    var button = slot.querySelector("button");
    var verb = button.querySelector("b"), meta = button.querySelector(".otto-meta");
    // What the tag says while idle: the front page's names the newest episode, the timeline's the new entries.
    var idle = slot.dataset.listenTag === "episode" ? T.latest : slot.dataset.listenTag === "timeline" ? T.new_entries : T.part;
    trigger(button, key, function (v) {
      text(verb, v.state === "idle" ? idle : v.verb);
      text(meta, v.state === "idle" ? v.meta : v.state === "playing" || v.state === "paused" ? v.meta : "");
    });
    plain(button);
    slot.hidden = false;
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
      wanted = read(TEXT) !== "0";
      Array.prototype.forEach.call(document.querySelectorAll("[data-listen-tag]"), function (slot) {
        var key = find(editions, slot.dataset.listenTag, slot.dataset.listenDate);
        if (key) tag(slot, key);
      });
      Array.prototype.forEach.call(document.querySelectorAll("[data-listen='all']"), function (node) {
        all(node, editions);
      });
      offer = newest;
      // What was playing on the page before: back in the bar, paused, one tap from going on.
      try {
        var kept = JSON.parse(read(KEEP) || "null");
        if (kept && kept.o === 0) shut = true;
        recall(kept);
      } catch (e) { /* a store somebody else wrote to */ }
      // A page of one piece (an article, Worry or Sweep, the timeline): the bar offers this page's own piece, so
      // one tap on play reads what is on screen; what was last heard elsewhere does not stand in its way, and
      // stays kept. A place inside this page's piece is the same bar as everywhere: the piece, to resume.
      var slots = document.querySelectorAll("[data-listen-tag]");
      var own = slots.length === 1 ? find(editions, slots[0].dataset.listenTag, slots[0].dataset.listenDate) : null;
      if (own && phone.matches && !within(own)) { // a wide screen has no bar to offer it on a fresh load
        cur = own;
        pos[own] = 0;
        lent = true;
      }
      handlers();
      dock.hidden = false;
      root.classList.add("listen-on");
      render();
      if (window.ResizeObserver) new window.ResizeObserver(resized).observe(dock);
      window.addEventListener("resize", resized);
    })
    .catch(function () {});
})();
