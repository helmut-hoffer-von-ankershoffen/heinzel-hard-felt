// The judges' figures (judges.py): pointing at an article, tapping it or walking there with the arrow keys says its title
// and its scores in the line below. Without this script the figure stands, and each article keeps its own tooltip.
(function () {
  "use strict";
  [].forEach.call(document.querySelectorAll("[data-jd]"), function (figure) {
    var plot = figure.querySelector(".jd-plot"), read = figure.querySelector(".jd-read");
    var sets = [].map.call(plot.querySelectorAll("svg"), function (svg) { return [].slice.call(svg.querySelectorAll(".jd-hit")); });
    var texts = sets[0].map(function (hit) {
      var title = hit.querySelector("title");
      title.remove(); // one voice: the line below, not a tooltip on top of it
      return title.textContent.split("\n");
    });
    var at = -1, kept = -1, hint = read.textContent;
    read.hidden = false;

    function line(tag, text) {
      var el = document.createElement(tag);
      el.textContent = text;
      read.append(el);
    }
    function show(i) {
      if (i === at || !texts[i]) return;
      at = i;
      sets.forEach(function (hits) { hits.forEach(function (hit, n) { hit.classList.toggle("on", n === i); }); });
      read.textContent = "";
      texts[i].forEach(function (text, n) { line(n ? "span" : "b", text); });
    }
    function index(target) {
      for (var s = 0; s < sets.length; s++) { var i = sets[s].indexOf(target); if (i >= 0) return i; }
      return -1;
    }
    plot.addEventListener("pointermove", function (e) { if (e.pointerType === "mouse") show(index(e.target)); });
    plot.addEventListener("pointerleave", function (e) { if (e.pointerType === "mouse" && kept >= 0) show(kept); });
    plot.addEventListener("click", function (e) { var i = index(e.target); if (i >= 0) { kept = i; show(i); } });
    show(kept = texts.length - 1); // the newest article, until somebody points at another
    line("i", hint);
    plot.tabIndex = 0;
    plot.setAttribute("role", "group");
    plot.setAttribute("aria-label", figure.querySelector(".jd-head").textContent);
    plot.addEventListener("keydown", function (e) {
      var to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: texts.length - 1 }[e.key];
      if (to === undefined || e.altKey || e.ctrlKey || e.metaKey) return;
      e.preventDefault();
      kept = Math.max(0, Math.min(texts.length - 1, to));
      show(kept);
    });
  });
})();
