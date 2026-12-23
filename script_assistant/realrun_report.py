"""Present a real run in plain words: what to confirm, the result, and the Undo.

It uses what was read in Resolve and the recorded calls, never the script's messages.
"""

from .preview import Preview
from .preview_report import _reasons, subclips_view
from .preview_text import FAILED as PREVIEW_FAILED
from .realrun_text import FAILED, TEXT
from .testrun_report import PROJECT, TIME, _limited, _rest_line
from .testrun_text import TEXT as TEST_TEXT


def _place(run, language):
    return [[label, value] for label, value in (
        (PROJECT[language], run.project), ("Timeline", run.timeline),
        (TEXT[language]["bin"], run.bin_name), (TIME[language], run.at)) if value]


def confirm_view(run, language):
    """What the person must read before the real run. The skipped clips come first."""
    return {"title": TEXT[language]["confirm_title"], "place": _place(run, language),
            "subclips": subclips_view(Preview(**run.preview), language), "digest": run.digest}


def view(run, language):
    """The result as plain values. tone: good, warn or danger."""
    text = TEXT[language]
    tone, title = _verdict(run, text)
    result = run.result
    preview = Preview(**run.preview) if run.preview else None
    done = {clip["number"] for clip in run.clips}
    # Without any change, the skipped clips are only useful if there was something to confirm.
    shown = preview and (run.changed or run.digest)
    return {
        "tone": tone, "title": title, "place": _place(run, language),
        "reasons": _why(run, language), "facts": _facts(run, text),
        "subclips": subclips_view(preview, language, done) if shown and run.changed else None,
        "problems_title": text["problems_title"],
        "problems": _limited([text["problem"][entry["problem"]].format(**entry)
                              for entry in _wrong(run)], text),
        "rest_title": text["rest_title"],
        "rest": _limited(_rest(result["rest"], result["names"], language), text) if result else [],
        "notes": [text["usage"].format(count=len(result["rest"]["usage"]))]
        if result and result["rest"]["usage"] else [],
        "said_title": text["said"],
        "said": [line for said in run.said for line in said.splitlines() or [""]],
        "small": text["limits"] if run.changed else "",
    }


def report(run, language):
    """The same as text, for the live test in the Terminal."""
    data = view(run, language)
    lines = [f"=== {data['title']} ===", *(f"{name}: {value}" for name, value in data["place"])]
    lines += [f"!! {reason}" for reason in data["reasons"]]
    lines += [("[ok] " if fact["ok"] else "[??] " if fact["ok"] is None else "[NO] ") + fact["text"]
              for fact in data["facts"]]
    subclips = data["subclips"] or {"skipped_title": "", "skipped": [], "title": "", "clips": []}
    for title, entries in (
            (subclips["skipped_title"], [f"{entry['name']} ({entry['place']}): {entry['why']}"
                                         for entry in subclips["skipped"]]),
            (subclips["title"], [" · ".join(filter(None, entry.values()))
                                 for entry in subclips["clips"]]),
            (data["problems_title"], data["problems"]), (data["rest_title"], data["rest"]),
            ("", data["notes"])):
        if entries:
            lines.extend(["", title, *(f"  - {entry}" for entry in entries)])
    return "\n".join([*lines, "", data["small"]])


def _wrong(run):
    return [entry for entry in run.result["made"]
            if entry["problem"] not in ("", "unknown")] if run.result else []


def _verdict(run, text):
    counts = {"done": len(run.clips), "total": sum(
        bool(change.get("subclips")) for change in (run.preview or {}).get("changes", ()))}
    if not run.changed:
        return "warn", text["cancelled_before" if run.cancelled else "not_started"]
    if run.result is None:
        return "danger", text["unknown"]
    if run.result["rest"]["changes"]:
        return "danger", text["bad"]
    if _wrong(run):
        return "danger", text["wrong"]
    if run.cancelled:
        return "warn", text["cancelled"].format(**counts)
    if not run.finished or run.exit or run.crash or run.stop or run.failed \
            or run.result["missing"]:
        return "warn", text["stopped"].format(**counts)
    if not run.back or any(entry["problem"] for entry in run.result["made"]):
        return "warn", text["doubt"]
    return "good", text["ok"]


