"use strict";
// What every page uses. It shows what the server says, and only ever inserts it as text.

const ROOT = document.querySelector("[data-labels]"); // the body, or this tool's part of postflow's page
const BASE = ROOT.dataset.base; // the start of every address, or nothing
const PREFIX = ROOT.dataset.prefix || ""; // of every class and id: with postflow, the page has others
const T = JSON.parse(ROOT.dataset.labels);
const COLON = ROOT.closest("[lang]").lang === "fr" ? " :" : ":";
const $ = (id) => document.getElementById(PREFIX + id);


/** el("p.soft", {title: "x"}, "text", otherElement, null). It adds PREFIX to the classes and the id. */
function el(kind, options, ...children) {
  const [tag, ...classes] = kind.split(".");
  const node = document.createElement(tag);
  if (classes.length) node.className = classes.map((name) => PREFIX + name).join(" ");
  for (const [name, value] of Object.entries(options || {})) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "id") node.id = PREFIX + value;
    else if (name in node) node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((child) => child !== null && child !== ""));
  return node;
}

const button = (label, action, kind = "button") =>
  el(kind, { type: "button", onclick: action }, label);

/** path starts with /api/: the start of the address is added here, and nowhere else. */
async function call(path, values) {
  let response;
  try {
    response = await fetch(BASE + path, values === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
  } catch {
    throw new Error(T.lost);
  }
  const answer = await response.json().catch(() => ({ error: T.bad_request }));
  if (answer.error === "err_session" && typeof sessionEnded === "function") {
    sessionEnded();
    throw new Error(T.session);
  }
  if (!response.ok) throw new Error(answer.error || T.bad_request);
  return answer;
}

function alertUser(message) {
  $("alert").replaceChildren(...(message ? [el("p.box.danger", null, message)] : []));
  if (message) $("alert").scrollIntoView({ block: "nearest" });
}

/** Why a button did nothing, under its row: the top of the page can be out of view. */
function alertBeside(control, message) {
  clearBeside();
  const place = control.closest(`.${PREFIX}row, .${PREFIX}choices`) || control;
  const note = el("p.box.danger.beside", { role: "alert" }, message);
  place.after(note);
  note.scrollIntoView({ block: "nearest" });
}

function clearBeside() {
  for (const note of document.querySelectorAll(`.${PREFIX}beside`)) note.remove();
}

async function checkProblems() {
  let problems = [];
  try {
    problems = (await call("/api/problems")).problems;
  } catch { /* each page says when the server does not answer */ }
  $("problems").replaceChildren(...(problems.length ? [el("div.box.warn", null,
    el("strong", null, T.health_title),
    el("ul", null, problems.map((problem) => el("li", null, problem))),
    button(T.health_again, (event) => {
      event.target.disabled = true;
      checkProblems();
    }))] : []));
}

// --- Previews and code ---------------------------------------------------------------

/** One preview, beside what was asked. options: text, asked, again, warning, by. */
function previewCard(data, options) {
  return el("section.card.stack", null,
    data.serious ? el("p.box.danger", null, el("strong", null, data.serious)) : null,
    data.warning ? el("div.box.danger", null, el("strong", null, data.warning),
      el("ul", null, data.reasons.map((reason) => el("li", null, reason)))) : null,
    [[data.outside_title, data.outside], [data.alone_title, data.alone]].map(([title, lines]) =>
      lines.length ? el("div.box.danger", null, el("strong", null, title),
        el("ul", null, lines.map((line) => el("li", null, line)))) : null),
    el("div.row", null, el("h2", null, data.title), options.again || null),
    options.by ? el("p.soft", null, options.by) : null,
    el("dl.place", { title: data.timeline_detail }, data.place.map(([name, value]) =>
      el("div", null, el("dt", null, name + COLON), el("dd", null, value)))),
    options.warning ? el("p.box.warn", null, options.warning) : null,
    data.subclips ? subclipsBox(data.subclips) : null,
    el("div.compare", null,
      el("div.asked", null, el("h3", null, options.asked || T.you_asked),
        el("p.quote", null, options.text)),
      el("div", null, el("h3", null, data.summary),
        data.nothing ? el("p.sentence", null, data.nothing) : null,
        data.changes.map(change),
        data.exit ? el("p.note", null, data.exit) : null)),
    el("p.soft", null, [data.assumed, data.valid, data.sent].filter(Boolean).join(" ")));
}

/** What a script that makes subclips leaves out, first, then every subclip with its timecode. */
function subclipsBox(data) {
  return el("div.stack.tight", null,
    data.skipped.length ? el("div.box.danger", null, el("strong.big", null, data.skipped_title),
      el("ul", null, data.skipped.map((clip) => el("li", null, el("strong", null, clip.name),
        ` (${clip.place})${COLON} ${clip.why}`)))) : null,
    data.warning ? el("p.box.warn", null, data.warning) : null,
    data.all ? el("p.ok", null, `✓ ${data.all}`) : null,
    data.range ? el("p.soft", null, data.range) : null,
    data.clips.length ? el("details", { open: true }, el("summary", null, data.title),
      el("ul.lines", null, data.clips.map((clip) => el("li", null, el("strong", null, clip.name),
        ` · ${clip.times} · ${clip.frames}`,
        clip.note ? el("p.note.flagged", null, `⚑ ${clip.note}`) : null)))) : null);
}

function change(data) {
  const items = (labels) => el("ul", null, labels.map((label) => el("li", null, label)));
  return el(data.danger ? "article.change.danger" : "article.change", null,
    data.danger ? el("span.badge", null, data.danger) : null,
    el("p.sentence", null, data.sentence),
    data.notes.map((note) => el("p.note", null, note)),
    data.objects.length ? el("details", { open: data.objects.length <= 10 },
      el("summary", null, `${T.on} (${data.objects.length})`), items(data.objects)) : null,
    el("details", null, el("summary", null, T.details),
      el("p", null, el("code", null, data.call)),
      el("p.soft", null, [data.times, data.lines, data.description].filter(Boolean).join(" · ")),
      data.into ? el("p.soft", null, data.into) : null,
      data.on.length ? items(data.on) : null));
}

function said(data) {
  if (!data.said.length) return null;
  return el("section.said", null, el("h3", null, T.said), el("p.soft", null, T.said_note),
    el("pre", null, data.said.join("\n")));
}

/** A button that shows and hides the code. */
function codeBox(source, { show = T.show_code, hide = T.hide_code, note = T.code_note } = {}) {
  const block = el("div", { hidden: true }, note ? el("p.soft", null, note) : null,
    el("pre", null, source));
  const toggle = button(show, () => {
    block.hidden = !block.hidden;
    toggle.textContent = block.hidden ? show : hide;
    toggle.setAttribute("aria-expanded", String(!block.hidden));
  });
  toggle.setAttribute("aria-expanded", "false");
  return el("section", null, toggle, block);
}

/** Why this person has no Resolve here. In a demo, the top of the page says it once. */
const NO_RESOLVE = T.demo ? "" : T.station;

/** For a button that needs Resolve: without it, the reason. */
const needsResolve = (control) => control && T.station
  ? NO_RESOLVE && el("p.soft", null, NO_RESOLVE) : control;

const commentField = () => el("textarea", { rows: 2, maxLength: T.max_text });

/** What the TD answered: on the assistant page and in the inbox. */
function decided(decision) {
  return el(`section.box.stack.${decision.approved ? "good" : "danger"}`, null,
    el("h2", null, decision.title), el("p", null, decision.message),
    decision.comment ? el("p.quote", null, `${T.td_comment}${COLON} ${decision.comment}`) : null,
    decision.edited ? el("p", null, decision.edited) : null,
    decision.link ? el("p", null, el("a", { href: BASE + decision.link }, T.see_library))
      : null);
}

// --- Header ---------------------------------------------------------------------------

for (const link of document.querySelectorAll("#languages a")) {
  if (link.dataset.lang === document.documentElement.lang) link.setAttribute("aria-current", "true");
  link.addEventListener("click", (event) => { // keep what is open
    event.preventDefault();
    location.href = `${link.href}${location.hash}`;
  });
}
for (const link of document.querySelectorAll("#pages a")) {
  if (link.pathname === location.pathname) link.setAttribute("aria-current", "page");
}
$("role")?.addEventListener("change", async (event) => {
  try {
    const role = event.target.value;
    await call("/api/role", { role });
    // What is open belongs to the other role: its number means nothing here.
    location.href = BASE + (role === "td" ? "/inbox" : "/");
  } catch (error) {
    alertUser(error.message);
  }
});
