// The band's short beside an article. The page holds only an empty place with its own words; which film stands there says /clips.json,
// one list for the whole site (clip.py), so that a new album is promoted without touching a page.
(function () {
  "use strict";
  var place = document.querySelector(".clip[data-article]");
  if (!place || !window.fetch) return;
  var words = JSON.parse(place.dataset.words), grid = place.parentNode, after = place.nextSibling, wide = window.matchMedia("(min-width: 1100px)");
  function make(tag, more, text) {
    var e = document.createElement(tag);
    Object.keys(more || {}).forEach(function (k) { e.setAttribute(k, more[k]); });
    if (text) e.textContent = text;
    return e;
  }
  function link(address, text, more) {
    if (!/^https:\/\//.test(address)) throw new Error("no https address");
    return make("a", Object.assign({ href: address }, more), text);
  }
  function fill(f) {
    var frame = make("div", { "class": "es-frame" }), under = make("figcaption"), name = make("p", { "class": "clip-name" });
    var film = make("video", { "class": "es-video", loop: "", playsinline: "", preload: "none", poster: f.still, width: 720, height: 1280, "data-src": f.film, "aria-label": words.film + ": " + f.title });
    film.muted = true;
    frame.append(film, make("button", { "class": "es-sound", type: "button", "aria-pressed": "false", "data-on": words.off, "data-off": words.on, hidden: "" }, words.on));
    name.append(make("b", { lang: "en" }, f.title), " " + words.by);
    var tube = link(f.youtube, "", { "class": "es-tube", target: "_blank", rel: "noopener" });
    tube.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>';
    tube.append(words.youtube);
    under.append(name, tube, link(f.more.replace("{lang}", place.dataset.lang === "en" ? "" : "/" + place.dataset.lang), words[f.way] || words.album));
    place.append(frame, under);
    place.hidden = false;
    stand();
    if (wide.addEventListener) wide.addEventListener("change", stand);
    if (window.hardFeltFilm) window.hardFeltFilm();
    notes();
    addEventListener("resize", notes);
    addEventListener("load", notes);
    if (document.fonts) document.fonts.ready.then(notes);
  }
  // On a wide screen it stands in the margin; on a narrow one far below the text and the question at its end, after "Read
  // next": readers took it there for somebody else's advert and closed the page.
  function stand() {
    var foot = document.querySelector("article.post > .endmatter");
    grid.classList.toggle("with-clip", wide.matches);
    if (wide.matches || !foot) grid.insertBefore(place, after); else foot.parentNode.insertBefore(place, foot);
  }
  // The source notes stand in the same margin: one that would lie under the short or the key facts is not shown.
  function notes() {
    var boxes = Array.prototype.map.call(grid.querySelectorAll(":scope > .clip, :scope > .facts"), function (b) { return b.getBoundingClientRect(); });
    grid.querySelectorAll(".post-body .sidenote").forEach(function (n) {
      var r = n.getBoundingClientRect();
      n.classList.toggle("under", boxes.some(function (b) { return r.bottom > b.top - 8 && r.top < b.bottom + 8 && r.right > b.left && r.left < b.right; }));
    });
  }
  fetch("/clips.json").then(function (r) { return r.ok ? r.json() : null; }).then(function (list) {
    var f = list && list.films[list.articles[place.dataset.article]];
    if (f) fill(f);
  }).catch(function () { /* no list: the article stands alone, as before */ });
})();
