"use strict";
// Test runs on a copy of the timeline: what the three pages share.
// start(values, control) comes from the page. Everything else is about one test, by its number.

let reminder = null; // the script whose reminder is open, kept when the page is drawn again
let deleting = null; // the test whose deletion must be confirmed

const testBusy = (data) => Boolean(data && (data.tests || []).some((test) => test.busy));

async function testAction(test, action, values, control) {
  control.disabled = true;
  clearBeside();
  try {
    await call(`/api/tests/${test.id}/${action}`, values);
    deleting = null;
    refresh();
  } catch (error) {
    control.disabled = false;
    alertBeside(control, error.message);
  }
}

/** Everything about the tests of one script. redraw() draws the page again. */
function testsCard(tests, script, start, redraw) {
  const [last, ...older] = tests;
  const busy = tests.some((test) => test.busy);
  return el("section.card.stack", null,
    el("div.row", null, el("h2", null, T.test_title),
      start && !busy && reminder !== script ? button(last ? T.test_again : T.test_start, () => {
        reminder = script;
        redraw();
      }, "button.end") : null),
    el("p.soft", null, T.test_note),
    start && !busy && reminder === script ? remind(start, redraw) : null,
    last ? testBox(last, redraw, !busy && start) : null,
    older.length ? el("details", null, el("summary", null, `${T.test_older} (${older.length})`),
      el("div.stack", null, older.map((test) => testBox(test, redraw)))) : null);
}

/** Before each test: save the project, and the copy stays in it. */
function remind(start, redraw) {
  const go = button(T.test_go, async () => {
    if (await start({ reminded: true }, go) !== false) reminder = null;
  }, "button.main");
  return el("div.box.warn.stack.tight", null, el("strong", null, T.test_remind),
    el("ul", null, el("li", null, T.test_remind_save), el("li", null, T.test_remind_copy),
      el("li", null, T.test_remind_hands)),
    el("div.row", null, go, button(T.test_not_now, () => { reminder = null; redraw(); })));
}

/** start: only for the newest test, if this script can be tested now. */
function testBox(test, redraw, start) {
  if (test.busy) {
    const cancel = button(test.cancelling ? T.test_cancelling : T.cancel,
      () => testAction(test, "cancel", {}, cancel), "button.end");
    cancel.disabled = test.cancelling;
    return el("div.stack.tight", { role: "status" }, el("div.row", null,
      el("p.working", null, `${test.progress} · ${test.seconds} ${T.seconds}`),
      test.can_cancel ? cancel : null),
    test.note ? el("p.box.info", null, test.note) : null);
  }
  const recover = test.recover && button(T.test_recover,
    () => testAction(test, "recover", {}, recover), "button.main");
  return el("div.stack", null,
    el("p.soft", null, `${test.by} · ${test.time}`),
    test.error ? el("p.box.warn", null, test.error) : null,
    test.low_memory ? lowMemory(test, start) : null,
    test.recover ? el("div.box.danger.stack.tight", null, el("strong", null, test.recover.title),
      el("p", null, test.recover.text), el("div.row", null, needsResolve(recover))) : null,
    test.result && !test.recover ? testResult(test.result) : null,
    test.copy ? copyBox(test, redraw) : null);
}

/** The test did not start: continue anyway, as a new test, or stop. */
function lowMemory(test, start) {
  const go = start && button(T.test_low_go,
    () => start({ reminded: true, low_memory: true }, go), "button.main");
  const stop = button(T.test_low_stop, () => testAction(test, "cancel", {}, stop));
  return el("div.box.warn.stack.tight", null, el("strong", null, test.low_memory.title),
    el("p", null, test.low_memory.text), start ? el("div.row", null, go, stop) : null);
}

/** Facts that were confirmed or not. */
function factList(facts) {
  const mark = { true: "✓", false: "✗", null: "?" };
  return facts.length ? el("ul.facts", null, facts.map((fact) =>
    el("li", null, `${mark[fact.ok]} ${fact.text}`))) : null;
}

function testResult(data) {
  const list = (title, lines) => lines.length ? el("div", null, el("h3", null, title),
    el("ul.lines", null, lines.map((line) => el("li", null, line)))) : null;
  return el("div.stack", null,
    el(`div.box.${data.tone}`, null, el("strong", null, data.title),
      data.reasons.map((reason) => el("p", null, reason)),
      factList(data.facts)),
    el("dl.place", null, data.place.map(([name, value]) =>
      el("div", null, el("dt", null, name + COLON), el("dd", null, value)))),
    list(data.rest_title, data.rest),
    data.notes.map((note) => el("p.box.warn", null, note)),
    list(data.missing_title, data.missing),
    list(data.extra_title, data.extra),
    data.copy_title ? (data.copy_changes.length ? list(data.copy_title, data.copy_changes)
      : el("p", null, data.copy_none)) : null,
    list(data.linked_title, data.linked),
    data.changes_title ? el("details", { open: !data.copy_title }, el("summary", null,
      data.changes_title), el("div.stack", null, data.changes.map(change))) : null,
    data.usage ? el("details", null, el("summary", null, data.usage.text),
      el("ul", null, data.usage.clips.map((clip) => el("li", null, clip)))) : null,
    data.said.length ? el("section.said", null, el("h3", null, data.said_title),
      el("pre", null, data.said.join("\n"))) : null,
    data.small ? el("p.soft", null, data.small) : null);
}

/** Keep the copy, or delete it after a confirmation. If it was edited, that is asked too. */
function copyBox(test, redraw) {
  const { copy } = test;
  const values = { confirm: true, digest: copy.digest };
  const yes = button(copy.question ? T.copy_delete_edited : T.copy_delete_yes,
    () => testAction(test, "delete", values, yes), "button.no");
  const keep = button(T.copy_keep, () => testAction(test, "keep", {}, keep));
  const ask = button(T.copy_delete, () => { deleting = test.id; redraw(); }, "button.no");
  const sure = deleting === test.id || copy.question;
  return el("div.box.info.stack.tight", null, el("strong", null, copy.name),
    el("p", null, copy.text), factList(copy.checks),
    copy.problem ? el("p.box.danger", null, copy.problem) : null,
    copy.question ? el("div.box.danger", null, el("strong", null, copy.question),
      copy.edits.length ? el("ul", null, copy.edits.map((line) => el("li", null, line))) : null)
      : null,
    copy.there && sure && !copy.question ? el("p", null, el("strong", null, T.copy_sure)) : null,
    copy.there ? el("div.row", null, copy.can_keep || copy.question ? keep : null,
      needsResolve(sure ? yes : ask),
      sure && !copy.question ? button(T.test_not_now, () => { deleting = null; redraw(); }) : null)
      : null);
}
