"use strict";
// What the TD inbox and the library share: loading, the code, its checks and the approval.

let selected = Number(location.hash.slice(1)) || null;
let shown = null; // the last answer about what is selected
let editing = false;
let typed = {}; // what is being written, kept when the page is drawn again
let timer = null;
let turn = 0; // answers to an older question are ignored
let page = null; // {base, loadList(), drawList(list), draw()}

function select(id) {
  if (id !== selected || !shown) typed = {};
  selected = id;
  shown = null;
  editing = false;
  history.replaceState(null, "", id ? `#${id}` : location.pathname);
  alertUser("");
  refresh();
}

const isBusy = (data) => Boolean(data && (data.run.busy || testBusy(data)
  || (typeof realBusy === "function" && realBusy(data)) || (data.review && data.review.run.busy)));

async function refresh() {
  clearTimeout(timer);
  const mine = ++turn;
  let wait = 0;
  try {
    const [list, data] = await Promise.all([
      page.loadList(), selected ? call(`${page.base}/${selected}`) : null]);
    if (mine !== turn) return;
    page.drawList(list);
    receive(data);
    if (isBusy(data)) wait = 1000;
    if ($("alert").textContent === T.lost) alertUser("");
  } catch (error) {
    if (mine !== turn) return;
    alertUser(error.message);
    if (error.message === T.lost) wait = 3000;
    else if (!shown) $("main").replaceChildren();
  }
  if (wait) timer = setTimeout(refresh, wait);
}

/** Only draw what changed, so that nothing being typed or read is lost. */
function receive(data) {
  const same = shown && JSON.stringify(data) === JSON.stringify(shown);
  const finished = isBusy(shown) && !isBusy(data);
  shown = data;
  if (!same && !editing) page.draw();
  if (finished) checkProblems();
}

/** Send an action about what is selected, then show it as it is now. */
async function act(name, values, control) {
  control.disabled = true;
  alertUser("");
  clearBeside();
  try {
    const data = await call(`${page.base}/${selected}/${name}`, values);
    if (name === "approve" || name === "reject") typed = {};
    editing = false;
    turn++;
    shown = null;
    receive(data);
    refresh();
    return true;
  } catch (error) {
    control.disabled = false;
    alertBeside(control, error.message);
    return false;
  }
}

function start(settings) {
  page = settings;
  window.addEventListener("hashchange", () => {
    const id = Number(location.hash.slice(1)) || null;
    if (id !== selected) select(id);
  });
  refresh();
  checkProblems();
}

// --- What the TD reviews ----------------------------------------------------------------

function valuesCard(values) {
  return el("div.stack.tight", null, el("h3", null, T.values),
    values.length ? el("dl.place", null, values.map(([name, value]) =>
      el("div", null, el("dt", null, name + COLON), el("dd", null, value))))
      : el("p.soft", null, T.values_none));
}

const buriedBox = (values) => values.length ? el("div.box.warn", null, T.buried,
  el("ul", null, values.map((value) => el("li", null, value)))) : null;

const working = (run, script) => {
  if (!run.busy) return run.problem ? el("p.box.warn", null, run.problem) : null;
  const cancel = button(T.cancel, () => act("cancel", { script }, cancel), "button.end");
  return el("section.card.row", { role: "status" }, el("p.working", null, run.progress), cancel);
};

/** The previews of a review: the one that counts first, then the assistant's if it differs. */
function reviewPreviews(review, text, asked, warning, locked) {
  const again = T.station || locked || review.run.busy || !review.script || (review.checks || []).length ? null
    : button(review.previews.length ? T.preview_again : T.make_preview,
      (event) => act("preview", { script: review.script }, event.currentTarget), "button.end");
  const card = (data, options) => el("div.stack", null,
    previewCard(data, { text, asked, by: `${T.preview_by} ${data.by}`, ...options }), said(data));
  const [first, second] = review.previews;
  if (!first || (review.edited && first.note)) { // this exact code has no preview yet
    const missing = review.script ? el("section.card.row", null,
      el("p", null, el("strong", null, T.no_preview_yet)), again,
      NO_RESOLVE && !locked ? el("p.soft", null, NO_RESOLVE) : null) : null;
    return [review.run.busy ? null : missing, first ? card(first, { warning: first.note }) : null];
  }
  const parts = [review.two_places ? el("p.box.warn", null, el("strong", null, review.two_places))
    : null, card(first, { again, warning })];
  if (second && review.two_places) parts.push(card(second, { warning: second.note }));
  else if (second) {
    parts.push(el("details", null, el("summary", null, T.other_preview),
      card(second, { warning: second.note })));
  }
  return parts;
}

