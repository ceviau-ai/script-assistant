"""Present a test run in plain words, for the pages and for the live test.

It uses what was read in Resolve and the recorded calls, never the script's messages.
"""

from types import SimpleNamespace

from .preview import Preview
from .preview_report import _clock, _groups, _number, _reasons, describe
from .preview_text import DANGER, FAILED as PREVIEW_FAILED
from .testrun_text import FAILED, FIELDS, TEXT

SHOWN = 40  # lines in one list


def view(run, index, language):
    """The result as plain values. tone: good, warn or danger."""
    text = TEXT[language]
    result = run.result
    tone, title = _verdict(run, text)
    copy = result and result["copy"]
    changes = [_change(group, run, index, language) for group in _by_state(run, index, language)]
    calls = (result or {}).get("calls") or {"missing": [], "extra": []}
    return {
        "tone": tone, "title": title,
        "place": [[label, value] for label, value in (
            (PROJECT[language], run.project), ("Timeline", run.timeline), (TIME[language], run.at))
            if value],
        "reasons": _why(run, language), "facts": _facts(run, text),
        "changes": changes,
        "changes_title": text["done_title"].format(count=sum(
            change["state"] == "done" for change in run.changes)) if run.changes
        else text["done_none"] if run.ran else "",
        "missing_title": text["missing_title"],
        "missing": _sentences(calls["missing"], run, index, language),
        "extra_title": text["extra_title"],
        "extra": _sentences(calls["extra"], run, index, language),
        "notes": _notes(run, text, language),
        "copy_title": text["copy_title"] if copy else "",
        "copy_changes": _limited(_copy_changes(run, text, language), text) if copy else [],
        "copy_none": text["copy_none"] if copy else "",
        "linked_title": text["linked_title"],
        "linked": _limited(_linked(run, text), text) if copy else [],
        "rest_title": text["rest_title"],
        "rest": _limited([_rest_line(change, result["names"], text, language)
                          for change in result["rest"]["changes"]], text) if result else [],
        "usage": _usage(result, text) if result else None,
        "said_title": text["said"],
        "said": [line for said in run.said for line in said.splitlines() or [""]],
        "small": f"{text['limits']} {text['not_saved']}" if run.duplicating else "",
    }


PROJECT = {"fr": "Projet", "en": "Project"}
TIME = {"fr": "Heure", "en": "Time"}


def report(run, index, language):
    """The same as text, for the live test in the Terminal."""
    data = view(run, index, language)
    lines = [f"=== {data['title']} ===", *(f"{name}: {value}" for name, value in data["place"])]
    lines += [f"!! {reason}" for reason in data["reasons"]]
    lines += [("[ok] " if fact["ok"] else "[??] " if fact["ok"] is None else "[NO] ") + fact["text"]
              for fact in data["facts"]]

    def section(title, entries):
        if entries:
            lines.extend(["", title, *(f"  - {entry}" for entry in entries)])

    section(data["changes_title"], [" ".join(filter(None, (
        change["state"], change["sentence"], *change["notes"], change["times"])))
        for change in data["changes"]])
    section(data["missing_title"], data["missing"])
    section(data["extra_title"], data["extra"])
    section(data["copy_title"], data["copy_changes"] or ([data["copy_none"]] if data["copy_none"]
                                                         else []))
    section(data["linked_title"], data["linked"])
    section(data["rest_title"], data["rest"])
    if data["usage"]:
        section(data["usage"]["text"], data["usage"]["clips"])
    section("", data["notes"])
    return "\n".join([*lines, "", data["small"]])


# --- The verdict ---------------------------------------------------------------------------


def _verdict(run, text):
    if not run.duplicating:
        return "warn", text["cancelled_before" if run.cancelled else "not_started"]
    if not run.back:
        return "danger", text["not_back"]
    if run.result and run.result["rest"]["changes"]:
        return "danger", text["bad"]
    if run.cancelled:
        return "warn", text["cancelled"]
    if not run.ran or run.failed:
        return "warn", text["not_run"]
    if not run.finished or run.exit or run.crash:
        return "warn", text["stopped"]
    good = run.result and run.result.get("matches") and not run.result["unseen"] and not run.moved
    return ("good", text["ok"]) if good else ("warn", text["doubt"])


