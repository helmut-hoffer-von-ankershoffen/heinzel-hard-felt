// An article's share button. No third-party code; nothing is loaded from anywhere. Where the browser has a system
// share sheet (Web Share) the press opens it, inside the click itself; otherwise the menu in the page opens: copy
// link, email and plain links. Without script the menu opens all the same, without copy.
// Counting is not done here: a press is marked with data-share and data-article for whoever counts.
(() => {
  "use strict";
  const boxes = [...document.querySelectorAll(".art-share")];
  let native = typeof navigator.share === "function";
  // What is shared is the page's own canonical address and its title.
  const url = document.querySelector('link[rel="canonical"]')?.href || location.href.split("#")[0];
  const title = document.querySelector(".post-title")?.textContent.trim() || document.title;

  for (const box of boxes) {
    const summary = box.querySelector("summary");
    const copy = box.querySelector(".art-copy");
    if (copy) copy.hidden = false;
    if (native) summary.dataset.share = "native";
    summary.addEventListener("click", event => {
      if (!native) return;
      event.preventDefault();
      const text = box.dataset.send || box.dataset.text; // an article's sentence for a friend, or the shop's words
      navigator.share(text ? { title, text, url } : { title, url }).catch(error => {
        if (error && error.name === "AbortError") return; // the reader closed the sheet
        // The sheet does not work here: the menu takes over.
        native = false;
        for (const other of boxes) delete other.querySelector("summary").dataset.share;
        box.open = true;
      });
    });
    box.addEventListener("keydown", event => {
      if (event.key !== "Escape" || !box.open) return;
      box.open = false;
      summary.focus();
    });
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(text);
    return Promise.reject(new Error("no clipboard"));
  }

  document.addEventListener("click", event => {
    for (const box of boxes) if (box.open && !box.contains(event.target)) box.open = false;
    const button = event.target.closest(".art-copy button");
    if (!button) return;
    const label = button.dataset.label || button.textContent;
    button.dataset.label = label;
    const say = text => {
      button.textContent = text;
      setTimeout(() => { button.textContent = label; }, 2000);
    };
    const words = JSON.parse(button.dataset.strings);
    const send = button.closest(".art-share").dataset.send;
    copyText(send ? `${send} ${url}` : url).then(() => say(words.done), () => say(words.failed));
  });
})();
