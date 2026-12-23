"""Present a preview as text. It uses the recorded calls, never the script's messages."""

import re
import textwrap

from .checker_rules import ADDS_MEDIA
from .preview_rules import danger
from .preview_sentences import TRACKS, listed_objects, sentence
from .preview_text import (
    CURRENT, DANGER, FAILED, OBJECTS, STOPPED, SUBCLIPS, TEXT, UNCERTAIN,
)

OUTSIDE_SHOWN = 5  # positions listed
SHOWN = 20  # objects listed for one change; highlighted changes always list all of them
WIDTH = 96


def make_report(preview, index, language, everything=False):
    text = TEXT[language]
    lines = [f"=== {text['title']} ===", ""]
    if preview.sent_changes:
        lines[0] = f"!!! {text['sent_change']} !!!"
    lines += _header(preview, text)
    if preview.incomplete:
        lines += ["", "!" * WIDTH, f"!!  {text['incomplete']}"]
        lines += [part for reason in _reasons(preview, language)
                  for part in _wrap(reason, "!!  - ", "!!    ")]
        lines += ["!" * WIDTH]
    lines += _subclip_lines(subclips_view(preview, language))
    for title, reasons in ((text["outside"], _outside(preview, language)),
                           (text["alone"], _alone(preview, language))):
        if reasons:
            lines += ["", *_wrap(title, "!!! ")]
            lines += [part for reason in reasons for part in _wrap(reason, "!!! - ", "!!!   ")]
    lines += ["", text["request"], *_wrap(preview.request, "  ")]
    if preview.failed or preview.refusals:
        return "\n".join(lines)

    lines += ["", _title(preview, text)]
    if not preview.changes:
        lines += _wrap(text["nothing_so_far" if preview.incomplete else "nothing"], "  ")
    for group in _groups(preview.changes, index, language):
        lines += _show_group(group, preview, index, language, everything)
    if preview.changes:
        lines += ["", *_wrap(text["assumed"], "  ")]
    if preview.exit:
        lines += ["", *_wrap(text["exit"].format(**preview.exit), "  ")]
    if preview.said:
        lines += ["", text["says"], *(f"  | {line}" for said in preview.said
                                      for line in said.splitlines() or [""])]
    ended = preview.finished or preview.stop
    lines += ["", text["sent" if ended else "sent_at_least"].format(
        reads=preview.reads, changes=preview.sent_changes)]
    return "\n".join(lines)


def _wrap(text, first, other=None):
    return textwrap.wrap(str(text), WIDTH, initial_indent=first,
                         subsequent_indent=first if other is None else other) or [first]


def _header(preview, text):
    place = ""
    if preview.timeline is not None:
        place = "  (" + text["place"].format(**preview.place) + ")"
    rows = ((text["project"], preview.project or text["none"]),
            (text["timeline"], (preview.timeline or text["none"]) + place),
            (text["time"], preview.at))
    return [f"{name + ':':<10} {value}" for name, value in rows] + [text["valid"]]


def _reasons(preview, language):
    text = TEXT[language]

    def at(event, reason):
        return (text["line"].format(line=event["line"]) + ": " if event["line"] else "") + reason

    def fill(template, values):
        values = dict(values)
        if "what" in values:
            values["what"] = CURRENT[language].get(values["what"], values["what"])
        return template.format(**values)

    if preview.refusals:
        yield text["refused"]
        for refusal in preview.refusals:
            yield f"{text['line'].format(line=refusal.line)}: {refusal.reason[language]}"
    if preview.failed:
        yield FAILED[language][preview.failed] + (f" ({preview.detail})" if preview.detail else "")
    if preview.timed_out:
        yield text["timed_out"].format(limit=preview.limit)
    if preview.stop:
        stop = preview.stop
        yield at(stop, fill(STOPPED[language][stop["code"]], stop["values"]))
    if preview.crash:
        yield at(preview.crash, text["crash"].format(text=preview.crash["text"]))
    for event in preview.uncertain:
        yield at(event, fill(UNCERTAIN[language][event["code"]], event["values"]))


