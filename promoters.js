// The Heinzels are our promoters (owner, 25 December 2026). By chance, now and then: at the small button "Become a friend"
// Guardrail's felt hand comes in and taps beside it, or Pip looks over its edge, and the button answers with a wobble; at the
// question to stay (under an article, at the end of the Shorts and in their sheet) one of three climbs onto the edge of the
// large button, whichever way that is, and leans over its words (`rule.end.point` would let the hand tap at them); when Substack's form is open he stands on the edge of
// its card, around which a sewn line runs once. A small one does the same at the letter's button under "The facts, briefly",
// and in the Shorts the red hat wobbles and one looks over its edge. They are decoration: no press reaches them, no reader
// hears of them, nothing moves the page, and their pictures load only when they come. One at a time, never while a menu, a
// player or the whole consent text is open, never again on this page once somebody has pressed one of the ways. Who asked for
// less motion sees them stand. Nothing is stored. While one
// points, and for eight seconds after, <html data-pointed="button" or "letter"> says so to whoever counts a press (stats.js).
(() => {
  "use strict";
  // Seconds, from and to: chance picks between them. More or less of them: turn here. A test may change it (window.promoters.rule).
  const rule = {
    on: true,
    foot: { first: [1.5, 4], next: [8, 24], most: 8, stay: [1.4, 2.6], hand: 1 / 2, taps: [2, 4] }, // hand: how often the hand, else Pip
    end: { first: [0, 0], move: [3, 8], who: ["pip", "context", "bit"], seam: true, // there with the first sight of the button
      point: false, hand: [2.5, 4], again: [9, 16], taps: [2, 4], most: 5 }, // point: after a while the hand taps at its words; off: three of ten test readers, themselves AIs, took it there for a sales trick (25 December 2026)
    row: 0.6, // how large he is at the letter under the facts
    hat: { first: [2, 4], next: [8, 20], most: 8, stay: [0.8, 1.4], high: 48 }, // the Shorts: seconds after a film has begun; high: pixels at most
    small: 760, // up to this width Pip at the foot is smaller and gone within three seconds
    pointed: 8,
  };
  const SIZE = { pip: [122, 240], context: [97, 240], bit: [166, 240], hand: [199, 190] };
  const BEAT = 60 / 129; // the band's
  const root = document.documentElement;
  const box = document.querySelector("details.friend");
  const row = box?.closest(".friend-row");
  if (!row || !Element.prototype.animate) return;
  const button = box.querySelector("summary");
  const hosts = [...document.querySelectorAll(".friend-end, .stay-sheet, .keep-row")]; // where the question stands
  const phone = () => innerWidth <= rule.small;
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const between = ([a, b]) => a + Math.random() * (b - a);
  const one = list => list[Math.floor(Math.random() * list.length)];
  const now = () => performance.now() / 1000;
  const wait = seconds => new Promise(done => setTimeout(done, seconds * 1000));
  let here = null; // {at: "foot" | "end", node, ...}: who is on the page now
  let pressed = false; // one of the ways, on this page
  let times = 0;
  let next = Infinity; // at the foot, not before this moment
  let was = false; // the button stood there a moment ago
  let climb = Infinity;
  let last = "";
  let chosen = ""; // who comes to the question next: his picture is fetched when the question is near
  let until = 0; // so long a press counts as pointed at
  let hush = 0; // no wobble before this moment: a finger or the mouse is on its way to the button
  let wobbling = null;

  const open = css => [...document.querySelectorAll(css)].some(node => node.getClientRects().length);
  const free = () => rule.on && !document.hidden && !box.open && !root.classList.contains("listen-open")
    && !open("dialog[open]:not(.stay-sheet), .consent-all") && !document.querySelector('.dock:is([data-state="playing"], [data-state="loading"])');
  const stands = () => { // the button at the foot: friend.js says when it is there
    if (getComputedStyle(box).visibility === "hidden" || (root.classList.contains("js") && !root.classList.contains("stay"))) return null;
    const at = button.getBoundingClientRect();
    return at.width && at.top < innerHeight && at.right <= innerWidth + 1 ? at : null;
  };
  // Where he can stand at the end: on the letter's button, or on the card of the form. Half of it on the screen is enough.
  const edge = () => {
    const sheet = hosts.find(host => host.open);
    for (const host of sheet ? [sheet] : hosts) {
      const small = host.matches(".keep-row"); // the row under the facts: its form opens below it
      const card = small ? host.nextElementSibling : host;
      const form = card?.querySelector(small ? ":scope > iframe" : ".fw-form iframe");
      const node = form || host.querySelector(small ? "[data-friend='newsletter']" : ".fw > .fw-letter");
      const at = node?.getBoundingClientRect();
      if (!at?.width || (node.matches("iframe") && at.top - node.previousElementSibling.getBoundingClientRect().bottom < 60)) continue; // a low screen keeps the room for the address field
      if (at.top < innerHeight - 6 && at.top > (sheet ? 0 : 90)) return { host: form ? card : host, node, at, size: small && !form ? rule.row : 1 };
    }
    return null;
  };
  const near = () => hosts.some(host => { const at = host.getBoundingClientRect(); return at.width && at.top < innerHeight * 2.5 && at.bottom > -innerHeight; });
  const picture = name => { const img = new Image(); img.src = `/images/promoters/${name}.webp`; };
  const choose = () => { const names = rule.end.who.filter(name => name !== last); return one(names.length ? names : rule.end.who); };

  function make(css, name) {
    const node = document.createElement("span");
    node.className = `pr ${css}`;
    node.setAttribute("aria-hidden", "true");
    const picture = document.createElement("img");
    [picture.width, picture.height] = SIZE[name];
    picture.alt = "";
    picture.src = `/images/promoters/${name}.webp`;
    node.append(picture);
    return { node, picture };
  }
  const put = (node, style) => { for (const [key, value] of Object.entries(style)) node.style.setProperty(key, value); };
  const move = (node, frames, seconds, more) => (calm.matches ? Promise.resolve() : node.animate(frames, { duration: seconds * 1000, ...more }).finished.catch(() => {}));
  // The button answers, but it never moves under a finger or a mouse that is on its way to it.
  function wobble() {
    if (calm.matches || now() < hush) return;
    wobbling = button.animate([0, -1.8, 1.6, -1.1, 0.6, 0].map((turn, i) => ({ transform: `rotate(${turn}deg) scale(${i && i < 5 ? 1.035 : 1})` })), { duration: 550, easing: "ease-in-out" });
  }
  const quiet = seconds => { hush = now() + seconds; wobbling?.cancel(); wobbling = null; };
  document.addEventListener("touchstart", () => quiet(1.5), { passive: true, capture: true });
  row.addEventListener("pointerenter", () => quiet(3));
  document.addEventListener("pointermove", event => {
    if (event.pointerType !== "mouse" || !was) return;
    const at = button.getBoundingClientRect();
    if (event.clientX > at.left - 90 && event.clientY > at.top - 90) quiet(1);
  }, { passive: true });
  function gone(who) {
    who.node.remove();
    who.seam?.remove();
    who.tap?.remove();
    who.sign?.cancel();
    if (here === who) here = null;
  }

  // ----- at the button -----
  async function visit() {
    const hand = Math.random() < rule.foot.hand;
    const who = { at: "foot", what: hand ? "hand" : "pip", ...make(hand ? "pr-hand" : "pr-peek", hand ? "hand" : "pip") };
    here = who;
    await who.picture.decode().catch(() => {});
    if (here !== who || !who.picture.naturalWidth || !free() || !stands()) { gone(who); return; }
    times += 1;
    const turned = !hand && Math.random() < 0.5; // Pip at the one end or at the other
    who.node.classList.toggle("turned", turned);
    if (hand) document.body.append(who.node); else row.prepend(who.node);
    place(who);
    if (calm.matches) return; // he stands there as long as the button does
    if (hand) {
      const way = one(["translate(70px, -64px) rotate(16deg)", "translate(20px, -96px) rotate(6deg)", "translate(92px, -18px) rotate(24deg)"]);
      await move(who.picture, [{ transform: way, opacity: 0 }, { opacity: 1, offset: 0.35 }, { transform: "none", opacity: 1 }], 0.75, { easing: "cubic-bezier(.2, .8, .3, 1)" });
      await taps(who.picture, rule.foot.taps, () => here === who, wobble);
      await wait(0.5);
      if (here === who) await move(who.picture, [{ transform: "none", opacity: 1 }, { transform: way, opacity: 0 }], 0.6, { easing: "ease-in", fill: "forwards" });
    } else {
      const short = phone(); // there he stands over the lines somebody may be reading
      await move(who.picture, [{ translate: "0 105%" }, { translate: "0 -5%", offset: 0.75 }, { translate: "0 0" }], short ? 0.55 : 0.8, { easing: "ease-out" });
      if (here === who) wobble();
      await wait(short ? 0.45 : 0.7);
      if (here === who) await move(who.picture, [{ rotate: "0deg" }, { rotate: "7deg" }, { rotate: "0deg" }], short ? 0.6 : 0.7, { easing: "ease-in-out" });
      await wait(short ? 0.5 : between(rule.foot.stay));
      if (here === who) await move(who.picture, [{ translate: "0 0" }, { translate: "0 105%" }], 0.45, { easing: "ease-in", fill: "forwards" });
    }
    gone(who);
  }
  async function taps(picture, many, goes, each) {
    const all = Math.round(between([many[0] - 0.49, many[1] + 0.49]));
    for (let i = 0; i < all && goes(); i++) {
      move(picture, [{ transform: "none", easing: "cubic-bezier(.4, 0, 1, .7)" }, { transform: "translate(-4px, 6px) rotate(-3deg)", offset: 0.38, easing: "cubic-bezier(0, .5, .4, 1)" }, { transform: "none" }], BEAT);
      await wait(BEAT * 0.38);
      if (goes() && i % 2 === 0) each?.();
      await wait(BEAT * 0.62);
    }
  }
  function place(who) {
    const at = button.getBoundingClientRect();
    if (who.at === "foot" && who.what === "hand") put(who.node, { right: "0", top: `${at.top - 118}px`, "--tip": `${innerWidth - at.right + 52}px` });
    else if (who.at === "foot") { const all = row.getBoundingClientRect(); put(who.node, { left: `${at.left - all.left}px`, width: `${at.width}px` }); }
    else {
      const on = edge();
      if (!on) return;
      const all = on.host.getBoundingClientRect();
      const down = on.host.scrollTop - on.host.clientTop; // the Shorts' sheet scrolls
      const high = who.node.offsetHeight;
      // Over the beginning of the button's words, or their end; on the card at its corner.
      const words = on.node.querySelector?.("b")?.getBoundingClientRect() || { left: on.at.left + 66, right: on.at.right - 66 };
      const wide = who.node.offsetWidth;
      const lean = 62 * on.size;
      const x = who.turned ? Math.min(words.right + lean, on.at.right - 4) - wide : Math.max(words.left - lean, on.at.left + 4);
      put(who.node, { top: `${on.at.top - all.top - high + down}px`, left: `${x - all.left}px` });
      if (who.tap) { // the hand at the other end of the words, its tip on the button's edge
        const tip = who.turned ? words.left + 14 : words.right - 14;
        const room = Math.min(90, who.turned ? tip : innerWidth - tip);
        put(who.tap, { top: `${on.at.top - all.top - who.tap.offsetHeight + 7 + down}px`, left: `${(who.turned ? tip - room + 4 : tip - 4) - all.left}px`, width: `${room}px` });
      }
      if (who.seam) put(who.seam, { top: `${on.at.top - all.top - 6 + down}px`, left: `${on.at.left - all.left - 6}px`, width: `${on.at.width + 12}px`, height: `${on.at.height + 12}px` });
    }
  }

  // ----- at the letter -----
  const MOVES = [ // at the right end the whole of him is mirrored, so these are towards the button at both
    [[{ rotate: "0deg" }, { rotate: "7deg" }, { rotate: "2deg" }, { rotate: "7deg" }, { rotate: "0deg" }], 1.1], // a nod to it
    [[{ translate: "0 0" }, { translate: "0 -7px" }, { translate: "0 0" }, { translate: "0 -4px" }, { translate: "0 0" }], 0.8], // two hops
    [[{ translate: "0 0" }, { translate: "0 46%", offset: 0.3 }, { translate: "0 46%", offset: 0.6 }, { translate: "0 0" }], 1.3], // down and up again
    [[{ rotate: "0deg", translate: "0 0" }, { rotate: "11deg", translate: "6px 2px", offset: 0.35 }, { rotate: "11deg", translate: "6px 2px", offset: 0.7 }, { rotate: "0deg", translate: "0 0" }], 1.6], // he leans over
  ];
  async function up() {
    const name = chosen || choose();
    chosen = "";
    const who = { at: "end", what: name, turned: Math.random() < 0.5, on: null, next: Infinity, ...make(`pr-climb pr-${name}`, name) };
    here = who;
    await who.picture.decode().catch(() => {});
    if (here !== who || !who.picture.naturalWidth || !free() || !edge()) { gone(who); return; }
    last = name;
    who.node.classList.toggle("turned", who.turned);
    edge().host.append(who.node);
    settle(who);
  }
  // He takes his place, on the button or on the card; there a sewn line runs around it once.
  async function settle(who) {
    const { host, node, size } = edge();
    who.on = node;
    who.node.style.setProperty("--k", size);
    who.next = Infinity;
    if (rule.end.seam && node.matches("iframe")) who.seam = seam(host);
    place(who);
    await move(who.picture, [{ translate: "0 105%" }, { translate: "0 -6%", offset: 0.7 }, { translate: "0 0" }], 0.6, { easing: "ease-out" });
    who.next = now() + between(rule.end.move);
    who.hand ??= now() + between(rule.end.hand);
  }
  // He steps back a little, Guardrail's hand taps at the button's words, and he is there again.
  async function point(who) {
    const { node, picture: hand } = make(`pr-tap${who.turned ? " turned" : ""}`, "hand");
    const goes = () => here === who && node.isConnected && who.on?.matches(".fw-letter");
    who.next = who.hand = Infinity;
    who.taps = (who.taps || 0) + 1;
    await hand.decode().catch(() => {});
    if (here !== who || !hand.naturalWidth || !who.on.matches(".fw-letter")) return;
    who.tap = node;
    who.node.parentNode.append(node);
    place(who);
    const way = "translate(64px, -46px) rotate(14deg)";
    const back = move(who.picture, [{ translate: "0 0" }, { translate: "-14px 34%" }], 0.45, { easing: "ease-in-out", fill: "forwards" });
    await move(hand, [{ transform: way, opacity: 0 }, { opacity: 1, offset: 0.35 }, { transform: "none", opacity: 1 }], 0.7, { easing: "cubic-bezier(.2, .8, .3, 1)" });
    await taps(hand, rule.end.taps, goes);
    await wait(0.6);
    if (goes()) await move(hand, [{ transform: "none", opacity: 1 }, { transform: way, opacity: 0 }], 0.5, { easing: "ease-in", fill: "forwards" });
    node.remove();
    who.tap = null;
    await back;
    for (const old of who.picture.getAnimations()) old.cancel();
    if (here !== who) return;
    if (who.on.matches(".fw-letter")) await move(who.picture, [{ translate: "-14px 34%" }, { translate: "0 0" }], 0.45, { easing: "ease-in-out" });
    who.next = now() + between(rule.end.move);
    who.hand = who.taps < rule.end.most ? now() + between(rule.end.again) : Infinity;
  }
  function seam(host) {
    const NS = "http://www.w3.org/2000/svg";
    const line = document.createElementNS(NS, "svg");
    line.setAttribute("class", "pr pr-seam");
    line.setAttribute("aria-hidden", "true");
    line.innerHTML = '<mask id="pr-run"><rect x="2" y="2" rx="11" pathLength="1"/></mask><g mask="url(#pr-run)"><rect class="pr-thread" x="2" y="2" rx="11"/></g>';
    host.append(line);
    move(line.querySelector("mask rect"), [{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], 2.6, { easing: "ease-in-out" });
    return line;
  }

  // ----- in the Shorts -----
  // The hat among a film's round buttons: its sign wobbles, never the button, and one looks over its edge where there is free
  // room above it: not over a line of words, and not higher than the dark ground the buttons stand on, where the film has words.
  const stream = document.querySelector(".stream-app");
  let film = null; // the Short on the screen
  let came = 0;
  let begun = Infinity;
  let nextHat = Infinity;
  let hats = 0;
  const meets = (a, b) => a.left < b.right + 3 && a.right > b.left - 3 && a.top < b.bottom + 2 && a.bottom > b.top - 2;
  function room(hat) {
    const at = hat.getBoundingClientRect();
    const ground = film.querySelector(".short-band")?.getBoundingClientRect();
    const beside = ground && ground.top > at.top - 20; // a wide screen: the buttons stand beside the film
    const high = Math.min(rule.hat.high, beside ? Infinity : at.top - (ground?.top ?? at.top - rule.hat.high));
    if (high < 30) return null;
    const words = [...film.querySelectorAll(".short-set, .short-kicker, .short-title")].flatMap(line => { const all = document.createRange(); all.selectNodeContents(line); return [...all.getClientRects()]; });
    const size = high / 84;
    const sides = Math.random() < 0.5 ? [false, true] : [true, false];
    for (const step of [0, 8, 16, 24]) for (const turned of sides) for (const way of [1, -1]) {
      const face = (at.left + at.right) / 2 + step * way;
      const left = turned ? face - 48 * size : face - 62 * size;
      const box_ = { left, right: left + 110 * size, top: at.top - high, bottom: at.top };
      if (box_.left > 2 && box_.right < innerWidth - 2 && !words.some(each => meets(box_, each))) return { at, size, high, turned, x: turned ? face + 78 * size - 140 * size : face - 78 * size };
    }
    return null;
  }
  async function look() {
    const hat = film.querySelector(".short-stay");
    const sign = hat.querySelector("svg");
    hats += 1;
    if (!calm.matches && now() > hush) wobbling = sign.animate([0, -14, 12, -9, 6, 0].map(turn => ({ transform: `rotate(${turn}deg)` })), { duration: 750, easing: "ease-in-out" });
    const free_ = room(hat);
    if (!free_) { await under(hat, sign); return; }
    const name = choose();
    const who = { at: "hat", what: name, turned: free_.turned, film, ...make(`pr-climb pr-${name}`, name) };
    here = who;
    await who.picture.decode().catch(() => {});
    if (here !== who || !who.picture.naturalWidth || !busyless()) { gone(who); return; }
    last = name;
    who.node.classList.toggle("turned", who.turned);
    hat.parentNode.append(who.node);
    const all = hat.parentNode.getBoundingClientRect();
    put(who.node, { "--k": free_.size, left: `${free_.x - all.left}px`, top: `${free_.at.top - all.top - free_.high + 1}px` });
    await move(who.picture, [{ translate: "0 105%" }, { translate: "0 -5%", offset: 0.75 }, { translate: "0 0" }], 0.55, { easing: "ease-out" });
    if (here === who) await move(who.picture, [{ rotate: "0deg" }, { rotate: "8deg" }, { rotate: "2deg" }, { rotate: "8deg" }, { rotate: "0deg" }], 1.1, { easing: "ease-in-out" });
    await wait(between(rule.hat.stay));
    if (here === who) await move(who.picture, [{ translate: "0 0" }, { translate: "0 105%" }], 0.4, { easing: "ease-in", fill: "forwards" });
    gone(who);
  }
  // No free room above it (a line of words stands there): then Bit, who has no hat of his own, looks out from under this one,
  // inside the round button.
  async function under(hat, sign) {
    const who = { at: "hat", what: "bit", film, ...make("pr-in", "bit") };
    here = who;
    await who.picture.decode().catch(() => {});
    if (here !== who || !who.picture.naturalWidth || !busyless()) { gone(who); return; }
    hat.prepend(who.node);
    if (calm.matches) sign.style.translate = "0 -30%";
    else {
      await wait(0.6); // after the wobble
      const up_ = [{ translate: "0 0" }, { translate: "0 -30%", offset: 0.14 }, { translate: "0 -24%", offset: 0.2 }, { translate: "0 -30%", offset: 0.86 }, { translate: "0 0" }];
      who.sign = sign.animate(up_, { duration: 3000, easing: "ease-in-out" });
      move(who.picture, [{ translate: "0 110%" }, { translate: "0 0", offset: 0.16 }, { translate: "0 0", rotate: "-7deg", offset: 0.42 }, { translate: "0 0", rotate: "7deg", offset: 0.66 }, { translate: "0 0", offset: 0.84 }, { translate: "0 110%" }], 3, { easing: "ease-in-out" });
    }
    await wait(2.9);
    gone(who);
    sign.style.translate = "";
  }
  const busyless = () => rule.on && !document.hidden && !pressed && root.classList.contains("stream-on")
    && !open("dialog[open], .short-more[open], .stay-thanks, .consent-all") && !document.activeElement?.matches("select");
  function shorts() {
    const middle = innerHeight / 2;
    const on = [...stream.querySelectorAll(".short")].find(each => { const at = each.getBoundingClientRect(); return at.height && Math.abs((at.top + at.bottom) / 2 - middle) < innerHeight / 4; }) || null;
    if (on !== film) { film = on; came = now(); begun = Infinity; }
    if (here?.at === "hat" && (here.film !== film || !busyless())) gone(here);
    if (!film?.querySelector(".short-stay")) return;
    const video = film.querySelector("video");
    if (begun === Infinity && (video ? !video.paused && video.currentTime > 0 : true)) { begun = now(); if (nextHat === Infinity) nextHat = begun + between(rule.hat.first); }
    if (here || hats >= rule.hat.most || !busyless() || now() < nextHat || now() < begun + 1 || now() < came + 1) return;
    nextHat = Infinity;
    look().finally(() => { nextHat = now() + between(rule.hat.next); });
  }

  // ----- who comes when -----
  setInterval(() => {
    if (stream && root.classList.contains("stream-on")) shorts();
    const may = free();
    const at = stands();
    if (at && !was) next = now() + between(rule.foot.first);
    was = !!at;
    const on = edge();
    if (!chosen && !here && may && near()) { chosen = choose(); picture(chosen); }
    if (here?.node.isConnected) { root.dataset.pointed = here.at === "end" ? "letter" : "button"; until = now() + rule.pointed; }
    else if (root.dataset.pointed && now() > until) delete root.dataset.pointed;
    if (!on) climb = Infinity; else if (climb === Infinity) climb = now() + between(rule.end.first);
    if (here?.at === "hat") return;
    if (here) {
      if (!here.node.isConnected) return; // his picture is on the way
      const form = here.at === "end" && !!on?.node.matches("iframe");
      if (!may || (here.at === "foot" ? !at || pressed : !on || (pressed && !form))) { if (here.at === "foot") next = now() + between(rule.foot.next); gone(here); return; }
      if (here.at === "end" && here.on !== on.node) { on.host.append(here.node); here.seam?.remove(); settle(here); return; }
      place(here);
      if (rule.end.point && here.at === "end" && !calm.matches && now() > here.hand && here.on.matches(".fw-letter")) { point(here); return; }
      // Somebody is in the form: he keeps still.
      if (here.at === "end" && now() > here.next && document.activeElement?.tagName !== "IFRAME") {
        here.next = now() + between(rule.end.move);
        const [frames, seconds] = one(MOVES);
        move(here.picture, frames, seconds, { easing: "ease-in-out" });
      }
      return;
    }
    if (!may) return;
    if (on && now() > climb && (!pressed || on.node.matches("iframe"))) up();
    else if (at && !on && !pressed && times < rule.foot.most && now() > next) { next = Infinity; visit().finally(() => { next = now() + between(rule.foot.next); }); }
  }, 150);
  const press = event => { if (event.target.closest?.("[data-friend]")) pressed = true; };
  document.addEventListener("click", press, true);
  document.addEventListener("auxclick", press, true);

  window.promoters = { rule, state: () => ({ times, pressed, here: here && here.node.isConnected ? { at: here.at, what: here.what, turned: !!here.turned } : null }) };
})();
