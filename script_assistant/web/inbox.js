"use strict";
// The TD inbox. The server decides what a TD can do: this page only shows it.

let tab = "to_review";

function drawInboxList(list) {
  const entries = list[tab];
  const choose = (name, label) => {
    const control = button(`${label} (${list[name].length})`, () => { tab = name; drawInboxList(list); });
    control.setAttribute("aria-pressed", String(tab === name));
    return control;
  };
  const items = entries.map((entry) => {
    const item = el("button.item", { type: "button", onclick: () => select(entry.id) },
      el("span.text", null, entry.text),
      el("span.soft", null, `${entry.from} · ${entry.time}`),
      entry.place ? el("span.soft", null, entry.place) : null,
      entry.label ? el("span.soft", null, el("strong", null, entry.label)) : null,
      entry.flags.map((flag) => el("span.soft.flag", null, `⚑ ${flag}`)));
    if (entry.id === selected) item.setAttribute("aria-current", "true");
    return el("li", null, item);
  });
  const last = JSON.stringify([list, tab, selected]);
  if ($("list").dataset.last === last) return;
  $("list").dataset.last = last;
  $("list").replaceChildren(
    el("div.row.tabs", null, choose("to_review", T.to_review), choose("decided", T.decided_tab)),
    items.length ? el("ul", null, items)
      : el("p.soft", null, tab === "decided" ? T.decided_empty : T.inbox_empty));
}

function drawRequest() {
  const data = shown;
  if (!data) {
    $("main").replaceChildren(...(selected ? [] : [el("p.soft", null, T.choose_request)]));
    return;
  }
  const locked = Boolean(data.decision);
  const clip = data.clip ? T[`clip_${data.clip}`] : "";
  $("main").replaceChildren(...[
    data.decision ? decided(data.decision) : null,
    el("section.card.stack", null,
      el("h2", null, T.the_request), el("p.quote.big", null, data.text),
      el("p.soft", null, `${T.from} ${data.from} · ${data.time}`),
      clip ? el("p.soft", null, `${T.clip_answer}${COLON} ${clip.toLowerCase()}`) : null,
      data.comment ? el("p.quote", null, el("strong", null, `${T.assistant_comment}${COLON} `),
        data.comment) : null,
      data.matches ? el(data.matches === "yes" ? "p" : "p.box.warn", null, el("strong", null,
        `${data.matches === "yes" ? "" : "⚑ "}${T.assistant_answer}${COLON} ${T.match[data.matches]}`))
        : null,
      data.without_script ? el("p.box.warn", null, el("strong", null, `⚑ ${T.no_script_title}`))
        : null,
      data.without_preview ? el("p.box.warn", null, el("strong", null, `⚑ ${T.no_preview_sent}`))
        : null),
    working(data.run, data.script),
    ...reviewPreviews(data, data.text, T.was_asked, data.words_only, locked),
    checksCard(data), reviewCode(data, locked), reviewTests(data, locked || !data.can_test ? null : data.script),
    locked ? null : approval(data, data.library, T.approve, true),
  ].filter(Boolean));
}

start({ base: "/api/inbox", loadList: () => call("/api/inbox"), drawList: drawInboxList,
  draw: drawRequest });
