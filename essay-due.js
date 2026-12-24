// The essays of "The year ahead" whose day has come since the site was last built (it is built in the evening): the front
// page keeps their cards in templates and puts them on top of its list, /essays/ moves them from "Coming" to "Out".
(function () {
  "use strict";
  var today = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Berlin", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  var come = function (el) { return el.dataset.essayDay <= today; };
  var list = document.querySelector(".earlier .cards");
  var band = document.querySelector(".es-band");
  if (list && band && !document.querySelector(".es-band [data-essay-day]")) band = null;
  if (band && [].every.call(band.querySelectorAll("[data-essay-day]"), come)) band.remove(); // all three stand in the list now
  if (list) [].filter.call(document.querySelectorAll("template[data-essay-day]"), come).forEach(function (t) { list.prepend(t.content.cloneNode(true)); });
  var out = document.querySelector("#es_out + .es-cards"), coming = document.getElementById("es_coming");
  if (!out || !coming) return;
  [].filter.call(document.querySelectorAll(".es-cards li[data-essay-day]"), come).forEach(function (li) { out.prepend(li); });
  if (!coming.nextElementSibling.children.length) coming.parentNode.remove();
})();
