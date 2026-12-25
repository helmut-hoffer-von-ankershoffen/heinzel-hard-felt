// An essay's track and its short film. One sound at a time on a page: whatever starts stops the other.
(function () {
  "use strict";
  var box = document.querySelector(".es-track"), clip = null, sound = null;
  var audio = box && box.querySelector("audio");
  var clock = function (s) { s = Math.floor(s); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };

  if (box) {
    var button = box.querySelector(".es-button"), line = box.querySelector(".es-line"), now = box.querySelector(".es-now"), dragging = false;
    var show = function () {
      var on = !audio.paused && !audio.ended;
      button.setAttribute("aria-pressed", String(on));
      button.setAttribute("aria-label", on ? button.dataset.pause : button.dataset.play);
      box.classList.toggle("begun", on || audio.currentTime > 0);
      if (!dragging) line.value = String(Math.floor(audio.currentTime));
      now.textContent = clock(dragging ? Number(line.value) : audio.currentTime);
      line.style.setProperty("--p", (Number(line.value) / Number(line.max)) * 100 + "%");
      line.setAttribute("aria-valuetext", now.textContent);
    };
    button.hidden = false;
    line.hidden = false;
    button.addEventListener("click", function () { if (audio.paused) audio.play().catch(show); else audio.pause(); });
    line.addEventListener("input", function () { dragging = true; show(); });
    line.addEventListener("change", function () { dragging = false; audio.currentTime = Number(line.value); show(); });
    ["play", "pause", "timeupdate", "ended", "seeked"].forEach(function (n) { audio.addEventListener(n, show); });
    show();
    // Begun, the line sticks under the navigation as long as the text is on the screen. Below the text it goes on standing
    // there, so that the track can be paused from anywhere on the page; a spacer keeps its place, nothing jumps.
    var text = box.parentElement, space = document.createElement("div"), due = 0;
    var follow = function () {
      due = 0;
      var top = parseFloat(getComputedStyle(box).top) || 0;
      var below = box.classList.contains("begun") && text.getBoundingClientRect().bottom < top + box.offsetHeight + 24;
      if (below === box.classList.contains("afloat")) return;
      if (below) { var style = getComputedStyle(box); space.style.height = box.offsetHeight + "px"; space.style.margin = style.marginTop + " 0 " + style.marginBottom; box.after(space); } else space.remove();
      box.classList.toggle("afloat", below);
    };
    var soon = function () { due = due || requestAnimationFrame(follow); };
    addEventListener("scroll", soon, { passive: true });
    addEventListener("resize", soon);
    audio.addEventListener("play", soon);
  }

  document.addEventListener("play", function (event) {
    var other = event.target;
    document.querySelectorAll("audio, video").forEach(function (m) {
      if (m === other || m.muted || other.muted) return;
      if (m === clip) hush(true); else m.pause();
    });
  }, true);

  var still = matchMedia("(prefers-reduced-motion: reduce)").matches || (navigator.connection && navigator.connection.saveData);
  function hush(quiet) {
    clip.muted = quiet;
    sound.setAttribute("aria-pressed", String(!quiet));
    sound.textContent = quiet ? sound.dataset.off : sound.dataset.on;
  }
  function run() {
    if (!clip.src) clip.src = clip.dataset.src;
    return clip.play();
  }
  // A tap turns the sound on or off, and starts a film that has not run by itself.
  function tap() {
    var quiet = !clip.muted && !clip.paused;
    hush(quiet);
    if (!quiet && audio && !audio.paused) audio.pause();
    if (clip.paused) run().catch(function () {});
  }
  // The film of the page: an essay has it in its text, beside an article clip.js brings it and calls this.
  function begin() {
    clip = document.querySelector(".es-video");
    sound = document.querySelector(".es-sound");
    if (!clip || !sound) return;
    sound.hidden = false;
    sound.addEventListener("click", tap);
    clip.addEventListener("click", tap);
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (seen) {
        if (!seen[seen.length - 1].isIntersecting) clip.pause();
        else if (!still) run().catch(function () {});
      }, { threshold: 0.35 }).observe(clip);
    }
  }
  window.hardFeltFilm = begin;
  begin();
})();
