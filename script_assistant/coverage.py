"""Which clips between the In and Out points would become subclips, and which would not.

The tool finds this out itself, from the timeline and from the real calls of the script. What the
script says about the clips that it skips is never used: it can be wrong.
Nothing here changes Resolve: it only uses the reviewed reads of the gate.
"""

import math
import re

# Why a clip cannot become a subclip, in the order in which they are shown
REASONS = ("multicam", "compound", "generated", "offline", "speed", "still", "sequence",
           "unknown_type", "unclear", "missed")
WITH_FILE = {"video", "audio", "video + audio", "vidéo", "vidéo + audio"}
EXACT = 1e-6  # so that 47.9999999 counts as 48


def read_range(marks):
    """((first, last), "") in frames from the start of the timeline, or (None, why)."""
    found = set()
    for kind in ("video", "audio"):
        mark = (marks or {}).get(kind) or {}
        if mark.get("in") is not None and mark.get("out") is not None:
            found.add((mark["in"], mark["out"]))
    if len(found) == 1:
        return found.pop(), ""
    return None, "two_ranges" if found else "no_range"


def rate_of(value):
    match = re.match(r"\s*\d+(\.\d+)?", str(value or ""))
    return float(match[0]) if match else 0


def source_range(start, end, source_start, source_end, rate, timeline_rate, first, after):
    """(first, last) source frames used between first and after, or None if the values disagree.

    end, source_end and after are not included. A cut is rounded outward, by one frame at most.
    """
    ratio = rate / timeline_rate
    if source_end <= source_start or abs((end - start) * ratio - (source_end - source_start)) > 1.5:
        return None
    head = math.floor(max(first - start, 0) * ratio + EXACT)
    last = source_end - 1
    if end > after:
        last = min(last, source_start + math.ceil((after - start) * ratio - EXACT) - 1)
    return (int(source_start + head), int(max(last, source_start + head)))


class Coverage:
    """gate is a Gate. subclips: [{"path", "start", "end"}] that the script would add."""

    def __init__(self, gate, timeline, subclips):
        self.gate, self.timeline, self.subclips = gate, timeline, subclips
        self.sources = {}

    def read(self):
        """The event for the preview, or None if there is no single range."""
        look = self.gate.look
        marks, _ = read_range(look(self.timeline, "GetMarkInOut"))
        settings = look(self.timeline, "GetSettings") or {}
        rate = rate_of(settings.get("timelineFrameRate"))
        start = look(self.timeline, "GetStartFrame")
        if marks is None or not rate or start is None:
            return None
        first, after = start + marks[0], start + marks[1] + 1
        clock = {"start": look(self.timeline, "GetStartTimecode"),
                 "rate": str(settings.get("timelineFrameRate", ""))}
        groups = {}  # {(source clip, linked clips): what is known}: what a person sees as one clip
        for kind in ("video", "audio"):
            for track in range(1, (look(self.timeline, "GetTrackCount", kind) or 0) + 1):
                for item in look(self.timeline, "GetItemListInTrack", kind, track) or []:
                    self.add(groups, item, kind, track, first, after, rate)
        fits = [set() for _ in self.subclips]
        skipped = []
        for group in groups.values():
            if group["why"] is None and not self.match(group, fits):
                group["why"] = "missed"
            if group["why"]:
                skipped.append({key: group[key] for key in (
                    "name", "tracks", "start", "end", "why", "detail")})
        skipped.sort(key=lambda entry: (REASONS.index(entry["why"]), entry["start"]))
        return {
            "kind": "coverage", "first": first, "after": after, "clock": clock,
            "clips": len(groups), "skipped": skipped,
            # Subclips that contain a picture although only the sound is on the timeline
            "sound_only": [n for n, kinds in enumerate(fits)
                           if kinds == {"audio"} and self.subclips[n]["picture"]],
            # Subclips that no clip between In and Out explains
            "strange": [n for n, kinds in enumerate(fits) if not kinds],
        }

    def add(self, groups, item, kind, track, first, after, rate):
        look = self.gate.look
        start, end = look(item, "GetStart"), look(item, "GetEnd")
        if start is None or end is None or start >= after or end <= first:
            return
        shape = look(item, "GetType")
        if shape == "transition":
            return
        clip = look(item, "GetMediaPoolItem")
        source = self.source(clip) if clip else None
        ids = [str(self.gate.key(other)[-1]) for other in
               [item, *self.gate.things(look(item, "GetLinkedItems") or [])]]
        key = (source["id"] if source else None, min(ids))
        why, detail, used = self.judge(item, shape, source, start, end, first, after, rate)
        group = groups.setdefault(key, {
            "name": look(item, "GetName"), "tracks": [], "start": start, "end": end, "why": None,
            "detail": "", "path": source and source["path"], "ranges": []})
        group["tracks"].append([kind, track])
        group["start"], group["end"] = min(group["start"], start), max(group["end"], end)
        if why:
            group["why"], group["detail"] = group["why"] or why, group["detail"] or detail
        else:
            group["ranges"].append((kind, *used))

    def source(self, clip):
        key = self.gate.key(clip)
        if key not in self.sources:
            self.sources[key] = self.gate.source(clip)
        return self.sources[key]

    def judge(self, item, shape, source, start, end, first, after, rate):
        """(why it cannot be a subclip, detail, None) or (None, "", (first, last) source frame)"""
        look = self.gate.look
        if shape == "generator" or source is None:
            return "generated", "", None
        kind = source["type"].lower()
        if "multicam" in kind.replace("-", ""):
            return "multicam", "", None
        if any(word in kind for word in ("compound", "composé", "timeline")):
            return "compound", "", None
        if any(word in kind for word in ("generator", "title", "fusion", "adjustment")):
            return "generated", "", None
        if "still" in kind:
            return "still", "", None
        if kind not in WITH_FILE:
            return "unknown_type", source["type"], None
        if not source["path"] or source["offline"]:
            return "offline", "", None
        if re.search(r"\[\d+-\d+\]", source["path"]):
            return "sequence", "", None
        speed = (look(item, "GetSpeed") or {}).get("Percentage", 100)
        if speed is None or abs(speed - 100) > 0.001:
            return "speed", f"{speed:g} %" if speed is not None else "", None
        values = (look(item, "GetSourceStartFrame"), look(item, "GetSourceEndFrame"))
        used = None if None in values else source_range(
            start, end, *values, rate_of(source["rate"]) or rate, rate, first, after)
        return ("unclear", "", None) if used is None else (None, "", used)

    def match(self, group, fits):
        """Is every part of this clip inside a subclip of the same file?"""
        everything = True
        for kind, first, last in group["ranges"]:
            inside = [n for n, subclip in enumerate(self.subclips)
                      if subclip["path"] == group["path"] and subclip["start"] <= first
                      and last <= subclip["end"]]
            for number in inside:
                fits[number].add(kind)
            everything = everything and bool(inside)
        return everything
