"use strict";
// The assistant page. It shows what the server says, and only ever inserts it as text.

const T = JSON.parse(document.body.dataset.labels);
const COLON = document.documentElement.lang === "fr" ? " :" : ":";
const $ = (id) => document.getElementById(id);

let selected = Number(location.hash.slice(1)) || null; // null: a new request
let shown = null; // the last request received
let editing = false; // changing the text of the request shown
let timer = null;
let turn = 0; // answers to an older question are ignored

/** el("p.soft", {title: "x"}, "text", otherElement, null) */
function el(kind, options, ...children) {
  const [tag, ...classes] = kind.split(".");
  const node = document.createElement(tag);
  if (classes.length) node.className = classes.join(" ");
  for (const [name, value] of Object.entries(options || {})) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name in node) node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((child) => child !== null && child !== ""));
  return node;
}

const button = (label, action, kind = "button") =>
  el(kind, { type: "button", onclick: action }, label);

async function call(path, values) {
  let response;
  try {
    response = await fetch(path, values === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
  } catch {
    throw new Error(T.lost);
  }
  const answer = await response.json().catch(() => ({ error: T.bad_request }));
  if (!response.ok) throw new Error(answer.error || T.bad_request);
  return answer;
}

function alertUser(message) {
  $("alert").replaceChildren(...(message ? [el("p.box.danger", null, message)] : []));
  if (message) $("alert").scrollIntoView({ block: "nearest" });
}

// --- Loading ------------------------------------------------------------------------

function select(id) {
  selected = id;
  shown = null;
  editing = false;
  history.replaceState(null, "", id ? `#${id}` : location.pathname);
  alertUser("");
  if (!id) draw();
  refresh();
}

async function refresh() {
  clearTimeout(timer);
  const mine = ++turn;
  let wait = 0;
  try {
    const [list, request] = await Promise.all([
      call("/api/requests"),
      selected ? call(`/api/requests/${selected}`) : null,
    ]);
    if (mine !== turn) return;
    drawList(list.requests);
    if (request) receive(request);
    if (list.requests.some((item) => item.busy)) wait = 1000;
    if ($("alert").textContent === T.lost) alertUser("");
  } catch (error) {
    if (mine !== turn) return;
    alertUser(error.message);
    if (error.message === T.lost) wait = 3000;
  }
  if (wait) timer = setTimeout(refresh, wait);
}

/** Only draw what changed, so that an answer being typed is not lost. */
function receive(request) {
  const finished = shown && shown.busy && !request.busy;
  const same = JSON.stringify(request) === JSON.stringify(shown);
  const waiting = document.querySelector(".working");
  const onlyTime = waiting && shown && shown.id === request.id && request.busy
    && shown.cancelling === request.cancelling;
  shown = request;
  if (onlyTime) waiting.textContent = progress(request); // the Cancel button must stay in place
  else if (!same && !editing) draw();
  if (finished) checkProblems();
}

/** Send an action, then show the request as it is now. */
async function act(path, values, control, label) {
  const before = control.textContent;
  control.disabled = true;
  if (label) control.textContent = label;
  alertUser("");
  try {
    const request = await call(path, values);
    editing = false;
    if (request.id !== selected) {
      selected = request.id;
      history.replaceState(null, "", `#${selected}`);
    }
    turn++;
    shown = null;
    receive(request);
    refresh();
  } catch (error) {
    control.disabled = false;
    if (label) control.textContent = before;
    alertUser(error.message);
  }
}

async function checkProblems() {
  let problems = [];
  try {
    problems = (await call("/api/problems")).problems;
  } catch { /* refresh() says when the server does not answer */ }
  $("problems").replaceChildren(...(problems.length ? [el("div.box.warn", null,
    el("strong", null, T.health_title),
    el("ul", null, problems.map((problem) => el("li", null, problem))),
    button(T.health_again, (event) => {
      event.target.disabled = true;
      checkProblems();
    }))] : []));
}

// --- Drawing ------------------------------------------------------------------------

function drawList(requests) {
  const items = requests.map((request) => {
    const item = el("button.item", { type: "button", onclick: () => select(request.id) },
      el("span.text", null, request.text),
      el("span.soft", null, `${request.label} · ${request.time}`),
      request.flag ? el("span.soft.flag", null, `⚑ ${request.flag}`) : null);
    if (request.id === selected) item.setAttribute("aria-current", "true");
    return el("li", null, item);
  });
  const focused = $("list").contains(document.activeElement);
  if (focused && $("list").dataset.last === JSON.stringify([requests, selected])) return;
  $("list").dataset.last = JSON.stringify([requests, selected]);
  $("list").replaceChildren(
    button(T.new_request, () => select(null)),
    el("h2", null, T.my_requests),
    items.length ? el("ul", null, items) : el("p.soft", null, T.none_yet));
}

function draw() {
  const request = shown;
  let parts;
  if (!selected) parts = [form("")];
  else if (!request) parts = [];
  else if (editing) parts = [form(request.text, request)];
  else if (request.busy) parts = [asked(request), working(request)];
  else if (request.status === "question") parts = [asked(request), question(request)];
  else {
    parts = [asked(request), sent(request), trouble(request),
      request.preview && preview(request), request.preview && said(request.preview),
      code(request), sendForm(request), sendWithout(request)];
  }
  $("main").replaceChildren(...parts.filter(Boolean));
}

function form(text, old) {
  const area = el("textarea", { rows: 3, maxLength: T.max_text, value: text, required: true });
  const submit = el("button.main", null, old ? T.try_again : T.write);
  const start = (event) => {
    event.preventDefault();
    if (!area.value.trim() || submit.disabled) return;
    act("/api/requests", { text: area.value, ...(old ? { replaces: old.id } : {}) }, submit);
  };
  area.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) start(event);
  });
  setTimeout(() => area.focus());
  return el("form.card.stack", { onsubmit: start },
    el("label.field", null, T.ask, area),
    el("p.soft", null, old ? (old.sent ? T.again_after_sent : T.changing) : T.hint),
    el("div.row", null, submit, old ? button(T.keep_text, () => { editing = false; draw(); })
      : null));
}

