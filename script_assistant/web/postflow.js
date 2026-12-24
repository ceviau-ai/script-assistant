"use strict";
// Only with postflow. It is the start of the script of each page: see page_script() in server.py.
// Postflow has the header, the menu, the language and the colours. Its addresses do not start with BASE.

if (typeof STARTED !== "undefined") await STARTED; // the page of postflow is drawn, and can be seen

/** Nobody is logged in any more. common.js calls this when postflow says so. */
function sessionEnded() {
  const here = location.pathname + location.search + location.hash;
  location.href = `/login?next=${encodeURIComponent(here)}`;
}

/** Only on the configuration page. */
async function buildIndex(control) {
  control.disabled = true;
  const note = document.getElementById("sa_alert");
  note.textContent = "";
  try {
    const response = await fetch(`${control.dataset.base}/index`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
    });
    const answer = await response.json();
    if (answer.error === "err_session") sessionEnded();
    else if (response.ok) location.reload();
    else note.textContent = answer.error;
  } catch { note.textContent = control.dataset.lost; }
  control.disabled = false;
}

// Postflow has saved the new language: the words of this part of the page come from the server.
window.addEventListener("langsaved", () => location.reload());
document.getElementById("sa_build")?.addEventListener("click", (event) => buildIndex(event.target));