/** script: the code to test, or null if it cannot be tested now. */
const reviewTests = (data, script) => script || data.tests.length ? testsCard(data.tests,
  `script ${script}`, script && ((values, control) => act("test", { ...values, script }, control)),
  () => page.draw()) : null;

function checksCard(review) {
  if (!review.script) return null;
  const { checks } = review;
  return el("section.card.stack", null, el("h2", null, T.checks),
    checks === null ? el("p.box.warn", null, T.checks_none)
      : checks.length ? el("div.box.danger", null, el("strong", null, T.checks_bad),
        el("ul", null, checks.map((check) => el("li", null,
          `${T.line} ${check.line}${COLON} ${check.reason} ${check.fix}`))))
        : el("p.ok", null, `✓ ${T.checks_ok}`),
    valuesCard(review.values), buriedBox(review.buried));
}

/** The code of a review. Showing it tells the server that this TD has opened it. */
function reviewCode(review, locked) {
  if (editing) return editor(review);
  const edit = async (event) => {
    const control = event.currentTarget;
    if (review.script && !review.opened && !await act("open", { script: review.script }, control)) {
      return;
    }
    editing = true;
    page.draw();
  };
  if (!review.script) {
    return locked ? null : el("section.card.stack", null, el("h2", null, T.no_script_title),
      el("p", null, T.no_script_text), el("div.row", null, button(T.write_script, edit)));
  }
  const source = el("pre", { hidden: !typed.code_open || !review.opened }, review.code);
  const toggle = button(source.hidden ? T.show_code : T.hide_code, async () => {
    if (!review.opened) {
      typed.code_open = true;
      await act("open", { script: review.script }, toggle);
      return;
    }
    source.hidden = !source.hidden;
    typed.code_open = !source.hidden;
    toggle.textContent = source.hidden ? T.show_code : T.hide_code;
  });
  return el("section.card.stack", null, el("h2", null, T.code),
    review.edited ? el("p.soft", null, review.edited) : null,
    el("div.row", null, toggle, locked ? null : button(T.edit, edit),
      review.edited && !locked ? button(T.discard, (event) =>
        act("discard", { script: review.script }, event.currentTarget)) : null),
    source,
    review.original ? codeBox(review.original, { show: T.original, note: "" }) : null);
}

function editor(review) {
  const area = el("textarea.code", { rows: 24, maxLength: T.max_code, spellcheck: false,
    value: typed.code ?? (review.code || review.start), oninput: () => { typed.code = area.value; } });
  area.setAttribute("aria-label", T.code);
  const save = button(T.save_code, async () => {
    if (await act("edit", { script: review.script, code: area.value }, save)) delete typed.code;
  }, "button.main");
  return el("section.card.stack", null, el("h2", null, T.code), el("p.soft", null, T.edit_note),
    area, el("div.row", null, save, button(T.stop_editing, () => {
      delete typed.code;
      editing = false;
      page.draw();
    })));
}

/** Name, descriptions, Approve and what blocks it. reject: also a comment and Reject. */
function approval(review, saved, label, reject) {
  const field = (name, kind, longest, options = {}) => {
    const input = el(kind, { maxLength: longest, value: typed[name] ?? (saved[name] || ""),
      oninput: () => { typed[name] = input.value; }, ...options });
    return el("label.field", null, name === "comment" ? T.comment_assistant : T[name], input);
  };
  const values = () => ({
    script: review.script, preview: review.preview_id, comment: typed.comment || "",
    ...Object.fromEntries(["name", "description_fr", "description_en"].map(
      (name) => [name, typed[name] ?? (saved[name] || "")])),
  });
  const approve = button(label, () => act("approve", values(), approve), "button.main");
  approve.disabled = editing || review.blocks.length > 0;
  const refuse = button(T.reject, () => act("reject", values(), refuse), "button.no");
  return el("section.card.stack", null, el("h2", null, reject ? T.decide : label),
    review.script ? [field("name", "input", T.max_name),
      el("div.two", null, field("description_fr", "textarea", T.max_description, { rows: 2 }),
        field("description_en", "textarea", T.max_description, { rows: 2 })),
      el("p.soft", null, T.description_note)] : [],
    reject ? field("comment", "textarea", T.max_text, { rows: 2 }) : null,
    review.blocks.length ? el("div.box.warn", null, el("strong", null, T.blocked),
      el("ul", null, review.blocks.map((block) => el("li", null, block)))) : null,
    el("div.row", null, approve, reject ? refuse : null));
}
