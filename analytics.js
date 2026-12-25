// The consent banner, and Google Analytics 4 as on the band site, only after a visitor allows it. Before that, and after
// Decline, nothing goes to Google. The same Accept covers our own visitor ID (stats.js).
// The privacy notice names what is kept here and the cookies Google sets: change both together.
(() => {
  const ID = "G-EL18RTQ5GY";
  const KEY = "hardfelt-analytics";
  // Google's default would set the cookies on all of heinzel.team, as the first version of this script did.
  const DOMAIN = "hard-felt.com";
  const PARENT = "heinzel.team";
  const SESSION = `_ga_${ID.slice(2)}`;
  const banner = document.querySelector(".consent");
  // On the privacy page only: the current choice, with withdrawal and a new Accept. Another page can bring it later.
  let panel = document.querySelector(".consent-panel");
  if (!banner) return;
  const root = document.documentElement;
  let choice = null;
  let loaded = false;

  function read() {
    try {
      const kept = localStorage.getItem(KEY);
      // "allow-2": Google Analytics and our own visitor ID (stats.js). The older "allow" knew only Google, so it is
      // asked again.
      choice = kept === "allow-2" || kept === "decline" ? kept : null;
    } catch {
      // Without storage a choice lasts for this page and the question comes back on the next one.
    }
  }

  function keep(value) {
    choice = value;
    try {
      localStorage.setItem(KEY, value);
    } catch {
      // As above.
    }
  }

  function cookieNames() {
    return document.cookie.split(";").map(part => part.split("=")[0].trim())
      .filter(name => name === "_ga" || name.startsWith("_ga_"));
  }

  function expire(name, domain) {
    document.cookie = `${name}=; path=/; max-age=0${domain ? `; domain=${domain}` : ""}`;
  }

  // On the parent domain only what is this site's: the session cookie always, _ga only beside it and only when no
  // other _ga_* says that another heinzel.team site counts with the same _ga.
  function removeParentCookies(names) {
    expire(SESSION, PARENT);
    const others = names.some(name => name !== "_ga" && name !== SESSION);
    if (names.includes(SESSION) && !others) expire("_ga", PARENT);
  }

  function removeCookies() {
    const names = cookieNames();
    for (const name of names) {
      for (const domain of ["", location.hostname, DOMAIN]) expire(name, domain);
    }
    removeParentCookies(names);
  }

  function load() {
    if (loaded) return;
    loaded = true;
    // Who accepted the first version has the cookies on the parent domain: they go before Google's script loads.
    removeParentCookies(cookieNames());
    window[`ga-disable-${ID}`] = false;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function gtag() {
      window.dataLayer.push(arguments);
    };
    // First of all commands: later, and in config alone, the tag ignores it.
    window.gtag("set", { cookie_domain: DOMAIN });
    window.gtag("consent", "default", {
      analytics_storage: "denied", ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied"
    });
    // The only update, ever.
    window.gtag("consent", "update", { analytics_storage: "granted" });
    window.gtag("js", new Date());
    window.gtag("config", ID, {
      allow_google_signals: false,
      allow_ad_personalization_signals: false,
      cookie_domain: DOMAIN
    });
    const script = document.createElement("script");
    script.async = true;
    script.src = `https://www.googletagmanager.com/gtag/js?id=${ID}`;
    document.head.append(script);
  }

  function set(name, value) {
    if (root.style.getPropertyValue(name) !== value) root.style.setProperty(name, value);
  }

  function room() {
    set("--consent-room", `${banner.hidden ? 0 : banner.getBoundingClientRect().height}px`);
  }

  function ask(asking) {
    banner.hidden = !asking;
    root.classList.toggle("asking", asking);
    room();
  }

  function apply() {
    if (choice === "allow-2") {
      load();
    } else {
      window[`ga-disable-${ID}`] = true;
      removeCookies();
      // A fresh page is the only one that holds none of Google's code.
      if (loaded) {
        location.replace(location.pathname + location.search);
        return;
      }
    }
    if (panel) panel.dataset.choice = choice === "allow-2" ? "allow" : choice || "none";
    document.dispatchEvent(new CustomEvent("hardfelt:consent"));
    ask(choice === null);
  }

  function decide(value) {
    keep(value);
    const inside = banner.contains(document.activeElement);
    apply();
    // The question has gone: the privacy link, where the choice can be changed, takes the focus.
    if (inside) document.querySelector('footer a[href$="/privacy/"]')?.focus({ preventScroll: true });
  }

  // The audio player (listen.js) says when a file starts, reaches its half and ends. Sent only while the visitor's
  // choice is allow and Google's tag is loaded; otherwise dropped, never queued.
  const AUDIO = { play: "audio_play", half: "audio_progress", complete: "audio_complete" };
  document.addEventListener("hardfelt:audio", event => {
    const d = event.detail || {};
    if (choice !== "allow-2" || !loaded || !window.gtag || !AUDIO[d.what]) return;
    window.gtag("event", AUDIO[d.what], {
      audio_id: String(d.id || ""), audio_kind: String(d.kind || ""), audio_lang: String(d.lang || ""),
      audio_seconds: Number(d.seconds) || 0, ...(d.what === "half" ? { audio_percent: 50 } : {})
    });
  });

  // "Become a friend" (friend.js), the share buttons (share.js) and how far an article is read (stats.js), under Google's
  // own names where they are true: a press on the newsletter is not a sign_up, which happens at Substack, unseen by us.
  // Sent under the same condition as the audio, each with the page and its language; a link that leaves goes as a beacon.
  function tell(name, more) {
    if (choice !== "allow-2" || !loaded || !window.gtag) return;
    const slug = document.querySelector("article.post[data-article]")?.dataset.article;
    window.gtag("event", name, {
      article: slug || location.pathname, page_language: (root.lang || "en").slice(0, 2), transport_type: "beacon", ...more
    });
  }
  document.addEventListener("hardfelt:friend", event => {
    const d = event.detail || {};
    if (d.what === "heart" && d.on !== false) tell("friend_heart");
    if (d.what === "open") tell("friend_open", { place: String(d.at || ""), how: String(d.how || "") });
  });
  document.addEventListener("hardfelt:read", event => {
    tell("article_progress", { percent: Number(event.detail?.percent) || 0 });
  });
  function pressed(event) {
    const button = event.target.closest?.("[data-friend], [data-share]");
    if (!button || (event.type === "auxclick" && event.button !== 1)) return;
    const { friend, share } = button.dataset;
    const place = button.dataset.friendAt || "article";
    if (friend === "newsletter") tell("newsletter_open", { place });
    else if (friend && friend !== "share") tell("follow", { channel: friend, place });
    else {
      const article = (button.closest("[data-article]") || document.querySelector("article.post[data-article]"))?.dataset.article;
      tell("share", {
        method: share || "friend", content_type: article ? "article" : "page", item_id: article || location.pathname, place
      });
    }
  }
  document.addEventListener("click", pressed, true);
  document.addEventListener("auxclick", pressed, true);

  // The question is short; "More" opens the whole of it in place, with the way to the notice. Answering needs no opening.
  const more = banner.querySelector(".consent-more");
  const all = banner.querySelector(".consent-all");
  more?.addEventListener("click", () => {
    all.hidden = !all.hidden;
    more.setAttribute("aria-expanded", String(!all.hidden));
  });

  banner.querySelector(".consent-decline").addEventListener("click", () => decide("decline"));
  banner.querySelector(".consent-allow").addEventListener("click", () => decide("allow-2"));

  // Withdrawing takes one press there, as allowing does.
  function bindPanel() {
    panel?.querySelector(".consent-withdraw").addEventListener("click", () => decide("decline"));
    panel?.querySelector(".consent-accept").addEventListener("click", () => decide("allow-2"));
  }
  bindPanel();

  function followOtherPage() {
    read();
    apply();
  }
  addEventListener("storage", event => {
    if (event.key === KEY || event.key === null) {
      if (event.newValue === null) choice = null;
      followOtherPage();
    }
  });
  addEventListener("pageshow", event => {
    if (event.persisted) followOtherPage();
  });

  const watch = "ResizeObserver" in window ? new ResizeObserver(room) : null;
  watch?.observe(banner, { box: "border-box" });

  if (panel) panel.hidden = false;
  followOtherPage();
})();