def _facts(run, text):
    """What was confirmed or not: [{"ok": True, False or None, "text"}]"""
    if not run.duplicating:
        return []
    facts = [{"ok": bool(run.back), "text": text["back" if run.back else "back_failed"].format(
        timeline=run.timeline)}, *_playhead(run.playhead, text)]
    result = run.result
    if result is None:
        return [*facts, {"ok": None, "text": text["rest_unknown"]}]
    changes = result["rest"]["changes"]
    facts.append({"ok": not changes, "text": text["rest_changed" if changes else "rest_same"]
                  .format(count=len(changes) or result["rest"]["count"])})
    if "matches" in result:
        key = ("differs" if not result["matches"] else
               "matches" if run.preview["changes"] else "matches_nothing")
        facts.append({"ok": result["matches"], "text": text[key]})
    return facts


def _why(run, language):
    """Why it did not start, or stopped, in plain words."""
    text = TEXT[language]
    found = []

    def at(event):
        return text["line"].format(line=event["line"]) if event.get("line") else ""

    if run.blocked:
        found.append(text["blocked"])
        found += [text["blocked_line"].format(
            line=entry["line"], name=entry["name"], why=text["why"][entry["why"]])
            for entry in run.blocked]
    if run.failed == "preview":
        preview = Preview(**run.preview)
        found += [text["preview_incomplete"], *_reasons(preview, language)]
    elif run.failed not in ("", "blocked"):
        reason = FAILED[language].get(run.failed) or PREVIEW_FAILED[language].get(run.failed)
        found.append((reason or run.failed) + (f" ({run.detail})" if run.detail else ""))
        found += [text["line"].format(line=refusal["line"]) + refusal["reason"][language]
                  for refusal in run.refusals]
    elif run.detail:  # the way back failed, not the script
        found.append(FAILED[language].get(run.detail, run.detail))
    if run.timed_out:
        found.append(text["timed_out"].format(phase=text["phase"][run.timed_out]))
    if run.stop:
        found.append(at(run.stop) + text["stop"][run.stop["code"]].format(**run.stop["values"]))
    for key in ("crash", "exit"):
        event = getattr(run, key)
        if event:
            found.append(text[key].format(**event))
    if run.moved:
        found.append(text["moved"])
    return found


# --- The calls -----------------------------------------------------------------------------


def _like_preview(run):
    return SimpleNamespace(place=run.place)


def _by_state(run, index, language):
    for state in ("sent", "error", "refused", "done"):
        yield from _groups([change for change in run.changes if change["state"] == state],
                           index, language)


def _change(group, run, index, language):
    text = TEXT[language]
    first, state = group[0], group[0]["state"]
    change = describe(group, _like_preview(run), index, language)
    note = text["state_note"].get(state, "").format(text=first.get("text", ""))
    danger = change["danger"]
    return {**change, "state": text["state"][state],
            "danger": text["state"][state] or (DANGER[language][danger] if danger else ""),
            "on": [label for label in change["on"] if label],
            "notes": ([note] if note else []) + change["notes"]}


def _sentences(changes, run, index, language):
    return [describe(group, _like_preview(run), index, language)["sentence"]
            for group in _groups(changes, index, language)]


def _notes(run, text, language):
    result = run.result or {}
    notes = []
    if result.get("copy") and not result["open"]:
        notes.append(text["closed_only"])
    if (result.get("calls") or {}).get("other_order"):
        notes.append(text["other_order"])
    names = {run.changes[number]["name"] for number in result.get("unseen", ())}
    notes += [text["unseen"].format(name=name) for name in sorted(names)]
    if result.get("unexplained"):
        notes.append(text["unexplained"].format(reads=", ".join(
            FIELDS[language].get(name, name) for name in result["unexplained"])))
    return notes


# --- What was compared ------------------------------------------------------------------------


def _limited(lines, text):
    more = len(lines) - SHOWN
    return lines[:SHOWN] + ([text["more"].format(count=more)] if more > 0 else [])


