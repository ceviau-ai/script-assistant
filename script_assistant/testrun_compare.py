"""Compare what was read before and after a test run. Nothing here talks to Resolve."""

import hashlib
import json

# What a clip of the timeline can lose, or how it can move
PLACE = ("GetStart", "GetEnd", "GetTrackTypeAndIndex")
SHIFT = 0.001  # frames: Resolve gives positions as decimal numbers


def timeline_ids(snapshot):
    return {number for number, entry in snapshot["names"].items() if entry["type"] == "Timeline"}


def digest(snapshot):
    text = json.dumps(snapshot["values"], sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def clips_by_place(snapshot, timeline_id):
    """{"GetItemListInTrack video 1": [unique IDs]}"""
    start = f"timeline|{timeline_id}|GetItemListInTrack"
    return {key.split("|", 2)[2]: value for key, value in snapshot["values"].items()
            if key.startswith(start) and isinstance(value, list)}


def same_clips(before, original_id, copy, copy_id):
    """{clip of the copy: clip of the original}, or None if the copy is not the same."""
    first, second = clips_by_place(before, original_id), clips_by_place(copy, copy_id)
    if first.keys() != second.keys():
        return None
    pairs = {}
    for place, originals in first.items():
        if len(originals) != len(second[place]):
            return None
        for old, new in zip(originals, second[place]):
            if any(before["values"].get(f"item|{old}|{name}")
                   != copy["values"].get(f"item|{new}|{name}") for name in ("GetStart", "GetEnd")):
                return None
            pairs[new] = old
    return pairs


def values_changed(before, after):
    """[(key, before, after)] with None for what is missing."""
    first, second = before["values"], after["values"]
    return [(key, first.get(key), second.get(key)) for key in sorted(first.keys() | second.keys())
            if first.get(key) != second.get(key) or (key in first) != (key in second)]


# --- Outside the copy -----------------------------------------------------------------


def higher_usage(old, new):
    """The clips whose usage count did not go back: [{"id", "old", "new"}]

    A lower count only means that the clip was removed somewhere since. A clip that was deleted
    since has no count.
    """
    found = []
    for number, count in old.items():
        try:
            if number in new and int(new[number]) > int(count):
                found.append({"id": number, "old": count, "new": new[number]})
        except (TypeError, ValueError):
            found.append({"id": number, "old": count, "new": new[number]})
    return found


def compare_rest(before, after, copy_id, entry_id, playhead=None):
    """What changed outside the copy: {"changes": [...], "usage": [...], "read": count}.

    The copy itself is expected: one more timeline, and one more item in a bin. The usage count
    of the clips that it uses can change too. It is reported apart, never hidden. playhead is what
    put_playhead() returned: from after the last image to the last image is normal.
    """
    clock = (playhead["old"], playhead["new"]) if playhead and playhead["past"] else None
    changes, usage = [], []
    first, second = before["names"].keys(), after["names"].keys()
    for number in sorted((first ^ second) - {copy_id, entry_id}):  # one line for each, not more
        changes.append({"kind": "object", "id": number, "read": "exists", "old": number in first,
                        "new": number in second})
    for key, old, new in values_changed(before, after):
        kind, number, name = key.split("|", 2)
        if number in first ^ second:
            continue
        if name == "GetCurrentTimecode" and (old, new) == clock:
            continue
        if name == "GetTimelineCount" and copy_id and _numbers(old, new) and new == old + 1:
            continue
        if name == "GetClipList" and entry_id and isinstance(old, list) and isinstance(new, list) \
                and sorted(old) == sorted(item for item in new if item != entry_id):
            continue
        if kind == "clip" and name == "GetClipProperty" and isinstance(old, dict) \
                and isinstance(new, dict) and old.get("Usage") != new.get("Usage"):
            usage.append({"id": number, "old": old.get("Usage"), "new": new.get("Usage")})
            old = {**old, "Usage": None}
            new = {**new, "Usage": None}
            if old == new:
                continue
        changes.append({"kind": kind, "id": number, "read": name, "old": old, "new": new})
    return {"changes": changes, "usage": usage, "count": len(before["values"])}


def _numbers(*values):
    return all(type(value) is int for value in values)


# --- On the copy ------------------------------------------------------------------------


def compare_copy(before, after, copy_id):
    """What changed on the copy: clips added, removed or changed, and values of the timeline."""
    clips = [{number for number, entry in snapshot["names"].items()
              if entry["type"] == "TimelineItem"} for snapshot in (before, after)]
    result = {"added": sorted(clips[1] - clips[0], key=lambda n: _order(after, n)),
              "removed": sorted(clips[0] - clips[1], key=lambda n: _order(before, n)),
              "clips": [], "timeline": []}
    for key, old, new in values_changed(before, after):
        kind, number, name = key.split("|", 2)
        if kind == "item" and number in clips[0] & clips[1]:
            result["clips"].append({"id": number, "read": name, "old": old, "new": new})
        elif kind == "timeline":
            result["timeline"].append({"id": number, "read": name, "old": old, "new": new})
    result["clips"].sort(key=lambda change: _order(before, change["id"]))
    return result


def _order(snapshot, number):
    entry = snapshot["names"][number]
    start = entry["start"] if isinstance(entry["start"], (int, float)) else 0
    return entry["track"][0] != "video", entry["track"], start


def reads_changed(copy):
    """The names of the reads that show a change, as in Candidate.effects."""
    found = {change["read"].split(" ")[0] for change in copy["clips"] + copy["timeline"]}
    return found | ({"items"} if copy["added"] or copy["removed"] else set())


def linked_clips(before, after):
    """What happened to the clips linked to those that moved, were trimmed or were deleted.

    One entry for each pair: {"clip", "linked", "did", "linked_did", "apart"}. did and linked_did
    are "deleted", "moved", "trimmed" or "same". apart: they are not in step any more.
    """
    fates = {number: _fate(before, after, number) for number, entry in before["names"].items()
             if entry["type"] == "TimelineItem"}
    found = []
    for number, (did, moves) in fates.items():
        if did == "same":
            continue
        linked = before["values"].get(f"item|{number}|GetLinkedItems")
        for other in linked if isinstance(linked, list) else []:
            if other == number or other not in fates:
                continue
            other_did, other_moves = fates[other]
            if other_did != "same" and _order(before, other) < _order(before, number):
                continue  # this pair is already said, from the other side
            found.append({"clip": number, "linked": other, "did": did, "linked_did": other_did,
                          "moves": moves, "linked_moves": other_moves,
                          "apart": did != other_did or not _close(moves, other_moves)})
    return sorted(found, key=lambda pair: _order(before, pair["clip"]))


def _fate(before, after, number):
    old = [before["values"].get(f"item|{number}|{name}") for name in PLACE]
    if number not in after["names"]:
        return "deleted", None
    new = [after["values"].get(f"item|{number}|{name}") for name in PLACE]
    if old == new:
        return "same", None
    if not all(isinstance(value, (int, float)) for value in old[:2] + new[:2]):
        return "moved", None
    moves = [new[0] - old[0], new[1] - old[1]]
    if max(map(abs, moves)) < SHIFT:
        return ("same" if old[2] == new[2] else "moved"), moves
    return ("moved" if abs(moves[0] - moves[1]) < SHIFT else "trimmed"), moves


def _close(first, second):
    if first is None or second is None:
        return first is second
    return all(abs(a - b) < SHIFT for a, b in zip(first, second))


# --- Against the preview ------------------------------------------------------------------


def compare_calls(announced, made, pairs, original_id, copy_id):
    """The changes of the preview that were not made, and those made that it did not announce.

    pairs translates the unique IDs of the copy into those of the original.
    """
    same = {**pairs, copy_id: original_id}
    known = set(pairs.values()) | {original_id}

    def identity(label):
        if label.get("new"):
            return [label["type"], "new"]
        number = same.get(label.get("id"), label.get("id"))
        if label["type"] == "TimelineItem" and number not in known:
            number = "new"  # the script added this clip
        return [label["type"], number, identity(label["of"]) if "of" in label else None]

    def plain(arg):
        if "object" in arg:
            return identity(arg["object"])
        if "list" in arg:
            return [plain(item) for item in arg["list"]]
        if "dict" in arg:
            return {key: plain(item) for key, item in arg["dict"]}
        return arg

    def call(change):
        return json.dumps([change["owner"], change["name"], identity(change["object"]),
                           [plain(arg) for arg in change["args"]]], sort_keys=True)

    waiting = {}
    for change in announced:
        waiting.setdefault(call(change), []).append(change)
    extra = []
    for change in made:
        same_calls = waiting.get(call(change))
        if same_calls:
            same_calls.pop(0)
        else:
            extra.append(change)
    missing = [change for changes in waiting.values() for change in changes]
    order = [call(change) for change in announced] == [call(change) for change in made]
    return {"missing": sorted(missing, key=lambda change: change["line"]), "extra": extra,
            "other_order": not order and not missing and not extra}
