"use strict";
// The library of approved scripts. One can be tested on a copy, or run for real if it only adds.

const isTd = ROOT.dataset.role === "td";
let query = "";
let withdrawn = false;
const sources = {}; // the code already asked for, by script

function drawLibraryList(list) {
  const last = JSON.stringify([list, selected, query, withdrawn]);
  if ($("list").dataset.last === last) return;
  $("list").dataset.last = last;
  const items = list.items.map((entry) => {
    const item = el("button.item", { type: "button", onclick: () => select(entry.id) },
      el("span.text", null, el("strong", null, entry.name)),
      el("span.soft.clamp", null, entry.description),
      entry.withdrawn ? el("span.soft.flag", null, `⚑ ${T.withdrawn_short}`) : null,
      entry.draft ? el("span.soft.flag", null, `⚑ ${T.draft_short}`) : null);
    if (entry.id === selected) item.setAttribute("aria-current", "true");
    return el("li", null, item);
  });
  let form = $("search");
  if (!form) { // it stays in place, so that what is typed is not lost
    const input = el("input", { type: "search", maxLength: T.max_name, placeholder: T.search_hint });
    input.setAttribute("aria-label", T.search);
    const find = (text) => { query = text; refresh(); };
    input.addEventListener("search", () => { if (!input.value) find(""); });
    form = el("form.stack.tight", { id: "search", onsubmit: (event) => {
      event.preventDefault();
      find(input.value.trim());
    } }, el("div.row.search", null, input, el("button", null, T.search)),
    isTd ? el("label.check", null, el("input", { type: "checkbox", onchange: (event) => {
      withdrawn = event.target.checked;
      refresh();
    } }), T.show_withdrawn) : null);
    $("list").replaceChildren(form, el("div", { id: "found" }));
  }
  $("found").replaceChildren(...[
    query && !list.by_meaning && !T.demo ? el("p.soft", null, T.search_words) : null,
    items.length ? el("ul", null, items)
      : el("p.soft", null, query ? T.nothing_found : T.library_empty)].filter(Boolean));
}

const loadLibrary = () =>
  call(`/api/library?q=${encodeURIComponent(query)}&withdrawn=${withdrawn ? 1 : 0}`);

/** Show or hide the code of one version. For a TD, the server records that it was opened. */
function versionCode(script) {
  const open = `open_${script}`; // stays open when the page is drawn again
  const block = el("pre", { hidden: !typed[open] }, typed[open] ? sources[script] : "");
  const toggle = button(block.hidden ? T.show_code : T.hide_code, async () => {
    try {
      sources[script] ??= (await call(`/api/library/${selected}/code`, { script })).code;
    } catch (error) {
      alertUser(error.message);
      return;
    }
    block.textContent = sources[script];
    block.hidden = !block.hidden;
    typed[open] = !block.hidden;
    toggle.textContent = block.hidden ? T.show_code : T.hide_code;
    if (isTd && !block.hidden) refresh();
  });
  return [toggle, block];
}

const facts = (data) => el("dl.place", null, [
  [T.author, data.author], [T.edited_label, data.edited_by], [T.approved_by, data.approver],
  [T.date, data.time], [T.resolve_version, data.resolve_version],
].filter(([, value]) => value).map(([name, value]) =>
  el("div", null, el("dt", null, name + COLON), el("dd", null, value))));

function drawItem() {
  const data = shown;
  if (!data) {
    $("main").replaceChildren(...(selected ? [] : [el("p.soft", null, T.choose_script)]));
    return;
  }
  const { review } = data;
  const [toggle, block] = versionCode(data.script);
  const reviewing = review && (review.edited || data.withdrawn || editing);
  const preview = button(T.preview_here, () => act("try", { script: data.script }, preview),
    "button.main");
  preview.disabled = data.run.busy;
  $("main").replaceChildren(...[
    data.withdrawn ? el("div.box.warn.stack", null, el("strong", null, data.withdrawn),
      el("p", null, T.restore_note)) : null,
    el("section.card.stack", null,
      el("div.row", null, el("h2", null, data.name),
        el("span.soft.end", null, `${T.version_number} ${data.number}`)),
      el("p.quote", null, data.description), facts(data), valuesCard(data.values),
      el("p.soft", null, T.library_note),
      el("div.row", null, data.withdrawn ? null : [needsResolve(preview), toggle],
        review && !reviewing ? button(T.edit, startEdit) : null,
        review && !data.withdrawn ? withdrawButton() : null),
      data.withdrawn ? null : block),
    data.withdrawn ? null : working(data.run, data.script),
    data.preview && !data.withdrawn ? el("div.stack", null,
      previewCard(data.preview, { text: `${data.name}\n${data.description}`,
        asked: T.should_do }), said(data.preview)) : null,
    data.can_run || data.reals.length ? realCard(data.reals, data.can_run && data.station && !isBusy(data)
      ? (control) => act("run", { script: data.script }, control) : null, () => page.draw()) : null,
    reviewTests(data, !data.station ? null : reviewing && review.edited && data.can_test_edit ? review.script
      : data.withdrawn ? null : data.script),
    ...(reviewing ? reviewParts(data, review) : []),
    el("section.card.stack", null, el("h2", null, T.versions),
      data.versions.map((version) => {
        const [show, code] = versionCode(version.script);
        return el("div.version.stack.tight", null,
          el("div.row", null, el("strong", null, `${T.version_number} ${version.number}`
            + `${version.current ? ` (${T.current_version})` : ""} · ${version.name}`),
          el("span.end", null, show)),
          el("p.soft", null, version.description), facts(version), code);
      })),
  ].filter(Boolean));
}

function reviewParts(data, review) {
  return [
    el("div.box.info", null, el("h2", null, data.withdrawn && !review.edited ? T.restore
      : T.new_version), data.withdrawn ? null : el("p", null, T.new_version_note)),
    working(review.run, review.script),
    ...reviewPreviews(review, data.name, T.should_do, "", false),
    checksCard(review), reviewCode(review, false),
    approval(review, review.library, review.edited ? T.approve_version : T.restore, false),
  ];
}

async function startEdit(event) {
  const { review } = shown;
  if (!review.opened && !await act("open", { script: review.script }, event.currentTarget)) return;
  editing = true;
  page.draw();
}

function withdrawButton() {
  const yes = button(T.withdraw_yes, () => act("withdraw", {}, yes), "button.no");
  const sure = el("span.row", { hidden: true }, T.withdraw_sure, yes);
  const ask = button(T.withdraw, () => { sure.hidden = !sure.hidden; });
  return [ask, sure];
}

start({ base: "/api/library", loadList: loadLibrary, drawList: drawLibraryList, draw: drawItem });