def _title(preview, text):
    if not preview.changes:
        return text["would"]
    key = "so_far" if preview.incomplete else "count"
    return text["titled"].format(would=text["would"],
                                 count=text[key].format(count=len(preview.changes)))


# --- Changes ---------------------------------------------------------------------------


def _groups(changes, index, language):
    """The same call on several objects is shown once, with the list of objects."""
    groups = {}
    for change in changes:
        if change["name"] in ADDS_MEDIA:  # one subclip each: hundreds of lines would hide the rest
            groups.setdefault(change["name"], []).append(change)
            continue
        key = (change["owner"], change["name"], str(change["args"]), str(change.get("into")),
               change.get("already"), change.get("playhead"), str(change.get("hidden")))
        groups.setdefault(key, []).append(change)
    return groups.values()


def describe(group, preview, index, language):
    """What is known about one group of changes. The page and the report both use it."""
    text = TEXT[language]
    first = group[0]
    signature = _signature(index, first["owner"], first["name"])
    names = [arg["name"] for arg in signature["args"]] if signature else []
    shown = []
    for position, arg in enumerate(first["args"]):
        name = names[position] + " = " if position < len(names) else ""
        shown.append(name + _value(arg, language))
    where = sorted({change["line"] for change in group})
    description = signature["description"] if signature else ""
    into = ""
    if "into" in first:
        into = (f"{text['into']}: {_label(first['into'], language)}" if first["into"]
                else text["into_unknown"])
    if first.get("subclips"):
        made = [subclip for change in group for subclip in change["subclips"]]
        return {
            "sentence": SUBCLIPS[language]["sentence"].format(count=len(made)),
            "danger": "", "call": f"{first['owner']}.{first['name']}({', '.join(shown)})"
                                  + (" ..." if len(group) > 1 else ""),
            "lines": text["lines"].format(lines=", ".join(map(str, where))),
            "times": text["times"].format(count=len(group)) if len(group) > 1 else "",
            "description": re.split(r"(?<=\.)\s", description)[0] if description else "",
            "on": [], "into": into, "notes": [],
            "objects": [" · ".join((entry["name"], entry["times"], entry["frames"])) for entry in
                        (_subclip(subclip, SUBCLIPS[language]) for subclip in made)]}
    return {
        "sentence": sentence(group, names, language),
        "danger": danger(first["name"], [_plain(arg) for arg in first["args"]]),
        "call": f"{first['owner']}.{first['name']}({', '.join(shown)})",
        "lines": text["lines"].format(lines=", ".join(map(str, where))),
        "times": text["times"].format(count=len(group)) if len(group) > 1 else "",
        "description": re.split(r"(?<=\.)\s", description)[0] if description else "",
        "on": [_label(change["object"], language) for change in group],
        "objects": [_label(label, language) for label in listed_objects(group)],
        "into": into,
        "notes": list(_notes(group, signature, preview, index, language)),
    }


