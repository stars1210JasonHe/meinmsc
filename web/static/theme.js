// theme.js — dark/light theme toggle
const Theme = (() => {
  function toggle() {
    const body = document.body;
    const current = body.getAttribute("data-theme");
    body.setAttribute("data-theme", current === "dark" ? "light" : "dark");
  }
  return { toggle };
})();
