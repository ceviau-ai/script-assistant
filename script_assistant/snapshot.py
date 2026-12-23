"""Read a project, to compare it before and after. It only uses the reviewed reads.

A snapshot is plain data: {"values": {key: value}, "names": {id: what a person recognizes}}.
A key is "kind|unique ID|read". Everything is found by its unique ID and not by its position,
because a new timeline moves the others.
"""

import json

from .preview_report import _frames, _timecode

ITEM = ("GetName GetStart GetEnd GetTrackTypeAndIndex GetClipEnabled GetClipColor GetFlagList "
        "GetMarkers GetProperties GetFades GetSpeed GetLeftOffset GetRightOffset "
        "GetSourceStartFrame GetSourceEndFrame GetCurrentVersion GetLinkedItems GetMediaPoolItem")
TIMELINE = ("GetName GetIsEnabled GetSettings GetStartTimecode GetStartFrame GetEndFrame "
            "GetMarkers GetMarkInOut GetOutputBlanking GetMediaPoolItem")
TRACK = "GetTrackName GetIsTrackEnabled GetIsTrackLocked GetTrackSubType"
CLIP = ("GetName GetClipColor GetFlagList GetMarkers GetMarkInOut GetMetadata "
        "GetThirdPartyMetadata GetAudioMapping GetClipProperty")
PROJECT = "GetName GetSettings GetTimelineCount GetRenderJobList GetColorGroupsList"
TRACK_TYPES = ("video", "audio", "subtitle")