def view(preview, index, language):
    """The preview as plain values for the page. Same content as make_report()."""
    text = TEXT[language]
    place = text["place"].format(**preview.place) if preview.timeline is not None else ""
    ran = not (preview.failed or preview.refusals)
    changes = [describe(group, preview, index, language)
               for group in _groups(preview.changes, index, language)] if ran else []
    for change in changes:
        change["danger"] = DANGER[language][change["danger"]] if change["danger"] else ""
        change["on"] = [label for label in change["on"] if label]
    return {
        "title": text["title"],
        "serious": text["sent_change"] if preview.sent_changes else "",
        "place": [[text["project"], preview.project or text["none"]],
                  [text["timeline"], preview.timeline or text["none"]],
                  [text["time"], preview.at]],
        "timeline_detail": place,
        "valid": text["valid"],
        "subclips": subclips_view(preview, language) if ran else None,
        "warning": text["incomplete"] if preview.incomplete else "",
        "reasons": list(_reasons(preview, language)),
        "outside_title": text["outside"], "outside": _outside(preview, language),
        "alone_title": text["alone"], "alone": _alone(preview, language),
        "summary": _title(preview, text) if ran else "",
        "nothing": "" if preview.changes or not ran else
                   text["nothing_so_far" if preview.incomplete else "nothing"],
        "changes": changes,
        "assumed": text["assumed"] if preview.changes else "",
        "exit": text["exit"].format(**preview.exit) if preview.exit else "",
        "said": [line for said in preview.said for line in said.splitlines() or [""]],
        "sent": text["sent" if preview.finished or preview.stop else "sent_at_least"].format(
            reads=preview.reads, changes=preview.sent_changes),
    }


def _show_group(group, preview, index, language, everything):
    text = TEXT[language]
    change = describe(group, preview, index, language)
    why = change["danger"]
    mark = f">>> {DANGER[language][why]}: " if why else "- "
    details = ", ".join(part for part in (change["times"], change["lines"]) if part)
    lines = ["", *_wrap(f"{mark}{change['call']}  [{details}]", "  ", "      ")]
    if change["description"]:
        lines += _wrap(change["description"], "      ")

    limit = len(group) if everything or why else SHOWN
    for label in change["on"][:limit]:
        if label:
            lines += _wrap(f"{text['on']}: {label}", "      ", "        ")
    if len(group) > limit:
        lines.append("      " + text["more"].format(count=len(group) - limit))
    if change["into"]:
        lines += _wrap(change["into"], "      ")
    for note in change["notes"]:
        lines += _wrap(note, "      ")
    return lines


def _signature(index, owner, name):
    for function in index["functions"]:
        if (function["object"], function["name"]) == (owner, name):
            return function["signatures"][0]
    return None


def _plain(arg):
    return arg.get("value") if "value" in arg else arg


def _value(arg, language):
    text = TEXT[language]
    if "object" in arg:
        return _label(arg["object"], language)
    if "unknown" in arg:
        return text["unknown"].format(what=arg["unknown"])
    if "list" in arg:
        return "[" + ", ".join(_value(item, language) for item in arg["list"]) + "]"
    if "dict" in arg:
        return "{" + ", ".join(f"{key}: {_value(item, language)}" for key, item in arg["dict"]) + "}"
    value = arg["value"]
    return text["quote"].format(value) if isinstance(value, str) else str(value)


def _label(label, language):
    """For example: clip in the timeline "Shot 1", video track 2, starts at frame 86400"""
    text = TEXT[language]
    kind = OBJECTS[language].get(label["type"])
    if kind is None:
        return "" if label["type"] in ("Resolve", "ProjectManager", "Gallery", "MediaStorage") \
            else label["type"]
    parts = [kind]
    if label["new"]:
        parts = [f"{kind} ({text['new']})"]
    if "name" in label:
        name = label["name"]
        parts[0] += " " + (text["quote"].format(name) if name else f"({text['unnamed']})")
    if "of" in label:
        parent = _label(label["of"], language)
        parts[0] += f" {text['of']} {parent}" if parent else ""
    if label.get("track"):
        parts.append(_track(label, language))
    if label.get("start") is not None:
        timecode = _clock(label["start"], label.get("clock"))
        parts.append(text["start" if timecode else "start_frame"].format(
            start=_number(label["start"]), timecode=timecode))
    if label.get("bin"):
        parts.append(text["in_bin"].format(bin=label["bin"]))
    return ", ".join(parts)


def _track(label, language):
    kind, number = label["track"]
    return TEXT[language]["track"].format(type=TRACKS[language].get(kind, kind), number=number)


def _number(value):
    return int(value) if isinstance(value, float) and value.is_integer() else value


