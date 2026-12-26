// Our own counting of articles, Shorts and pages. No third-party code. Sent in batches to /stats (same site): the page,
// what happened, the page's language and one word for where the visit came from. No cookie, nothing about the reader.
// Only after Accept on the consent banner does
// a random ID, kept in this browser for at most 13 months, go along, so that returning visitors can be counted;
// declining or withdrawing deletes it here and on the server. Nothing is counted with Do Not Track or Global Privacy
// Control, or from an automated browser. The privacy notice says all this: change both together.
(function () {
  "use strict";
  var CONSENT = "hardfelt-analytics";
  var VISITOR = "hardfelt-visitor";
  var KEPT_DAYS = 390;
  if (!navigator.sendBeacon) return;
  var counted = !navigator.webdriver && !navigator.globalPrivacyControl
    && navigator.doNotTrack !== "1" && window.doNotTrack !== "1";
  var queue = [];
  var queued = null; // the ID the waiting events go with
  var timer = 0;

  // Where this page was opened from, as one word: worked out here, once, from the address (utm_source) and the page
  // before. The address of that page is never sent or kept, only the word. "inside" is another page of ours, "qr" a code
  // in one of our films (utm_medium=qr).
  var KINDS = [
    ["friend", /^friend$/, null],
    ["newsletter", /^(newsletter|substack|hardfelt|email)$/, /(^|\.)substack\.com$/],
    ["instagram", /^(instagram|ig)$/, /(^|\.)instagram\.com$/],
    ["youtube", /^(youtube|yt)$/, /(^|\.)(youtube\.com|youtu\.be)$/],
    ["soundcloud", /^soundcloud$/, /(^|\.)soundcloud\.com$/],
    ["x", /^(x|twitter)$/, /(^|\.)(x\.com|twitter\.com|t\.co)$/],
    ["band", /^(band|latent-heinzels|latentheinzels)$/, /(^|\.)latent-heinzels\.com$|^latent-?heinzels\.heinzel\.team$/],
    ["search", /^(google|bing|duckduckgo|search)$/,
      /^(www\.)?google\.[a-z.]+$|^com\.google\.android\.googlequicksearchbox$|(^|\.)(bing|duckduckgo|ecosia|startpage|qwant|baidu|sogou|so|yandex)\.(com|org|ru)$|(^|\.)search\.(yahoo|brave)\.[a-z.]+$/]
  ];
  var from = (function () {
    var said = "";
    var host = "";
    try {
      var asked = new URLSearchParams(location.search);
      if ((asked.get("utm_medium") || "").toLowerCase() === "qr") return "qr";
      said = (asked.get("utm_source") || "").toLowerCase();
    } catch (err) { /* none */ }
    try { host = new URL(document.referrer).hostname.toLowerCase(); } catch (err) { /* none */ }
    if (host === location.hostname || /(^|\.)hard-felt\.com$/.test(host)) return "inside";
    var i;
    for (i = 0; said && i < KINDS.length; i++) if (KINDS[i][1].test(said)) return KINDS[i][0];
    for (i = 0; host && i < KINDS.length; i++) if (KINDS[i][2] && KINDS[i][2].test(host)) return KINDS[i][0];
    return said || host ? "other" : "direct";
  })();

  function read(key) {
    try { return localStorage.getItem(key); } catch (err) { return null; }
  }

  function kept() {
    try { return JSON.parse(read(VISITOR)); } catch (err) { return null; }
  }

  function uuid() {
    if (crypto.randomUUID) return crypto.randomUUID();
    return "10000000-1000-4000-8000-100000000000".replace(/[018]/g, function (c) {
      return (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16);
    });
  }

  // The ID, made on the first count after Accept; null without consent or storage.
  function visitor() {
    if (read(CONSENT) !== "allow-2") return null;
    var v = kept();
    if (v && v.id && (Date.now() - Date.parse(v.since)) / 86400000 < KEPT_DAYS) return v.id;
    v = { id: uuid(), since: new Date().toISOString().slice(0, 10) };
    try { localStorage.setItem(VISITOR, JSON.stringify(v)); } catch (err) { return null; }
    return v.id;
  }

  // Without consent, or past its age, the ID goes: here and, on withdrawal, on the server.
  function tidy() {
    var v = kept();
    if (!v) return;
    var allowed = read(CONSENT) === "allow-2";
    if (allowed && (Date.now() - Date.parse(v.since)) / 86400000 < KEPT_DAYS) return;
    if (!allowed) {
      queued = null;
      navigator.sendBeacon("/stats", JSON.stringify({ v: 1, forget: v.id }));
    }
    try { localStorage.removeItem(VISITOR); } catch (err) { /* nothing to remove */ }
  }

  function send() {
    clearTimeout(timer);
    timer = 0;
    var lang = (document.documentElement.lang || "en").slice(0, 2);
    while (queue.length) {
      var body = { v: 1, lang: lang, from: from, events: queue.splice(0, 10) };
      if (queued && read(CONSENT) === "allow-2") body.vid = queued;
      navigator.sendBeacon("/stats", JSON.stringify(body));
    }
  }

  function note(key, metric) {
    if (!counted || !key) return;
    var id = visitor();
    if (id !== queued) { send(); queued = id; }
    queue.push([key, metric]);
    if (queue.length >= 8 || document.visibilityState === "hidden") send();
    else if (!timer) timer = setTimeout(send, 10000);
  }

  window.hfStats = { note: note, flush: send, from: from };
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "hidden") send(); });
  window.addEventListener("pagehide", send);
  document.addEventListener("hardfelt:consent", tidy);
  window.addEventListener("storage", function (ev) { if (ev.key === CONSENT || ev.key === null) tidy(); });
  tidy();

  // --- Audio: the article read aloud, wherever it is played (listen.js tells). ---
  document.addEventListener("hardfelt:audio", function (ev) {
    var d = ev.detail || {};
    if (d.kind !== "article" || (d.what !== "play" && d.what !== "complete")) return;
    note("post/" + String(d.id).split("/")[1], "audio_" + d.what);
  });

  // --- Shares: any element with data-share="<target>" on a page or block with data-article="<slug>". ---
  document.addEventListener("click", function (ev) {
    var button = ev.target.closest && ev.target.closest("[data-share]");
    if (!button) return;
    var owner = button.closest("[data-article]") || document.querySelector("article[data-article]");
    if (owner) note("post/" + owner.getAttribute("data-article"), "share_" + button.getAttribute("data-share"));
  }, true);

  // --- The shop: its button in the player (data-shop-open="<Short>") and its links (data-shop="<product>",
  // data-shop-at="player|article|shop"). Sent at once: a link leaves the page. ---
  document.addEventListener("click", function (ev) {
    if (!ev.target.closest) return;
    var opener = ev.target.closest("[data-shop-open]");
    if (opener) {
      var sheet = opener.closest("details");
      if (!sheet || !sheet.open) note(opener.getAttribute("data-shop-open"), "shop_open");
      return;
    }
    var link = ev.target.closest("[data-shop]");
    if (!link) return;
    var short = link.closest(".short");
    var owner = link.closest("[data-article]") || document.querySelector("article[data-article]");
    var at = link.getAttribute("data-shop-at");
    var key = at === "shop" ? "shop" : short ? short.getAttribute("data-key")
      : owner ? "post/" + owner.getAttribute("data-article") : null;
    note(key, "shop_click");
    note(key, "product_" + link.getAttribute("data-shop"));
    send();
  }, true);

  // --- "Become a friend" (friend.js): a heart given to the article, the menu opened, and each of its ways pressed: any element with
  // data-friend="newsletter|instagram|youtube|x|share" and data-friend-at="top|foot|end|short|card". Each thing counts once in a visit
  // of the page, so that the numbers are visits, not presses. The first press leaves the page: sent at once. ---
  var article = document.querySelector("article.post[data-article]");
  var key = article ? "post/" + article.getAttribute("data-article")
    : "page/" + (location.pathname.replace(/^\/(de|fr|zh)(?=\/|$)/, "").split("/")[1] || "home").replace(/\.html$/, "");
  var told = {};

  // In the stream of the Shorts the Short in view is meant, not the page: `at` is its key (data-friend-key, shorts.js).
  function once(metric, at) {
    if (told[metric]) return;
    told[metric] = true;
    note(at || key, metric);
  }

  // Now and then a Heinzel points at the button or at the letter; while it does and shortly after, <html data-pointed>
  // says at which. That a visit saw one, and that it opened or pressed meanwhile, are marks beside the counts above, never
  // counts of their own to be added; without the mark everything counts as ever.
  function pointed() {
    var at = document.documentElement.getAttribute("data-pointed");
    return at === "button" || at === "letter" ? at : "";
  }
  function saw() {
    if (!pointed()) return;
    var sheet = document.querySelector("dialog[open][data-friend-key]"); // in the stream: for the Short in view
    var at = sheet && sheet.getAttribute("data-friend-key");
    once("friend_pointed", at);
    once("friend_pointed_" + pointed(), at);
  }
  if (window.MutationObserver) {
    new MutationObserver(saw).observe(document.documentElement, { attributes: true, attributeFilter: ["data-pointed"] });
  }
  saw();

  document.addEventListener("hardfelt:friend", function (ev) {
    var d = ev.detail || {};
    if (d.what === "heart") {
      note(key, d.on === false ? "unlike" : "like"); // every press, as for a Short; the step only once in a visit
      if (d.on !== false) once("friend_heart");
    }
    if (d.what === "card") once("friend_card", d.key);
    if (d.what !== "open") return;
    once("friend_open", d.key);
    if (pointed()) once("friend_open_pointed", d.key);
    once("friend_open_" + d.at + "_" + d.how, d.key);
  });

  function befriend(ev) {
    var way = ev.target.closest && ev.target.closest("[data-friend]");
    if (!way || (ev.type === "auxclick" && ev.button !== 1)) return;
    var of = way.closest("[data-friend-key]");
    of = of && of.getAttribute("data-friend-key");
    once("friend_press", of);
    if (pointed()) once("friend_press_pointed", of);
    once("friend_" + way.getAttribute("data-friend") + "_" + way.getAttribute("data-friend-at"), of);
    send();
  }
  document.addEventListener("click", befriend, true);
  document.addEventListener("auxclick", befriend, true); // the middle button: a new tab

  // --- Any other page: that it was looked at, no more. ---
  if (!article) {
    var look = function () {
      if (document.visibilityState === "visible") {
        setTimeout(function () { if (document.visibilityState === "visible") once("page_view"); }, 520);
      }
    };
    document.addEventListener("visibilitychange", look);
    look();
    return;
  }

  // --- The article on this page: seen, how far read, how long. ---
  var text = article.querySelector(".post-body") || article;
  var ms = 0;
  var since = 0;
  var seen = false;
  var over = false;
  var depth = 0;
  var finished = false;
  var wait = 0;
  var due = 0;

  function spent() {
    return ms + (since ? performance.now() - since : 0);
  }

  // For Google Analytics, which hears it only after Accept (analytics.js).
  function reached(percent) {
    document.dispatchEvent(new CustomEvent("hardfelt:read", { detail: { percent: percent } }));
  }

  function view() {
    if (seen) return;
    seen = true;
    note(key, "view");
  }

  function scrolled() {
    if (over || document.visibilityState !== "visible") return;
    var box = text.getBoundingClientRect();
    if (!box.height) return;
    var share = (window.innerHeight - box.top) / box.height;
    [25, 50, 75].forEach(function (mark) {
      if (depth < mark && share * 100 >= mark && window.scrollY > 0) { view(); depth = mark; note(key, "read_" + mark); reached(mark); }
    });
    if (finished || share < 0.98) return;
    // The end in view counts as finished only after 15 seconds on the page: a flick to the foot is not reading.
    clearTimeout(wait);
    if (spent() >= 15000) { finished = true; view(); note(key, "finished"); reached(100); }
    else wait = setTimeout(scrolled, 15000 - spent() + 50);
  }

  function resume() {
    if (over || since || document.visibilityState !== "visible") return;
    since = performance.now();
    if (!seen) setTimeout(function () { if (!over && spent() >= 500) view(); }, 520);
    scrolled();
  }

  // The visit ends when the page is hidden or left; under half a second it was never looked at.
  function leave() {
    if (over) return;
    ms = spent();
    since = 0;
    if (!seen && ms < 500) return;
    view();
    over = true;
    var s = ms / 1000;
    note(key, "time_" + (s < 15 ? "0-15" : s < 60 ? "15-60" : s < 180 ? "60-180" : s < 300 ? "180-300" : "300+"));
    send();
  }

  window.addEventListener("scroll", function () {
    if (due) return;
    due = setTimeout(function () { due = 0; scrolled(); }, 200);
  }, { passive: true });
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") resume();
    else leave();
  });
  window.addEventListener("pagehide", leave);
  resume();
})();