class Reader:
    """gate is a Gate. tick(done, total) is called after each clip, timeline and bin."""

    def __init__(self, gate, tick=lambda done, total: None):
        self.gate, self.tick = gate, tick
        self.done, self.total = 0, 0  # clips, timelines and bins
        self.values, self.names = {}, {}

    def result(self):
        return {"values": self.values, "names": self.names}

    def advance(self):
        self.done += 1
        self.total = max(self.total, self.done)
        self.tick(self.done, self.total)

    def count(self, project):
        """How much there is to read, from a few quick reads, for the progress."""
        look = self.gate.look
        for position in range(1, (look(project, "GetTimelineCount") or 0) + 1):
            timeline = look(project, "GetTimelineByIndex", position)
            self.total += 1
            for kind in TRACK_TYPES if timeline else ():
                for track in range(1, (look(timeline, "GetTrackCount", kind) or 0) + 1):
                    self.total += len(look(timeline, "GetItemListInTrack", kind, track) or [])
        pool = look(project, "GetMediaPool")
        root = look(pool, "GetRootFolder") if pool else None
        todo = [root] if root else []
        while todo:
            folder = todo.pop()
            self.total += 1 + len(look(folder, "GetClipList") or [])
            todo += look(folder, "GetSubFolderList") or []

    def read(self, kind, thing, name, *args):
        """Read one value and keep it. An error is kept too, so it is also compared."""
        gate = self.gate
        if (thing._owner, name) not in gate.functions:
            return None
        try:
            value = gate.wrap(gate.send(thing, name, [gate.unwrap(arg) for arg in args]),
                              gate.returns(thing._owner, name), (thing, name, args, 0))
        except Exception as error:
            value = {"error": f"{type(error).__name__}: {error}"}
        where = " ".join([name, *map(str, args)])
        self.values[f"{kind}|{self.id(thing)}|{where}"] = self.plain(value)
        return value

    def read_all(self, kind, thing, names):
        return {name: self.read(kind, thing, name) for name in names.split()}

    def id(self, thing):
        return str(self.gate.key(thing)[-1])

    def plain(self, value):
        """Data that JSON keeps as it is, with unique IDs instead of objects."""
        if hasattr(value, "_owner"):
            return self.id(value)
        if isinstance(value, dict):
            return {str(key): self.plain(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.plain(item) for item in value]
        return json.loads(json.dumps(value, default=str))

    @staticmethod
    def things(value):
        return [item for item in value if hasattr(item, "_owner")] if isinstance(
            value, list) else []

    def timeline(self, timeline):
        """One timeline, with its tracks and clips. Return the unique IDs of its clips."""
        number, items = self.id(timeline), []
        found = self.read_all("timeline", timeline, TIMELINE)
        settings = found["GetSettings"] if isinstance(found["GetSettings"], dict) else {}
        self.names[number] = {
            "type": "Timeline", "name": found["GetName"], "start": found["GetStartTimecode"],
            "rate": str(settings.get("timelineFrameRate", ""))}
        for kind in TRACK_TYPES:
            count = self.read("timeline", timeline, "GetTrackCount", kind)
            for track in range(1, (count if isinstance(count, int) else 0) + 1):
                for name in TRACK.split():
                    self.read("timeline", timeline, name, kind, track)
                clips = self.things(self.read("timeline", timeline, "GetItemListInTrack",
                                              kind, track))
                for clip in clips:
                    values = self.read_all("item", clip, ITEM)
                    self.names[self.id(clip)] = {
                        "type": "TimelineItem", "name": values["GetName"], "timeline": number,
                        "track": [kind, track], "start": values["GetStart"]}
                    items.append(self.id(clip))
                    self.advance()
        return items

    def project(self, project, skip=None):
        """Everything except the timeline whose unique ID is skip."""
        self.count(project)
        self.names[self.id(project)] = {"type": "Project", "name": None}
        found = self.read_all("project", project, PROJECT)
        self.names[self.id(project)]["name"] = found["GetName"]
        current = self.read("project", project, "GetCurrentTimeline")
        if hasattr(current, "_owner"):  # Resolve only gives a sure playhead for the open one
            self.values[f"timeline|{self.id(current)}|GetCurrentTimecode"] = self.gate.look(
                current, "GetCurrentTimecode")
        count = found["GetTimelineCount"] if isinstance(found["GetTimelineCount"], int) else 0
        for position in range(1, count + 1):
            timeline = self.gate.look(project, "GetTimelineByIndex", position)
            if timeline and self.id(timeline) != skip:
                self.timeline(timeline)
            self.advance()
        pool = self.read("project", project, "GetMediaPool")
        if hasattr(pool, "_owner"):
            self.pool(pool)
        self.tick(self.done, self.done)

    def pool(self, pool):
        self.read("pool", pool, "GetCurrentFolder")
        todo = self.things([self.read("pool", pool, "GetRootFolder")])
        while todo:
            folder = todo.pop()
            name = self.read("bin", folder, "GetName")
            self.names[self.id(folder)] = {"type": "Folder", "name": name}
            for clip in self.things(self.read("bin", folder, "GetClipList")):
                values = self.read_all("clip", clip, CLIP)
                self.names[self.id(clip)] = {"type": "MediaPoolItem", "name": values["GetName"],
                                             "bin": name}
                self.advance()
            todo += self.things(self.read("bin", folder, "GetSubFolderList"))
            self.advance()


def read_copy(gate, copy, tick=lambda done, total: None):
    """The copy alone, and the few values of its entry in the bin that a person can edit.

    "open" says if it was the current timeline. Resolve gives some values, such as Voice Isolation,
    only then: two readings can only be compared if "open" is the same.
    """
    is_open = gate.where()[1] == str(gate.key(copy)[-1])
    reader = Reader(gate, tick)
    reader.timeline(copy)
    entry = gate.look(copy, "GetMediaPoolItem")
    if entry is not None:
        for name in ("GetClipColor", "GetFlagList", "GetMarkers"):
            reader.read("entry", entry, name)
        # More than 0 if the copy was placed inside another timeline
        reader.read("entry", entry, "GetClipProperty", "Usage")
    if gate.where()[1] == str(gate.key(copy)[-1]):
        return {**reader.result(), "open": is_open}
    return {**reader.result(), "open": None if is_open else False}  # it was closed in between


def read_usage(gate, project, wanted):
    """{unique ID: usage count} of these clips of the bins."""
    found = {}
    todo = [gate.look(gate.look(project, "GetMediaPool"), "GetRootFolder")]
    while todo and len(found) < len(wanted):
        folder = todo.pop()
        for clip in gate.look(folder, "GetClipList") or []:
            number = str(gate.key(clip)[-1])
            if number in wanted:
                found[number] = gate.look(clip, "GetClipProperty", "Usage")
        todo += gate.look(folder, "GetSubFolderList") or []
    return found


def last_image(gate, timeline):
    """(timecode of the last image, the same in frames, frame rate), or None if not known."""
    start, end = gate.look(timeline, "GetStartFrame"), gate.look(timeline, "GetEndFrame")
    clock = gate.look(timeline, "GetStartTimecode")
    try:
        rate = float((gate.look(timeline, "GetSettings") or {}).get("timelineFrameRate"))
        count = _frames(clock, rate) + max(0, round(end - start) - 1)  # the end is not included
        return _timecode(count, rate, clock), count, rate
    except (TypeError, ValueError):
        return None


def after_last_image(timecode, last):
    """Is this playhead after the last image?"""
    count = _frames(timecode, last[2]) if last and timecode else None
    return count is not None and count > last[1]


def read_rest(gate, project, copy_id=None, tick=lambda done, total: None):
    reader = Reader(gate, tick)
    reader.project(project, copy_id)
    return reader.result()