# --- Positions in the timeline ----------------------------------------------------------


def _clock(frame, about):
    """The timecode of an absolute frame of a timeline, or "" if it cannot be calculated."""
    rate = _rate(about["rate"]) if about else 0
    if not rate or not _is_number(frame) or frame < 0:
        return ""
    return _timecode(int(frame), rate, about["start"] or "")


def _rate(text):
    match = re.match(r"\d+(\.\d+)?", text or "")
    return float(match[0]) if match else 0


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _placed(change):
    """Where a change puts something: {"frame": absolute, "side": "", before or after, "unsure"}.

    The frame at the end of a timeline is the first one after its last image. A clip can be
    added exactly there; a marker there would be outside.
    """
    bounds = change.get("bounds")
    if not bounds or not _is_number(bounds["first"]) or not _is_number(bounds["end"]):
        return []
    first, end, name = bounds["first"], bounds["end"], change["name"]
    marker = name == "AddMarker"
    if marker and change["owner"] != "Timeline":
        return []  # its frame counts from the clip, not from the timeline
    found = []
    for frame, length in _frames_given(change):
        frame += first if marker else 0
        side = "before" if frame < first else ""
        if name not in ("SetStart", "SetEnd") and end is not None and (
                frame > end or marker and frame == end):
            side = "after"
        found.append({"frame": frame, "side": "" if bounds["changed"] and side == "after" else side,
                      "unsure": bounds["changed"] and side == "after"})
        if name == "AppendToTimeline" and end is not None:  # the next clips can follow this one
            end = max(end, frame + length) if length is not None else None
    return found


def _frames_given(change):
    """(frame, length or None) of each thing that the arguments place."""
    name, args = change["name"], change["args"]
    if name in ("AddMarker", "SetStart", "SetEnd"):
        values = [(_plain(args[0]), None)] if args else []
    elif name == "AppendToTimeline":
        values = []
        for item in args[0].get("list", ()) if args else ():
            info = {key: _plain(value) for key, value in item.get("dict", ())}
            start, end = info.get("startFrame"), info.get("endFrame")
            known = _is_number(start) and _is_number(end)
            values.append((info.get("recordFrame"), end - start + 1 if known else None))
    else:
        position = args[1 if name == "MoveItems" else 0] if len(args) > (name == "MoveItems") else {}
        values = [(_plain(value), None) for key, value in position.get("dict", ())
                  if key == "startFrame"]
    return [(frame, length) for frame, length in values if _is_number(frame)]


def _outside(preview, language):
    """What would land before the start or after the end of its timeline, in plain words."""
    if preview.failed or preview.refusals:
        return []
    text = TEXT[language]
    found = []
    for change in preview.changes:
        for place in _placed(change):
            if place["side"]:
                bounds = change["bounds"]
                found.append(text[f"outside_{place['side']}"].format(
                    line=change["line"],
                    what=text["marker" if change["name"] == "AddMarker" else "clip"],
                    timecode=_clock(place["frame"], bounds) or f"frame {_number(place['frame'])}",
                    first=_clock(bounds["first"], bounds) or f"frame {bounds['first']}",
                    last=_clock(max(bounds["first"], bounds["end"] - 1), bounds)
                    or f"frame {bounds['end'] - 1}"))
    return _first_ones(found, text)


def _first_ones(found, text):
    found = list(dict.fromkeys(found))
    more = len(found) - OUTSIDE_SHOWN
    return found[:OUTSIDE_SHOWN] + ([text["outside_more"].format(count=more)] if more > 0 else [])


