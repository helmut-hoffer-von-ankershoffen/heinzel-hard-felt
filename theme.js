// Light paper by default. Dark only when the reader presses the switch at the top; the choice is kept here.
// Without this script the page is light. Nothing is sent anywhere.
(() => {
  const KEY = "hardfelt-theme";
  const root = document.documentElement;
  let kept = null;
  try {
    kept = localStorage.getItem(KEY);
  } catch {
    // No storage: the choice lasts for this page only.
  }
  if (kept === "light" || kept === "dark") root.dataset.theme = kept;
  root.classList.add("js");

  function current() {
    return root.dataset.theme === "dark" ? "dark" : "light";
  }

  document.addEventListener("DOMContentLoaded", () => {
    const button = document.querySelector(".theme-switch");
    if (!button) return;
    const label = () => button.setAttribute("aria-pressed", String(current() === "dark"));
    label();
    button.addEventListener("click", () => {
      const next = current() === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      try {
        localStorage.setItem(KEY, next);
      } catch {
        // As above.
      }
      label();
    });
  });
})();