function asked(request) {
  const clip = request.clip ? T[`clip_${request.clip}`] : "";
  return el("section.card.stack", null,
    el("div.row", null, el("h2", null, T.request),
      request.can_change ? button(T.change, () => { editing = true; draw(); }, "button.end")
        : null),
    el("p.quote", null, request.text),
    clip ? el("p.soft", null, `${T.clip_answer}${COLON} ${clip.toLowerCase()}`) : null);
}

function question(request) {
  const choice = (clip) => el("button", {
    type: "button",
    onclick: (event) => act(`/api/requests/${request.id}/answer`, { clip }, event.currentTarget),
  }, el("span", null, T[`clip_${clip}`]), el("span.soft", null, T[`clip_${clip}_note`]));
  return el("section.card.stack", null, el("h2", null, T.clip_question),
    el("div.choices", null, choice("bin"), choice("timeline")));
}

const progress = (request) => `${request.progress} · ${request.seconds} ${T.seconds}`;

function working(request) {
  const cancel = button(request.cancelling ? T.cancelling : T.cancel, () =>
    act(`/api/requests/${request.id}/cancel`, {}, cancel, T.cancelling), "button.end");
  cancel.disabled = request.cancelling;
  return el("section.card.stack", { role: "status" },
    el("div.row", null,
      el("p.working", null, progress(request)), cancel),
    el("p.soft", null, T.progress_note));
}

function sent(request) {
  if (!request.sent) return null;
  const { message, matches, comment } = request.sent;
  return el(`section.box.stack.${matches === "no" || matches === "unsure" ? "warn" : "info"}`, null,
    el("h2", null, T.sent_title), el("p", null, message),
    matches ? el("p", null, el("strong", null,
      `${matches === "yes" ? "" : "⚑ "}${T.your_answer}${COLON} ${T.match[matches]}`)) : null,
    comment ? el("p.quote", null, `${T.your_comment}${COLON} ${comment}`) : null,
    el("p.soft", null, T.sent_note));
}