def _alone(preview, language):
    """The clips that would stay after the clip linked to them is deleted, in plain words."""
    text = TEXT[language]
    deleted = {number for change in preview.changes for number in change.get("deletes", ())}
    found = []
    for change in preview.changes:
        for clip, other in change.get("linked", ()):
            if other.get("id") in deleted or not clip.get("track") or not other.get("track"):
                continue
            places = {}
            for key, label in (("", clip), ("other_", other)):
                places[key + "track"] = _track(label, language)
                places[key + "start"] = _clock(label["start"], label.get("clock")) \
                    or f"frame {_number(label['start'])}"
            found.append(text["alone_line"].format(
                line=change["line"], **places,
                deleted=text["alone_deleted"].get(clip["track"][0], "« {} »").format(clip["name"]),
                stays=text["alone_stays"].get(other["track"][0], other["name"])))
    return _first_ones(found, text)


def _position_notes(change, text):
    given = [frame for frame, _ in _frames_given(change)]
    for frame in given[:OUTSIDE_SHOWN]:
        timecode = _clock(frame, change["bounds"])
        if timecode:
            yield text["clip_position"].format(timecode=timecode, frame=_number(frame))
    if len(given) > OUTSIDE_SHOWN:
        yield text["more_positions"].format(count=len(given) - OUTSIDE_SHOWN)


# --- Notes -----------------------------------------------------------------------------


def _notes(group, signature, preview, index, language):
    text = TEXT[language]
    first = group[0]
    if first["owner"] == "MediaPoolItem":
        yield text["bin_clip"]
    for name, value in _undocumented(first, signature, index):
        yield text["undocumented"].format(name=name, value=value)
    if first.get("already"):
        yield text["already"]
    if first["name"] == "AddMarker" and first["args"]:
        if first["owner"] == "Timeline":
            yield from _marker_notes(first, preview, text)
        else:
            yield text["clip_marker"]
    elif first.get("bounds"):
        yield from _position_notes(first, text)
    if any(found["unsure"] for found in _placed(first)):
        yield text["end_changed"]


def _undocumented(change, signature, index):
    """Values that the documentation lists, but not like this. Only the real values are read."""
    if signature is None:
        return
    types = index["types"]
    for arg, given in zip(signature["args"], change["args"]):
        if change["name"] == "SetClipProperty" and arg["name"] == "propertyName":
            known = re.findall(r"'([^']+)':", types.get("ClipProperties", {}).get("definition", ""))
            if known and _plain(given) not in known:
                yield arg["name"], _plain(given)
            continue
        found = [types[word] for word in re.findall(r"\w+", arg["type"]) if word in types]
        if len(found) != 1:
            continue
        if "dict" in given and found[0]["fields"]:
            known = {field["name"] for field in found[0]["fields"]}
            for key, _ in given["dict"]:
                if key not in known:
                    yield arg["name"], key
        elif found[0]["definition"].startswith("Literal[") and "value" in given:
            known = re.findall(r"'([^']*)'", found[0]["definition"] + arg["type"])
            if given["value"] is not None and given["value"] not in known:
                yield arg["name"], given["value"]


def _marker_notes(change, preview, text):
    """Where a timeline marker would be. Its frame counts from the start of the timeline."""
    frame = _plain(change["args"][0])
    playhead = change.get("playhead")
    start = preview.place.get("start") or ""
    rate = _rate(preview.place.get("rate"))
    first, now = _frames(start, rate), _frames(playhead or "", rate)
    if type(frame) is not int or first is None or now is None:
        yield text["no_distance"]
        return
    yield text["position"].format(frame=frame, timecode=_timecode(first + frame, rate, start))
    count = first + frame - now
    key = "at_playhead" if not count else "before_playhead" if count < 0 else "after_playhead"
    yield text[key].format(count=abs(count), seconds=abs(count) / rate, playhead=playhead)


# --- Subclips --------------------------------------------------------------------------


def timecodes(subclip):
    """(first, last) source timecode and the number of frames. "" if it cannot be calculated."""
    rate, tc = _rate(subclip["rate"]), subclip["tc"]
    zero = _frames(tc, rate)
    if type(subclip["start"]) is not int or type(subclip["end"]) is not int:
        return "", "", None
    count = subclip["end"] - subclip["start"] + 1
    if zero is None:
        return "", "", count
    return (_timecode(zero + subclip["start"], rate, tc),
            _timecode(zero + subclip["end"], rate, tc), count)


