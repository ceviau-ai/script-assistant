"use strict";
// The approved scripts, on the Script Assistant page with postflow: search, preview, run, undo.
// app.js loads and draws them together with the requests.

const HASH = /^#script-(\d+)$/;
const approved = {
  open: Number((location.hash.match(HASH) || [])[1]) || null,
  query: "",
  shown: null,

  async load() {
    const [list, data] = await Promise.all([
      call(`/api/approved?q=${encodeURIComponent(this.query)}`),
      this.open ? call(`/api/approved/${this.open}`) : null]);
    return { list, data };
  },

  busy(data) { return Boolean(data && (data.run.busy || realBusy(data))); },

  receive({ list, data }) {
    this.drawList(list);
    const same = JSON.stringify(data) === JSON.stringify(this.shown);
    this.shown = data;
    if (this.open && !same) this.draw();
  },

  select(id) {
    selected = null; // no request is open
    shown = null;
    editing = false;
    this.open = id;
    this.shown = null;
    history.replaceState(null, "", `#script-${id}`);
    alertUser("");
    $("main").replaceChildren();
    refresh();
  },

  drawList(list) {
    const last = JSON.stringify([list, this.open, this.query]);
    if ($("approved").dataset.last === last) return;
    $("approved").dataset.last = last;
    if (!$("search")) { // it stays in place, so that what is typed is not lost
      const input = el("input", { type: "search", maxLength: T.max_name,
        placeholder: T.search_hint });
      input.setAttribute("aria-label", T.search);
      const find = (text) => { this.query = text; refresh(); };
      input.addEventListener("search", () => { if (!input.value) find(""); });
      $("approved").replaceChildren(el("h2", null, T.approved_title),
        el("form", { id: "search", onsubmit: (event) => {
          event.preventDefault();
          find(input.value.trim());
        } }, el("div.row.search", null, input, el("button", null, T.search))),
        el("div", { id: "found" }));
    }
    const items = list.items.map((entry) => {
      const item = el("button.item", { type: "button", onclick: () => this.select(entry.id) },
        el("span.text", null, el("strong", null, entry.name)),
        el("span.soft.clamp", null, entry.description));
      if (entry.id === this.open) item.setAttribute("aria-current", "true");
      return el("li", null, item);
    });
    $("found").replaceChildren(...[
      this.query && !list.by_meaning && !T.demo ? el("p.soft", null, T.search_words) : null,
      items.length ? el("ul", null, items)
        : el("p.soft", null, this.query ? T.nothing_found : T.library_empty)].filter(Boolean));
  },

  async act(name, control) {
    control.disabled = true;
    clearBeside();
    try {
      await call(`/api/approved/${this.open}/${name}`, { script: this.shown.script });
      refresh();
    } catch (error) {
      control.disabled = false;
      alertBeside(control, error.message);
    }
  },

  draw() {
    const data = this.shown;
    const preview = button(T.preview_here, () => this.act("try", preview), "button.main");
    preview.disabled = this.busy(data);
    const cancel = button(T.cancel, () => this.act("cancel", cancel), "button.end");
    const facts = [[T.approved_by, data.approver], [T.date, data.time]];
    $("main").replaceChildren(...[
      el("section.card.stack", null,
        el("div.row", null, el("h2", null, data.name),
          el("span.soft.end", null, `${T.version_number} ${data.number}`)),
        el("p.quote", null, data.description),
        el("dl.place", null, [...facts, ...data.values].map(([name, value]) =>
          el("div", null, el("dt", null, name + COLON), el("dd", null, value)))),
        el("p.soft", null, T.approved_note), el("div.row", null, needsResolve(preview))),
      data.run.busy ? el("section.card.row", { role: "status" },
        el("p.working", null, data.run.progress), cancel)
        : data.run.problem ? el("p.box.warn", null, data.run.problem) : null,
      data.preview ? el("div.stack", null, previewCard(data.preview,
        { text: `${data.name}\n${data.description}`, asked: T.should_do }), said(data.preview))
        : null,
      data.can_run || data.reals.length ? realCard(data.reals, data.can_run && data.station && !this.busy(data)
        ? (control) => this.act("run", control) : null, () => this.draw())
        : el("p.box.info", null, T.approved_no_run),
    ].filter(Boolean));
  },
};