def _copy_changes(run, text, language):
    copy = run.result["copy"]
    now = (run.copy_open or run.copy_after)["names"]
    names = {**now, **run.copy_before["names"]}
    about = names.get(run.copy_id)
    lines = [text["added"].format(clip=_clip(now[number], about, text))
             for number in copy["added"]]
    lines += [text["removed"].format(clip=_clip(names[number], about, text))
              for number in copy["removed"]]
    for change in copy["timeline"]:
        if change["read"].startswith("GetItemListInTrack") and (copy["added"] or copy["removed"]):
            continue  # already said, clip by clip
        if not any(value not in (None, "", []) for value in (change["old"], change["new"])):
            continue  # an empty value of a track that was added or deleted
        lines += _values(text["the_timeline"], change, about, text, language)
    for change in copy["clips"]:
        lines += _values(_first(_clip(names[change["id"]], about, text)), change, about, text,
                         language)
    return lines


def _playhead(moved, text):
    """What happened to the playhead of the original, if it is worth a line."""
    if not moved or moved["old"] == moved["new"] and not moved["moved"]:
        return []
    if moved["old"] == moved["new"]:
        return [{"ok": True, "text": text["playhead"]}]
    return [{"ok": moved["past"],
             "text": text["playhead_last" if moved["past"] else "playhead_lost"].format(**moved)}]


def after_deletion(run, language):
    """What was checked once the copy was deleted: [{"ok": True, False or None, "text"}]"""
    text, found = TEXT[language], run.deletion
    if not found:
        return []
    clips = run.result["rest"]["usage"] if run.result else []
    if found["usage"] is None:
        lines = [{"ok": None, "text": text["usage_unknown"]}]
    elif found["usage"]:
        lines = [{"ok": False, "text": text["usage_stuck"].format(clips=", ".join(
            text["usage_line"].format(clip=run.result["names"][change["id"]]["name"], **{
                key: change[key] for key in ("old", "new")}) for change in found["usage"]))}]
    else:
        lines = [{"ok": True, "text": text["usage_back"].format(count=len(clips))}] if clips else []
    if found["playhead"] is None:
        return [*lines, {"ok": None, "text": text["playhead_unknown"]}]
    return lines + _playhead(found["playhead"], text)


def edits(answer, run, language):
    """What was edited on the copy since the test, or [] if it is not known."""
    if not answer.get("changes"):
        return []
    shown = SimpleNamespace(
        result={"copy": answer["changes"]}, copy_id=run.copy_id,
        copy_before={"names": (run.copy_after or {"names": {}})["names"]},
        copy_open=None, copy_after={"names": answer["names"]})
    return _limited(_copy_changes(shown, TEXT[language], language), TEXT[language])


def _rest_line(change, names, text, language):
    entry = about = names.get(change["id"], {"type": "?", "name": None})
    if entry["type"] == "TimelineItem":
        about = names.get(entry["timeline"], {})
        what = _clip(entry, about, text)
        if about:
            what = text["in"].format(clip=what,
                                     timeline=text["a_timeline"].format(name=about["name"]))
    elif entry["type"] == "MediaPoolItem":
        what = text["bin_clip"].format(name=entry["name"], bin=entry["bin"])
    elif entry["type"] == "Timeline":
        what = text["a_timeline"].format(name=entry["name"])
    elif entry["type"] == "Folder":
        what = text["a_bin"].format(name=entry["name"])
    else:
        what = text["the_project"] if change["kind"] in ("project", "pool") else change["id"]
    if change["read"] == "exists":
        return text["added" if change["new"] else "removed"].format(clip=what)
    return "; ".join(_values(_first(what), change, about, text, language))


def _usage(result, text):
    usage = result["rest"]["usage"]
    if not usage:
        return None
    return {"text": text["usage"].format(count=len(usage)), "clips": _limited([
        text["usage_line"].format(clip=result["names"].get(entry["id"], {}).get("name"),
                                  old=entry["old"], new=entry["new"]) for entry in usage], text)}


