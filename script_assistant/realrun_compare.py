"""Compare what was read before and after a real run. Nothing here talks to Resolve."""

import hashlib
import json

from .preview_report import _frames, _rate, timecodes
from .testrun_compare import values_changed


def compare_added(before, after, bin_id, clips):
    """What changed besides the new bin and its subclips: {"changes", "usage", "count"}.

    One new bin in the list of one other bin is expected, and so are its clips. Everything else is
    a change. For an Undo, the two snapshots are given in the other order.
    """
    ours = {bin_id, *clips}
    first, second = before["names"].keys(), after["names"].keys()
    changes, usage = [], []
    for number in sorted(((first ^ second) - ours) | (ours - {None} - second) | (ours & first)):
        changes.append({"kind": "object", "id": number, "read": "exists", "old": number in first,
                        "new": number in second})
    inside = after["values"].get(f"bin|{bin_id}|GetClipList")
    for number in sorted(set(clips) & second):
        if number not in (inside or ()):
            changes.append({"kind": "object", "id": number, "read": "place", "old": None,
                            "new": None})
    for key, old, new in values_changed(before, after):
        kind, number, name = key.split("|", 2)
        if number in first ^ second:
            continue
        if kind == "bin" and name == "GetSubFolderList" and isinstance(old, list) \
                and isinstance(new, list) and bin_id in new \
                and sorted(old) == sorted(item for item in new if item != bin_id):
            continue
        if name == "GetCurrentFolder" and new == bin_id:
            continue  # RealRun.back says it
        if kind == "clip" and name == "GetClipProperty" and isinstance(old, dict) \
                and isinstance(new, dict) and old.get("Usage") != new.get("Usage"):
            usage.append({"id": number, "old": old.get("Usage"), "new": new.get("Usage")})
            if {**old, "Usage": None} == {**new, "Usage": None}:
                continue
        changes.append({"kind": kind, "id": number, "read": name, "old": old, "new": new})
    return {"changes": changes, "usage": usage, "count": len(before["values"])}


def compare_undone(before, after, bin_id, clips, kept):
    """What changed besides the removal: {"rest": as compare_added(), "left": [unique IDs]}.

    kept: the bin stays, because someone put something else in it.
    """
    there = [number for number in clips if number in before["names"]]
    left = [number for number in there if number in after["names"]]
    if not kept and bin_id in after["names"]:
        left.append(bin_id)
    gone = [number for number in there if number not in left]
    found = compare_added(after, before, bin_id, gone)
    if bin_id in after["names"] or bin_id not in before["names"]:
        def list_of(snapshot):
            return snapshot["values"].get(f"bin|{bin_id}|GetClipList") or []
        same = sorted(list_of(after)) == sorted(set(list_of(before)) - set(gone))
        found["changes"] = [
            change for change in found["changes"]
            if not (change["id"] == bin_id and (
                change["read"] == "exists" or change["read"] == "GetClipList" and same))]
    # The two were given in the other order
    found["changes"] = [{**change, "old": change["new"], "new": change["old"]}
                        for change in found["changes"]]
    found["usage"] = [{**change, "old": change["new"], "new": change["old"]}
                      for change in found["usage"]]
    return {"rest": found, "left": left}


def find_unsure(run, rest):
    """Find what a call added if the run was stopped before the answer of Resolve was saved.

    Only what was not there before, and is what a confirmed call asked for.
    """
    new = {number for number in rest["names"] if number not in run.before["names"]}
    if run.bin_id is None:
        change = run.changes[0]
        wanted, parent = change["args"][1].get("value"), change["args"][0]["object"].get("id")
        inside = rest["values"].get(f"bin|{parent}|GetSubFolderList") or []
        found = [number for number in new if number in inside
                 and rest["names"][number]["name"] == wanted]
        if change["state"] not in ("sent", "error") or len(found) != 1:
            return
        run.bin_id = found[0]
    ours = {clip["id"] for clip in run.clips}
    left = [number for number in rest["values"].get(f"bin|{run.bin_id}|GetClipList") or []
            if number in new - ours]
    known = {clip["number"] for clip in run.clips}  # "done" too: stopped before it was described
    numbers = [change["number"] for change in run.changes
               if change["state"] != "refused" and change["number"] not in known]
    if not run.finished:  # the last calls may not have been saved, if the program was stopped
        numbers += range(len(run.changes), len(run.preview["changes"]))
    for number in numbers:
        change = run.preview["changes"][number]
        if not change.get("subclips"):
            continue
        clip = _made_by(change["subclips"][0], left, rest)
        if clip is None:
            break
        left.remove(clip)
        run.clips.append(described(clip, number, rest["names"][clip]["name"],
                                   rest["values"][f"clip|{clip}|GetClipProperty"]))
        while len(run.changes) <= number:
            run.changes.append({**run.preview["changes"][len(run.changes)], "state": "done",
                                "number": len(run.changes), "text": ""})


