"use strict";
// The assistant page: requests, previews, and the answer of the TD.

// With postflow, approved.js adds the approved scripts to this page. Alone, it is not loaded.
const scripts = typeof approved === "object" ? approved : null;
let selected = Number(location.hash.slice(1)) || null; // null: a new request
let shown = null; // the last request received
let editing = false; // changing the text of the request shown
const comments = {}; // being written, by request: the page is drawn again when a test starts
let timer = null;
let atWork = 0; // how many requests and tests were running at the last answer
let turn = 0; // answers to an older question are ignored

// --- Loading ------------------------------------------------------------------------

function select(id) {
  if (scripts) scripts.open = null;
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
    const [list, request, found] = await Promise.all([
      call("/api/requests"),
      selected ? call(`/api/requests/${selected}`) : null,
      scripts ? scripts.load() : null,
    ]);
    if (mine !== turn) return;
    drawList(list.requests);
    if (scripts) scripts.receive(found);
    if (request) receive(request);
    const before = atWork;
    atWork = list.requests.filter((item) => item.busy).length + (testBusy(request) ? 1 : 0)
      + (scripts && scripts.busy(found.data) ? 1 : 0);
    if (atWork) wait = 1000;
    if (atWork < before) checkProblems(); // Resolve may have answered, for any request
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
  const same = JSON.stringify(request) === JSON.stringify(shown);
  const waiting = document.querySelector(`.${PREFIX}working`);
  const onlyTime = waiting && shown && shown.id === request.id && request.busy
    && shown.cancelling === request.cancelling;
  shown = request;
  if (onlyTime) waiting.textContent = progress(request); // the Cancel button must stay in place
  else if (!same && !editing) draw();
}

/** Send an action, then show the request as it is now. */
async function act(path, values, control, label) {
  const before = control.textContent;
  control.disabled = true;
  if (label) control.textContent = label;
  alertUser("");
  clearBeside();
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
    return true;
  } catch (error) {
    control.disabled = false;
    if (label) control.textContent = before;
    alertBeside(control, error.message);
    return false;
  }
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
  else if (request.parts.length) parts = [asked(request), several(request)];
  else {
    parts = [asked(request), sent(request), trouble(request),
      request.preview && preview(request), request.preview && said(request.preview),
      request.code && codeBox(request.code), tests(request), sendForm(request),
      sendUnpreviewed(request), sendWithout(request)];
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

/** The tasks found in one request. Each one becomes a request of its own. */
function several(request) {
  const items = request.parts.map((part) => el("li", null, el("div.stack.tight", null,
    el("p.quote", null, part.text),
    part.refused ? el("p.note", null, part.refused) : el("div.row", null, button(T.one_part,
      (event) => act("/api/requests", { text: part.text }, event.currentTarget))))));
  return el("section.card.stack", null, el("h2", null, request.title),
    el("p", null, request.message), el("ol.parts", null, items),
    el("div.row", null, tryAnyway(request, T.one_task)));
}

const tryAnyway = (request, label) => button(label, (event) =>
  act(`/api/requests/${request.id}/anyway`, {}, event.currentTarget));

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
  const { message, matches, comment, decision } = request.sent;
  const box = el(`section.box.stack.${matches === "no" || matches === "unsure" ? "warn" : "info"}`, null,
    el("h2", null, T.sent_title), el("p", null, message),
    matches ? el("p", null, el("strong", null,
      `${matches === "yes" ? "" : "⚑ "}${T.your_answer}${COLON} ${T.match[matches]}`)) : null,
    comment ? el("p.quote", null, `${T.your_comment}${COLON} ${comment}`) : null,
    decision ? null : el("p.soft", null, T.sent_note));
  return decision ? el("div.stack", null, decided(decision), box) : box;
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
    request.can_preview ? el("div.row", null, previewAgain(request)) : null,
    request.can_try_anyway ? el("div.row", null, tryAnyway(request, T.not_that)) : null);
}

function previewAgain(request, kind = "button") {
  const again = button(T.preview_again, () =>
    act(`/api/requests/${request.id}/preview`, {}, again), kind);
  return again;
}

const preview = (request) => previewCard(request.preview, {
  text: request.text,
  again: request.can_preview ? previewAgain(request, "button.end") : null,
  warning: [request.words_only, request.can_change && !request.sent && NO_RESOLVE].filter(Boolean)
    .join(" "),
});

function tests(request) {
  if (!request.can_test && !request.tests.length) return null;
  return testsCard(request.tests, `request ${request.id}`, request.can_test && ((values, control) =>
    act(`/api/requests/${request.id}/test`, { ...values, preview: request.preview_id }, control)),
  draw);
}

function keptComment(request) {
  const field = commentField();
  field.value = comments[request.id] || "";
  field.addEventListener("input", () => { comments[request.id] = field.value; });
  return field;
}

function sendForm(request) {
  if (!request.can_send || testBusy(request)) return null; // the open timeline is the copy
  const comment = keptComment(request);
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

/** The script, but no preview: only when there is no Resolve for this person. */
function sendUnpreviewed(request) {
  if (!request.can_send_unpreviewed) return null;
  const comment = keptComment(request);
  const send = (values) => (event) => act(`/api/requests/${request.id}/send`,
    { ...values, comment: comment.value }, event.currentTarget);
  return el("section.card.stack", null, el("label.field", null, T.comment, comment),
    el("div.row", null,
      button(T.send_unpreviewed, send({ without_preview: true }), "button.main"),
      button(T.send_without, send({ without_script: true }))));
}

function sendWithout(request) {
  if (!request.can_send_without || request.can_send_unpreviewed) return null;
  const comment = keptComment(request);
  const submit = button(T.send_without, () => act(`/api/requests/${request.id}/send`,
    { without_script: true, comment: comment.value }, submit), "button.main");
  return el("section.card.stack", null, el("label.field", null, T.comment, comment),
    el("div.row", null, submit));
}

// --- Start --------------------------------------------------------------------------

window.addEventListener("hashchange", () => {
  const script = scripts && location.hash.match(HASH);
  if (script) scripts.select(Number(script[1]));
  else select(Number(location.hash.slice(1)) || null);
});
if (!selected && !(scripts && scripts.open)) draw();
refresh();
checkProblems();