def _values(what, change, about, text, language):
    """One line for each part of a value that changed."""
    name, *args = change["read"].split(" ")
    field = FIELDS[language].get(name, name)
    if len(args) == 2:
        field += f" ({text['track'].get(args[0], '{number}').format(number=args[1])})"
    elif args and args[0] in text["tracks"]:
        field += f" ({text['tracks'][args[0]]})"
    old, new = change["old"], change["new"]
    pairs = [("", old, new)]
    if isinstance(old, dict) and isinstance(new, dict):
        pairs = [(key, old.get(key), new.get(key)) for key in [*old, *(k for k in new if k not in old)]
                 if old.get(key) != new.get(key)]
    return [text["value"].format(
        what=what, field=f"{field} {_key(name, key, about, text)}".strip(),
        old=_shown(name, before, about, text), new=_shown(name, after, about, text))
        for key, before, after in pairs]


def _key(name, key, about, text):
    if name == "GetMarkers" and key:
        return f"frame {key}"
    return key


def _shown(name, value, about, text):
    if value is None or value == "" or value == [] or value == {}:
        return text["nothing"]
    if isinstance(value, bool):
        return text["yes" if value else "no"]
    if name in ("GetStart", "GetEnd", "GetStartFrame", "GetEndFrame"):
        return _clock(value, about if about and "rate" in about else None) or f"frame {_number(value)}"
    if name == "GetMarkers" and isinstance(value, dict):
        shown = text["marker"].format(color=value.get("color"), name=value.get("name"),
                                      duration=_number(value.get("duration")))
        return shown + "".join(text[key].format(value[part]) for key, part in (
            ("marker_note", "note"), ("marker_hidden", "customData")) if value.get(part))
    if name == "GetTrackTypeAndIndex" and isinstance(value, list) and len(value) == 2:
        return text["track"].get(value[0], "{number}").format(number=value[1])
    if name in ("GetLinkedItems", "GetItemListInTrack", "GetClipList", "GetSubFolderList") \
            and isinstance(value, list):
        return str(len(value))
    if isinstance(value, dict):
        return ", ".join(f"{key} = {item}" for key, item in value.items())
    if isinstance(value, list):
        return ", ".join(map(str, value))
    return str(_number(value))


def _clip(entry, about, text):
    track = text["track"].get(entry["track"][0], "{number}").format(number=entry["track"][1])
    time = _clock(entry["start"], about if about and "rate" in about else None) \
        or f"frame {_number(entry['start'])}"
    return text["clip"].format(name=entry["name"] or text["unnamed"], track=track, time=time)


def _first(words):
    return words[:1].upper() + words[1:]


# --- Linked clips ------------------------------------------------------------------------------


def _linked(run, text):
    """What happened to the linked clip of each clip that moved, was trimmed or was deleted."""
    names, about = run.copy_before["names"], run.copy_before["names"].get(run.copy_id)
    pairs = run.result["linked"]
    apart = [pair for pair in pairs if pair["apart"]]
    together = [pair for pair in pairs if not pair["apart"]]
    detailed = apart + together[:max(0, 10 - len(apart))]
    lines = []
    for pair in detailed:
        line = text["linked"].format(
            clip=_first(_clip(names[pair["clip"]], about, text)),
            did=_did(pair["did"], pair["moves"], text),
            linked=_clip(names[pair["linked"]], about, text),
            linked_did=_did(pair["linked_did"], pair["linked_moves"], text))
        if pair["apart"]:
            one_deleted = "deleted" in (pair["did"], pair["linked_did"])
            line += " " + text["linked_deleted_apart" if one_deleted else "linked_apart"]
        lines.append(line)
    if len(pairs) > len(detailed):
        lines.append(text["linked_together"].format(count=len(pairs) - len(detailed)))
    return lines


def _did(did, moves, text):
    if moves is None or did == "same":
        return text["did"][did].replace(" ({moves})", "")
    start, end = (f"{'+' if move > 0 else ''}{_number(move)}" for move in moves)
    if did == "trimmed":
        shown = text["ends"].format(start=start, end=end)
    else:
        shown = text["frames"].format(count=start) if start != "0" else text["track_only"]
    return text["did"][did].format(moves=shown)