def _made_by(subclip, left, rest):
    """The clip that has this file, and if possible this timecode."""
    same = []
    for number in left:
        found = rest["values"].get(f"clip|{number}|GetClipProperty")
        if isinstance(found, dict) and found.get("File Path") == subclip["path"]:
            same.append((found.get("Start TC") != timecodes(subclip)[0], number))
    return min(same, key=lambda entry: entry[0])[1] if same else None


def described(number, change, name, found):
    """One subclip as Resolve describes it. change: the number of the call that made it."""
    return {"id": number, "number": change, "name": name,
            **{key: str(found.get(field) or "") for key, field in (
                ("path", "File Path"), ("tc", "Start TC"), ("frames", "Frames"),
                ("duration", "Duration"), ("rate", "FPS"))}}


# --- What Resolve made, against the preview ---------------------------------------------------


def check_made(changes, clips):
    """[{"number", "problem": "", "tc", "frames" or "path", "wanted", "found"}], one per clip."""
    found = []
    for clip in clips:
        wanted = changes[clip["number"]]["subclips"][0]
        first, _, count = timecodes(wanted)
        problem = {}
        length = _length(clip)
        if clip["path"] != wanted["path"]:
            problem = {"problem": "path", "wanted": wanted["path"], "found": clip["path"]}
        elif first and clip["tc"] != first:
            problem = {"problem": "tc", "wanted": first, "found": clip["tc"]}
        elif length is not None and length != count:
            problem = {"problem": "frames", "wanted": count, "found": length}
        elif not first or length is None:
            problem = {"problem": "unknown", "wanted": "", "found": ""}
        found.append({"id": clip["id"], "number": clip["number"], "name": clip["name"],
                      "problem": "", **problem})
    return found


def _length(clip):
    if clip["frames"].isdigit():
        return int(clip["frames"])
    return _frames(clip["duration"], _rate(clip["rate"]))


# --- Before an Undo ---------------------------------------------------------------------------


def uses(snapshot, clips):
    """[{"id", "name", "timelines"}] of the subclips that are in a timeline, or seem to be."""
    found = {}
    for key, value in snapshot["values"].items():
        kind, number, name = key.split("|", 2)
        if kind == "item" and name == "GetMediaPoolItem" and value in clips:
            timeline = snapshot["names"][snapshot["names"][number]["timeline"]]["name"]
            found.setdefault(value, set()).add(timeline)
        if kind == "clip" and name == "GetClipProperty" and number in clips:
            count = value.get("Usage") if isinstance(value, dict) else None
            if str(count or "0") != "0":  # also inside a compound clip, which cannot be read
                found.setdefault(number, set())
    return [{"id": number, "name": snapshot["names"][number]["name"], "timelines": sorted(names)}
            for number, names in sorted(found.items())]


def own_values(snapshot, bin_id, clips):
    """What a person could have edited since the run, on the bin and its subclips."""
    kept = {}
    for key, value in snapshot["values"].items():
        kind, number, name = key.split("|", 2)
        if number == bin_id or number in clips:
            if name == "GetClipProperty" and isinstance(value, dict):
                value = {field: item for field, item in value.items() if field != "Usage"}
            kept[key] = value
    return kept


def edited(before, now):
    """([{"id", "read", "old", "new"}], digest). A subclip that is not there any more is no edit."""
    gone = {key.split("|")[1] for key in before} - {key.split("|")[1] for key in now}
    changes = []
    for key, old, new in values_changed({"values": before}, {"values": now}):
        kind, number, name = key.split("|", 2)
        if number in gone:
            continue
        if name == "GetClipList":
            old = [item for item in old or [] if item not in gone]
            if sorted(old) == sorted(new or []):
                continue
        changes.append({"kind": kind, "id": number, "read": name, "old": old, "new": new})
    text = json.dumps(now, sort_keys=True)
    return changes, hashlib.sha256(text.encode("utf-8")).hexdigest()
