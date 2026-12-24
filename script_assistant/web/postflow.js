"use strict";
// Only with postflow, which has the login: its light or dark colours, its language, and the way back.
// It is loaded first and at once, so that the page never shows the wrong colours.
// The addresses here are those of postflow itself, so they do not start with BASE.

const lightOrDark = () => {
  try {
    return localStorage.theme === "light" ? "light" : "dark"; // dark the first time, as in postflow
  } catch { return "dark"; }
};

function showTheme(theme) {
  document.documentElement.dataset.theme = theme;
  for (const choice of document.querySelectorAll("#themes button")) {
    choice.setAttribute("aria-pressed", String(choice.dataset.theme === theme));
  }
}

/** Nobody is logged in any more. common.js calls this when postflow says so. */
function sessionEnded() {
  const here = location.pathname + location.search + location.hash;
  location.href = `/login?next=${encodeURIComponent(here)}`;
}

/** The language belongs to the account: postflow keeps it, then the page is asked for again. */
async function changeLanguage(control) {
  control.disabled = true;
  const lang = control.dataset.lang;
  try {
    const answer = await fetch("/web/lang", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lang }),
    });
    if (!answer.ok) {
      const { error } = await answer.json().catch(() => ({}));
      if (error === "err_session") sessionEnded();
      throw new Error();
    }
    try { localStorage.lang = lang; } catch { /* the account has it */ }
    location.reload();
  } catch { control.disabled = false; }
}

/** Only on the configuration page. */
async function buildIndex(control, base) {
  control.disabled = true;
  const note = document.getElementById("alert");
  note.textContent = "";
  try {
    const response = await fetch(`${base}/index`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
    });
    const answer = await response.json();
    if (answer.error === "err_session") sessionEnded();
    else if (response.ok) location.reload();
    else note.textContent = answer.error;
  } catch { note.textContent = control.dataset.lost; }
  control.disabled = false;
}

showTheme(lightOrDark());
window.addEventListener("storage", (event) => {
  if (event.key === "theme") showTheme(lightOrDark());
});
document.addEventListener("DOMContentLoaded", () => {
  showTheme(lightOrDark());
  for (const choice of document.querySelectorAll("#themes button")) {
    choice.addEventListener("click", () => {
      try { localStorage.theme = choice.dataset.theme; } catch { /* for this page only */ }
      showTheme(choice.dataset.theme);
    });
  }
  for (const choice of document.querySelectorAll("#languages button")) {
    choice.addEventListener("click", () => changeLanguage(choice));
  }
  const build = document.getElementById("build");
  if (build) build.addEventListener("click", () => buildIndex(build, document.body.dataset.base));
});
