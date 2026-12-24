"use strict";
// Real runs, in the library only: the preview to confirm, the progress, the result and the undo.

let undoing = null; // the run whose undo must be confirmed, kept when the page is drawn again
let savedFor = null; // the run whose "I saved" box is checked

const realBusy = (data) => Boolean(data && (data.reals || []).some((run) => run.busy));

async function realAction(run, action, values, control) {
  control.disabled = true;
  clearBeside();
  try {
    await call(`/api/real/${run.id}/${action}`, values);
    undoing = null;
    refresh();
  } catch (error) {
    control.disabled = false;
    alertBeside(control, error.message);
  }
}

/** start(control) asks for the preview to confirm, or is null if this script cannot be run. */
function realCard(runs, start, redraw) {
  const [last, ...older] = runs;
  const open = last && (last.busy || last.confirm);
  const go = start && !open && button(last ? T.real_again : T.real_start, () => start(go),
    "button.end");
  return el("section.card.stack", null,
    el("div.row", null, el("h2", null, T.real_title), go || null),
    el("p.soft", null, T.real_note),
    last ? realBox(last, redraw) : null,
    older.length ? el("details", null, el("summary", null, `${T.real_older} (${older.length})`),
      el("div.stack", null, older.map((run) => realBox(run, redraw)))) : null);
}

function realBox(run, redraw) {
  if (run.busy) {
    const cancel = button(run.cancelling ? T.real_cancelling : T.cancel,
      () => realAction(run, "cancel", {}, cancel), "button.end");
    cancel.disabled = run.cancelling;
    return el("div.row", { role: "status" },
      el("p.working", null, `${run.progress} · ${run.seconds} ${T.seconds}`),
      run.can_cancel ? cancel : null);
  }
  const recover = run.recover && button(T.real_recover,
    () => realAction(run, "recover", {}, recover), "button.main");
  return el("div.stack", null,
    el("p.soft", null, `${run.by} · ${run.time}`),
    run.error ? el("p.box.warn", null, run.error) : null,
    run.recover ? el("div.box.danger.stack.tight", null, el("strong", null, run.recover.title),
      el("p", null, run.recover.text), el("div.row", null, needsResolve(recover))) : null,
    run.confirm ? confirmBox(run) : null,
    run.result ? realResult(run.result) : null,
    run.undo ? undoBox(run, redraw) : null);
}

/** What is skipped, what is made, then the reminder and the two buttons. */
function confirmBox(run) {
  const { confirm } = run;
  const stop = button(T.real_stop, () => realAction(run, "cancel", {}, stop));
  const go = button(T.real_go, () => realAction(run, "confirm",
    { confirm: true, saved: true, digest: confirm.digest }, go), "button.main");
  const saved = el("input", { type: "checkbox", checked: savedFor === run.id, onchange: () => {
    savedFor = saved.checked ? run.id : null;
    go.disabled = !saved.checked;
  } });
  go.disabled = !saved.checked;
  return el("div.stack", null, el("h3", null, confirm.title), placeList(confirm.place),
    confirm.low_memory ? el("p.box.warn", null, confirm.low_memory) : null,
    subclipsBox(confirm.subclips),
    confirm.mine ? el("div.box.warn.stack.tight", null,
      el("ul", null, el("li", null, T.real_save), el("li", null, T.real_hands)),
      el("label.check", null, saved, T.real_saved)) : null,
    el("div.row", null, confirm.mine ? needsResolve(go) : null, stop));
}

const placeList = (place) => el("dl.place", null, place.map(([name, value]) =>
  el("div", null, el("dt", null, name + COLON), el("dd", null, value))));

function realResult(data) {
  const list = (title, lines) => lines.length ? el("div", null, el("h3", null, title),
    el("ul.lines", null, lines.map((line) => el("li", null, line)))) : null;
  return el("div.stack", null,
    el(`div.box.${data.tone}`, null, el("strong", null, data.title),
      data.reasons.map((reason) => el("p", null, reason)), factList(data.facts)),
    placeList(data.place),
    list(data.problems_title, data.problems), list(data.rest_title, data.rest),
    data.subclips ? subclipsBox(data.subclips) : null,
    data.notes.map((note) => el("p.soft", null, note)),
    data.said.length ? el("details", null, el("summary", null, data.said_title),
      el("pre", null, data.said.join("\n"))) : null,
    data.small ? el("p.soft", null, data.small) : null);
}

/** Remove what this run added, after a confirmation. If it was edited, that is asked too. */
function undoBox(run, redraw) {
  const { undo } = run;
  const edited = Boolean(undo.digest);
  const yes = button(edited ? T.undo_edited : T.undo_yes,
    () => realAction(run, "undo", { confirm: true, digest: undo.digest }, yes), "button.no");
  const ask = button(T.undo, () => { undoing = run.id; redraw(); }, "button.no");
  const sure = undoing === run.id;
  return el("div.box.info.stack.tight", null,
    el("p", null, undo.text), factList(undo.facts),
    undo.rest.length ? el("div.box.danger", null, el("strong", null, undo.rest_title),
      el("ul", null, undo.rest.map((line) => el("li", null, line)))) : null,
    undo.problem ? el("p.box.danger", null, undo.problem) : null,
    undo.question ? el("div.box.danger", null, el("strong", null, undo.question),
      el("ul", null, undo.lines.map((line) => el("li", null, line)))) : null,
    undo.there && sure && !edited ? el("p", null, el("strong", null,
      T.undo_sure.replace("{count}", undo.count))) : null,
    undo.there ? el("div.row", null, needsResolve(sure || edited ? yes : ask),
      sure && !edited ? button(T.test_not_now, () => { undoing = null; redraw(); }) : null) : null);
}