def _subclip(subclip, text):
    """Its name is not enough: several can have the same one."""
    first, last, count = timecodes(subclip)
    return {"name": subclip["name"] or "?",
            "times": text["times"].format(first=first, last=last) if first else text["no_times"],
            "frames": text["frames"].format(count="?" if count is None else count), "note": ""}


def subclips_view(preview, language, done=None):
    """What a script that makes subclips leaves out, then what it makes. None for other scripts.

    done: after a real run, the numbers of the changes that were really made.
    """
    made = [(number, subclip) for number, change in enumerate(preview.changes)
            for subclip in change.get("subclips", ())]
    if not made and not preview.coverage:
        return None
    text, found = SUBCLIPS[language], preview.coverage
    past = "" if done is None else "_done"
    clips = []
    for position, (number, subclip) in enumerate(made):
        if done is not None and number not in done:
            continue
        clips.append(_subclip(subclip, text))
        if found and position in found["sound_only"]:
            clips[-1]["note"] = text["picture" + past]
    result = {"range": "", "skipped_title": "", "skipped": [], "all": "", "warning": "",
              "title": text["title" + past].format(count=len(clips)), "clips": clips}
    if not found:
        return {**result, "warning": text["not_checked"]}
    result["range"] = text["range"].format(
        first=_clock(found["first"], found["clock"]),
        last=_clock(found["after"] - 1, found["clock"]))
    for entry in found["skipped"]:
        place = [_track({"track": track}, language) for track in entry["tracks"]]
        result["skipped"].append({
            "name": entry["name"] or TEXT[language]["unnamed"],
            "place": ", ".join([*place, _clock(entry["start"], found["clock"])]),
            "why": text["why"][entry["why"]]
            + (f" ({entry['detail']})" if entry["detail"] else "")})
    if found["skipped"]:
        result["skipped_title"] = text["skipped" + past].format(count=len(found["skipped"]))
    elif found["clips"] and len(clips) == len(made):  # not after a run that was stopped
        result["all"] = text["none_skipped"].format(count=found["clips"])
    return result


def _subclip_lines(data):
    if data is None:
        return []
    lines = [""]
    if data["skipped"]:
        lines += _wrap(data["skipped_title"], "!!! ")
        for entry in data["skipped"]:
            lines += _wrap(f"{entry['name']} ({entry['place']}): {entry['why']}", "!!! - ", "!!!   ")
    lines += [line for part in (data["warning"], data["all"], data["range"]) if part
              for line in _wrap(part, "  ")]
    lines += _wrap(data["title"], "  ")
    for clip in data["clips"]:
        lines += _wrap(" · ".join(filter(None, (
            clip["name"], clip["times"], clip["frames"], clip["note"]))), "  - ", "    ")
    return lines


def _dropped(timecode, rate):
    """Frame numbers skipped each minute, except every tenth, in drop frame timecode."""
    return round(rate / 15) if ";" in timecode else 0


def _frames(timecode, rate):
    match = re.fullmatch(r"(\d+):(\d+):(\d+)[:;](\d+)", timecode)
    if not match or not rate:
        return None
    hours, minutes, seconds, frames = map(int, match.groups())
    minutes += hours * 60
    skipped = _dropped(timecode, rate) * (minutes - minutes // 10)
    return (minutes * 60 + seconds) * round(rate) + frames - skipped


def _timecode(count, rate, like):
    base, drop = round(rate), _dropped(like, rate)
    if drop:
        minute = base * 60 - drop
        tens, rest = divmod(count, minute * 10 + drop)
        count += drop * (9 * tens + max(0, (rest - drop) // minute))
    seconds, frames = divmod(count, base)
    return (f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"
            f"{';' if drop else ':'}{frames:02}")
