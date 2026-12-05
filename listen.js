// The play buttons. What exists is read from /audio/latest.json; a box stays hidden until there is something to
// play, and no audio is fetched before somebody presses play. Everything from the manifest is set as text.
(function () {
  var boxes = document.querySelectorAll("[data-listen]");
  if (!boxes.length) return;
  var lang = document.documentElement.lang.slice(0, 2);

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  }

  function day(iso) {
    return new Intl.DateTimeFormat(lang === "en" ? "en-GB" : document.documentElement.lang, {
      day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
    }).format(new Date(iso + "T12:00:00Z"));
  }

  function player(box, label, seconds, src) {
    var row = el("div", "listen-row");
    var head = el("p", "listen-label");
    head.appendChild(el("strong", "", label));
    var minutes = Math.max(1, Math.round(seconds / 60));
    head.appendChild(el("span", "meta", minutes + " " + box.dataset.min + " · " + box.dataset.ai));
    var audio = el("audio");
    audio.controls = true;
    audio.preload = "none";
    audio.src = src;
    audio.setAttribute("aria-label", label);
    audio.addEventListener("play", function () {
      document.querySelectorAll("audio").forEach(function (other) {
        if (other !== audio) other.pause();
      });
    });
    row.appendChild(head);
    row.appendChild(audio);
    return row;
  }

  function all(box, editions) {
    editions.forEach(function (edition) {
      var section = el("section", "listen-edition");
      section.appendChild(el("h2", "", day(edition.date)));
      section.appendChild(player(box, box.dataset.episode, edition.seconds[lang], edition.src[lang]));
      var parts = edition.parts.filter(function (p) {
        return p.kind !== "opening" && p.kind !== "closing";
      });
      var fold = el("details", "listen-fold");
      fold.appendChild(el("summary", "", box.dataset.parts));
      parts.forEach(function (p) {
        fold.appendChild(player(box, p.title[lang], p.seconds[lang], p.src[lang]));
      });
      section.appendChild(fold);
      var text = el("details", "listen-fold");
      text.appendChild(el("summary", "", box.dataset.text));
      edition.parts.forEach(function (p) {
        edition.text[p.id][lang].split("\n").forEach(function (line) {
          text.appendChild(el("p", "", line));
        });
      });
      section.appendChild(text);
      box.appendChild(section);
    });
  }

  function one(box, editions) {
    var wanted = box.dataset.listen;
    for (var i = 0; i < editions.length; i++) {
      var edition = editions[i];
      if (wanted === "episode") {
        box.appendChild(player(box, box.dataset.episode + " · " + day(edition.date), edition.seconds[lang], edition.src[lang]));
        return true;
      }
      var part = edition.parts.filter(function (p) {
        return p.id === wanted;
      })[0];
      if (part) {
        box.appendChild(player(box, box.dataset.part + " · " + day(edition.date), part.seconds[lang], part.src[lang]));
        return true;
      }
    }
    return false;
  }

  fetch("/audio/latest.json")
    .then(function (response) {
      return response.ok ? response.json() : { editions: [] };
    })
    .then(function (manifest) {
      var editions = manifest.editions || [];
      boxes.forEach(function (box) {
        if (!editions.length) return;
        var shown = true;
        if (box.dataset.listen === "all") all(box, editions);
        else shown = one(box, editions);
        if (!shown) return;
        if (box.dataset.listen !== "all") {
          var more = el("a", "listen-more", box.dataset.all + " →");
          more.href = box.dataset.href;
          box.appendChild(more);
        }
        box.hidden = false;
      });
    })
    .catch(function () {});
})();