def _facts(run, text):
    """What was confirmed or not: [{"ok": True, False or None, "text"}]"""
    result = run.result
    if not run.changed or result is None:
        return []
    wrong = len(_wrong(run))
    unknown = sum(entry["problem"] == "unknown" for entry in result["made"])
    changes = result["rest"]["changes"]
    facts = [{"ok": True, "text": text["added"].format(count=len(run.clips), bin=run.bin_name)}
             if run.clips else {"ok": None, "text": text["nothing_added"]}]
    if wrong:
        facts.append({"ok": False, "text": text["made_wrong"].format(count=wrong)})
    if unknown:
        facts.append({"ok": None, "text": text["made_unknown"].format(count=unknown)})
    if run.clips and not wrong and not unknown:
        facts.append({"ok": True, "text": text["made_ok"]})
    facts.append({"ok": not changes, "text": text["rest_changed" if changes else "rest_same"]
                  .format(count=len(changes) or result["rest"]["count"])})
    facts.append({"ok": bool(run.back), "text": text["back" if run.back else "back_failed"]})
    return facts


def _why(run, language):
    """Why it did not start, or stopped, in plain words."""
    text = TEXT[language]
    found = []
    if run.blocked:
        found.append(text["blocked"])
        found += [text["blocked_line"].format(
            line=entry["line"], name=entry["name"], why=text["why"][entry["why"]])
            for entry in run.blocked]
    if run.failed == "preview":
        found += [text["preview_incomplete"], *_reasons(Preview(**run.preview), language)]
    elif run.failed == "script_stopped":
        found.append(text["exit"].format(**run.preview["exit"]))
    elif run.failed not in ("", "blocked"):
        reason = FAILED[language].get(run.failed) or PREVIEW_FAILED[language].get(run.failed)
        found.append((reason or run.failed) + (f" ({run.detail})" if run.detail else ""))
        found += [text["line"].format(line=refusal["line"]) + refusal["reason"][language]
                  for refusal in run.refusals]
    elif run.detail:  # the comparison failed, not the script
        found.append(FAILED[language].get(run.detail, run.detail))
    if run.timed_out:
        found.append(text["timed_out"].format(phase=text["phase"].get(run.timed_out, "")))
    if run.stop:
        found.append(text["stop"][run.stop["code"]].format(**run.stop["values"]))
    for key in ("crash", "exit"):
        if getattr(run, key):
            found.append(text[key].format(**getattr(run, key)))
    return found


def _rest(found, names, language):
    lines = []
    for change in found["changes"]:
        if change["read"] == "place":
            name = names.get(change["id"], {}).get("name") or change["id"]
            lines.append(TEXT[language]["place"].format(clip=name))
        else:
            lines.append(_rest_line(change, names, TEST_TEXT[language], language))
    return lines


# --- Undo ---------------------------------------------------------------------------------


def question_view(question, language):
    """What prevents the Undo, or must be accepted first: (title, lines)."""
    text = TEXT[language]
    if question["status"] == "used":
        return text["used"].format(count=len(question["clips"])), _limited([
            text["used_line"].format(
                name=entry["name"],
                timelines=", ".join(entry["timelines"]) or text["used_unknown"])
            for entry in question["clips"]], text)
    return text["edited"], _limited(
        [_rest_line(change, question["names"], TEST_TEXT[language], language)
         for change in question["changes"]], text)


def after_undo(undone, language):
    """What was checked after an Undo: [{"ok", "text"}], and the other changes."""
    text = TEXT[language]
    changes = undone["rest"]["changes"]
    facts = [{"ok": not changes, "text": text["undone_changed"].format(count=len(changes))
              if changes else text["undone_same"]}]
    if undone["kept"]:
        facts.append({"ok": None, "text": text["undone_kept"]})
    return facts, _limited(_rest(undone["rest"], undone["names"], language), text)