/** Why there is no preview, or what happened to the last try. */
function trouble(request) {
  if (!request.title) {
    const message = request.error || request.message;
    return message ? el("p.box.info", null, message) : null;
  }
  return el("section.box.warn.stack", null, el("h2", null, request.title),
    request.error ? el("p", null, el("strong", null, request.error)) : null,
    el("p", null, request.message),
    request.reasons.length ? el("details", null, el("summary", null, T.reasons),
      el("ul", null, request.reasons.map((reason) => el("li", null, reason)))) : null,
    request.can_preview ? el("div.row", null, previewAgain(request)) : null);
}

function previewAgain(request, kind = "button") {
  const again = button(T.preview_again, () =>
    act(`/api/requests/${request.id}/preview`, {}, again), kind);
  return again;
}

function preview(request) {
  const data = request.preview;
  return el("section.card.stack", null,
    data.serious ? el("p.box.danger", null, el("strong", null, data.serious)) : null,
    data.warning ? el("div.box.danger", null, el("strong", null, data.warning),
      el("ul", null, data.reasons.map((reason) => el("li", null, reason)))) : null,
    el("div.row", null, el("h2", null, data.title),
      request.can_preview ? previewAgain(request, "button.end") : null),
    el("dl.place", { title: data.timeline_detail }, data.place.map(([name, value]) =>
      el("div", null, el("dt", null, name + COLON), el("dd", null, value)))),
    request.words_only ? el("p.box.warn", null, request.words_only) : null,
    el("div.compare", null,
      el("div.asked", null, el("h3", null, T.you_asked), el("p.quote", null, request.text)),
      el("div", null, el("h3", null, data.summary),
        data.nothing ? el("p.sentence", null, data.nothing) : null,
        data.changes.map(change),
        data.exit ? el("p.note", null, data.exit) : null)),
    el("p.soft", null, [data.assumed, data.valid, data.sent].filter(Boolean).join(" ")));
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

function code(request) {
  if (!request.code) return null;
  const block = el("div", { hidden: true }, el("p.soft", null, T.code_note),
    el("pre", null, request.code));
  const toggle = button(T.show_code, () => {
    block.hidden = !block.hidden;
    toggle.textContent = block.hidden ? T.show_code : T.hide_code;
    toggle.setAttribute("aria-expanded", String(!block.hidden));
  });
  toggle.setAttribute("aria-expanded", "false");
  return el("section", null, toggle, block);
}

const commentField = () => el("textarea", { rows: 2, maxLength: T.max_text });

function sendForm(request) {
  if (!request.can_send) return null;
  const comment = commentField();
  const submit = el("button.main", { disabled: true }, T.send);
  const flag = el("p.box.warn", { hidden: true });
  let matches = null;
  const radio = (value) => el("label", null, el("input", {
    type: "radio", name: "matches", value,
    onchange: () => {
      matches = value;
      submit.disabled = false;
      flag.hidden = value === "yes";
      flag.textContent = T.match_flag[value] || "";
    },
  }), T.match[value]);
  return el("form.card.stack", {
    onsubmit: (event) => {
      event.preventDefault();
      if (!matches || submit.disabled) return;
      act(`/api/requests/${request.id}/send`,
        { matches, comment: comment.value, preview: request.preview_id }, submit, T.sending);
    },
  },
  el("fieldset", null, el("legend", null, T.match_question),
    el("div.radios", null, radio("yes"), radio("no"), radio("unsure"))),
  flag,
  el("label.field", null, T.comment, comment),
  el("div.row", null, submit));
}

function sendWithout(request) {
  if (!request.can_send_without) return null;
  const comment = commentField();
  const submit = button(T.send_without, () => act(`/api/requests/${request.id}/send`,
    { without_script: true, comment: comment.value }, submit), "button.main");
  return el("section.card.stack", null, el("label.field", null, T.comment, comment),
    el("div.row", null, submit));
}

// --- Start --------------------------------------------------------------------------

for (const link of document.querySelectorAll("nav a")) {
  if (link.dataset.lang === document.documentElement.lang) link.setAttribute("aria-current", "true");
  link.addEventListener("click", (event) => { // keep the request that is open
    event.preventDefault();
    location.href = `${link.href}${selected ? `#${selected}` : ""}`;
  });
}
window.addEventListener("hashchange", () => select(Number(location.hash.slice(1)) || null));
if (!selected) draw();
refresh();
checkProblems();
