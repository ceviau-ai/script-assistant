"""The gate between a previewed script and Resolve.

The script never holds a real Resolve object, only stand-ins (Thing). Every call on a
stand-in comes to Gate.call(). A function in READ_ONLY is sent to Resolve; anything else is
recorded with its real values, and never sent. Gate.send() is the only place that calls
Resolve, and it checks the list again.

A change that was not made still needs a result, because the script continues:
    True          when the function returns a bool: success is assumed
    a new Thing   when it returns an object, with only what its creation says about it
    an Unknown    for anything else. The preview stops when the script needs its value.
"""

import re
import sys
from collections import Counter

from .checker_rules import ADDS_MEDIA, MEDIA_ITEM_KEYS
from .preview_rules import (
    GETS_CURRENT, LEAVES_PROJECT, MAY_CHANGE_CURRENT, NEEDS_CURRENT_TIMELINE, NEW_NAME, PLACES_AT,
    READ_ONLY, SETS_CURRENT, USES_CURRENT, stale_after,
)

SCRIPT_NAME = "<script>"
MAX_CHANGES = 5000
PLAIN = (str, int, float, bool, bytes, type(None))
READS_SHOWN = 200  # how often the number of reads is sent, for the progress
NOT_KNOWN = object()  # what is current, after a change that may have changed it


class Thing:
    """Stands for a Resolve object. real is None if the object would be created by the script."""

    __slots__ = ("_gate", "_owner", "_real", "_known", "_source", "_key", "_label")

    def __init__(self, gate, owner, real=None, known=None, source=None, key=None):
        self._gate = gate
        self._owner = owner
        self._real = real
        self._known = known  # only for a new object: {"GetName": "A Cam"}
        self._source = source  # (thing, function, arguments, position) that gave it
        self._key = key
        self._label = None

    def __getattr__(self, name):
        gate = self._gate
        if name in gate.constants(self._owner):
            return getattr(self._real, name)
        return lambda *args: gate.call(self, name, args)

    def __eq__(self, other):
        if not isinstance(other, Thing) or self._real is None or other._real is None:
            return self is other
        return self._gate.key(self) == self._gate.key(other)

    def __hash__(self):
        return hash(self._gate.key(self))

    def __repr__(self):
        return f"<{self._owner}>"


class FootagePath(str):
    """The file of a clip of the project, exactly as Resolve gave it. clip is its stand-in.

    Any operation on it gives ordinary text, so a script cannot change it.
    """


class Unknown:
    """A value that only a real run could give."""

    __slots__ = ("_gate", "_what", "_success")

    def __init__(self, gate, what, success):
        self._gate = gate
        self._what = what
        self._success = success  # the result of a change: "if result:" is assumed true

    def __bool__(self):
        return True if self._success else self._stop()

    def __getattr__(self, name):
        return self._stop()

    def _stop(self, *args):
        self._gate.stop("unknown_value", what=self._what)


for _name in ("iter len getitem setitem delitem contains eq ne lt le gt ge hash str repr format int "
              "float index call neg pos abs round reversed add radd sub rsub mul rmul truediv "
              "rtruediv floordiv rfloordiv mod rmod pow rpow or ror and rand").split():
    setattr(Unknown, f"__{_name}__", Unknown._stop)


class Gate:
    """emit receives each event as a dict. halt must not return: it ends the script."""

    def __init__(self, index, emit, halt):
        self.index = index
        self.emit = emit
        self.halt = halt
        self.functions = {(f["object"], f["name"]): f for f in index["functions"]}
        self.read_count = 0
        self.sent = Counter()  # every function really sent to Resolve
        self.recorded = 0
        self.by_object = {}  # recorded changes: {key of the object: [(name, arguments, line)]}
        self.by_name = {}  # {name: first line}, for changes that affect other objects
        self.current = {}  # what the script made current, or NOT_KNOWN
        self.playheads = {}  # where the script would have moved it: {key of the timeline: timecode}
        self.removed = set()
        self.warned = set()
        self.left_project = False
        self.place = (None, None)  # unique IDs of the open project and timeline
        self.playhead = None
        self.tracks_gone = {}  # {(key of the timeline, type): original numbers of deleted tracks}
        self.hidden = {}  # {(key of the object, frame): hidden data of the marker, or None}
        self.sources = {}  # {key of a clip of the bins: what source() found}
        self.subclips = []  # every subclip that the script would add
        self.timelines = {}  # {key of the timeline: its first frame, end and frame rate}

    # --- Entrance ------------------------------------------------------------------

    def call(self, thing, name, args):
        if name in READ_ONLY.get(thing._owner, ()):
            return self.read(thing, name, args)
        return self.change(thing, name, args)

    def send(self, thing, name, args):
        """The only place that calls Resolve."""
        if name not in READ_ONLY.get(thing._owner, ()):
            raise AssertionError(f"{thing._owner}.{name} must not be sent to Resolve")
        self.sent[f"{thing._owner}.{name}"] += 1
        self.count_read()
        return getattr(thing._real, name)(*args)

    def count_read(self):
        self.read_count += 1
        if self.read_count % READS_SHOWN == 0:
            self.emit({"kind": "reading", "count": self.read_count})

    def stop(self, code, **values):
        self.emit({"kind": "stop", "line": self.line(), "code": code, "values": values,
                   **self.counts()})
        self.halt()
        raise SystemExit  # only if halt() returned

    def uncertain(self, code, **values):
        line = self.line()
        if (line, code, str(values)) not in self.warned:
            self.warned.add((line, code, str(values)))
            self.emit({"kind": "uncertain", "line": line, "code": code, "values": values})

    def counts(self):
        """Counted from what was sent, not from what the gate meant to do."""
        reads = sum(count for name, count in self.sent.items()
                    if name.split(".")[1] in READ_ONLY.get(name.split(".")[0], ()))
        return {"reads": reads, "sent_changes": sum(self.sent.values()) - reads}

    def line(self):
        frame = sys._getframe(1)
        while frame:
            if frame.f_code.co_filename == SCRIPT_NAME:
                return frame.f_lineno
            frame = frame.f_back
        return 0

    # --- Reads -----------------------------------------------------------------------

    def read(self, thing, name, args):
        full_name = f"{thing._owner}.{name}"
        if thing._real is None:
            if not args and name in thing._known:
                return thing._known[name]
            if "None" in self.returns(thing._owner, name):
                self.stop("new_object", read=full_name)
            return Unknown(self, full_name, success=False)
        if self.left_project:
            self.stop("left_project", read=full_name)
        kind = GETS_CURRENT.get(name) or (
            "bin" if full_name == "MediaPool.GetCurrentFolder" else None)
        if kind in self.current:
            if self.current[kind] is NOT_KNOWN:
                self.stop("unknown_current", what=kind, read=full_name)
            return self.current[kind]
        if self.not_real(args):
            self.stop("new_in_question", read=full_name)
        if name in NEEDS_CURRENT_TIMELINE and "timeline" in self.current:
            self.uncertain("after_switch", read=full_name)
        self.check_stale(thing, name, args)
        real = [self.unwrap(arg) for arg in args]
        return self.footage(thing, name, args, self.wrap(
            self.send(thing, name, real), self.returns(thing._owner, name),
            (thing, name, args, 0)))

    @staticmethod
    def footage(thing, name, args, value):
        """Mark the path of a clip, so that check_media() knows where it comes from."""
        if (thing._owner, name) == ("MediaPoolItem", "GetClipProperty") \
                and args == ("File Path",) and isinstance(value, str) and value:
            value = FootagePath(value)
            value.clip = thing
        return value

    def check_media(self, thing, name, args):
        """The checker already refuses any other file. This checks the real values."""
        if name not in ADDS_MEDIA:
            return
        infos = args[0] if args and isinstance(args[0], (list, tuple)) else [None]
        for info in infos:
            if not isinstance(info, dict) or not set(info) <= MEDIA_ITEM_KEYS \
                    or type(info.get("media")) is not FootagePath:
                self.stop("media_path", change=f"{thing._owner}.{name}")

    def source(self, clip):
        """What is needed about a clip of the bins to describe a part of it."""
        key = self.key(clip)
        if key not in self.sources:
            found = self.look(clip, "GetClipProperty")
            found = found if isinstance(found, dict) else {}
            status = str(found.get("Online Status") or "").lower()
            self.sources[key] = {
                "id": str(key[-1]), "name": self.look(clip, "GetName"),
                "path": str(found.get("File Path") or ""), "type": str(found.get("Type") or ""),
                "tc": str(found.get("Start TC") or ""), "rate": str(found.get("FPS") or ""),
                "offline": "offline" in status or "hors ligne" in status}
        return self.sources[key]

    def describe_subclips(self, infos):
        """What each subclip would contain, from its source clip."""
        found = []
        for info in infos:
            source = self.source(info["media"].clip)
            start, end = info.get("startFrame"), info.get("endFrame")
            found.append({
                "path": str(info["media"]), "source": source["id"], "name": source["name"],
                "tc": source["tc"], "rate": source["rate"], "start": start, "end": end,
                "picture": source["type"].lower() not in ("audio", "")})
        return found

    def check_stale(self, thing, name, args):
        if not self.recorded:
            return
        if self.key(thing) in self.removed:
            self.uncertain("removed", read=f"{thing._owner}.{name}")
        change = self.earlier_change(thing, name, args)
        if change:
            self.uncertain("stale", read=f"{thing._owner}.{name}", change=change[0],
                           change_line=change[1])

    def earlier_change(self, thing, name, args):
        """(name, line) of a recorded change that could give this read another answer, or None."""
        key = self.key(thing)
        shown = [self.show(arg) for arg in args]
        earlier = [(change, change_args, line, True)
                   for change, change_args, line in self.by_object.get(key, ())]
        earlier += [(change, [], line, False) for change, line in self.by_name.items()]
        for change, change_args, line, same_object in earlier:
            if stale_after(change, change_args, name, shown, same_object):
                return change, line
        return None

    def returns(self, owner, name):
        function = self.functions.get((owner, name))
        return (function["signatures"][0].get("returns") or "") if function else ""

    # --- Changes -----------------------------------------------------------------------

    def change(self, thing, name, args):
        if self.recorded >= MAX_CHANGES:
            self.stop("too_many", count=MAX_CHANGES)
        self.check_media(thing, name, args)
        if self.left_project and thing._real is not None and thing._owner not in (
                "Resolve", "ProjectManager", "MediaStorage"):
            self.stop("left_project", read=f"{thing._owner}.{name}")
        key = self.key(thing)
        if key in self.removed or any(self.key(a) in self.removed for a in self.things(args)):
            self.uncertain("removed", read=f"{thing._owner}.{name}")
        if self.has_unknown(args):
            self.uncertain("unknown_argument", change=f"{thing._owner}.{name}")
        event = {**self.describe(thing, name, args), **self.deleted_clips(thing, name, args)}
        self.follow_hidden(key, name, args)
        self.emit({**event, **self.counts()})
        self.subclips += event.get("subclips", [])
        self.recorded += 1
        self.by_object.setdefault(key, []).append((name, event["args"], event["line"]))
        self.by_name.setdefault(name, event["line"])
        return self.result(thing, name, args)

    def describe(self, thing, name, args):
        """One change as data, before it is made. A test run uses the same description."""
        key = self.key(thing)
        event = {"kind": "change", "line": self.line(), "owner": thing._owner, "name": name,
                 "object": self.label(thing), "args": [self.show(arg) for arg in args]}
        kind = USES_CURRENT.get(name)
        if kind:
            event["into"] = self.what_is_current(thing, kind)
            if self.current.get(kind) is NOT_KNOWN:
                self.uncertain("unknown_target", change=f"{thing._owner}.{name}", what=kind)
        if name in ADDS_MEDIA:
            event["subclips"] = self.describe_subclips(args[0])
        if name == "SetCurrentTimeline" and args and isinstance(args[0], Thing):
            event["already"] = self.key(args[0]) == self.open_timeline()
        if thing._owner == "Timeline" and name == "SetCurrentTimecode" and args:
            self.playheads[key] = args[0] if isinstance(args[0], str) else None
        if thing._owner == "Timeline" and name == "AddMarker":
            # Resolve only gives a playhead that can be trusted for the open timeline.
            opened = key == ("Timeline", self.place[1]) and key == self.open_timeline()
            event["playhead"] = self.playheads.get(key, self.playhead) if opened else None
        if name == "UpdateMarkerCustomData" and args:
            event["hidden"] = self.hidden_data(thing, args[0])
        target = self.target_timeline(thing, name)
        if target is not None:
            event["bounds"] = {**self.about(target), "changed": bool(
                self.earlier_change(target, "GetEndFrame", ()))}
        root = self.timeline_of(thing)
        event["root"] = str(self.key(root)[-1]) if root is not None else None
        return event

    def deleted_clips(self, thing, name, args):
        """The clips that a change deletes from a timeline, and the clips linked to them."""
        if thing._owner != "Timeline" or thing._real is None:
            return {}
        if name == "DeleteClips":
            clips = list(self.things(args[:1]))
        elif name == "DeleteTrack" and len(args) > 1 and type(args[1]) is int:
            # Resolve still has the tracks that the script deleted before this one.
            number, gone = args[1], self.tracks_gone.setdefault((self.key(thing), str(args[0])), [])
            for other in sorted(gone):
                number += number >= other
            gone.append(number)
            clips = self.look(thing, "GetItemListInTrack", args[0], number) or []
        else:
            return {}
        clips = [clip for clip in clips if isinstance(clip, Thing) and clip._real is not None
                 and clip._owner == "TimelineItem"]
        return {"deletes": [str(self.key(clip)[-1]) for clip in clips],
                "linked": [[self.label(clip), self.label(other)] for clip in clips
                           for other in self.things(self.look(clip, "GetLinkedItems"))]}

    def hidden_data(self, thing, frame):
        """The hidden data (customData) of a marker now: {"found": bool or None, "old": text}."""
        known = self.hidden.get((self.key(thing), frame), NOT_KNOWN) \
            if isinstance(frame, (int, float)) else None
        if (self.key(thing), "all") in self.hidden or not isinstance(frame, (int, float)):
            return {"found": None, "old": ""}
        if known is not NOT_KNOWN:
            return {"found": known is not None, "old": known or ""}
        markers = self.look(thing, "GetMarkers") if thing._real is not None else None
        for position, marker in (markers if isinstance(markers, dict) else {}).items():
            if float(position) == frame:
                return {"found": True, "old": str(marker.get("customData") or "")}
        return {"found": False if isinstance(markers, dict) else None, "old": ""}

    def follow_hidden(self, key, name, args):
        """In a preview, Resolve does not know the markers that the script changed before."""
        if name in ("DeleteMarkersByColor", "DeleteMarkerByCustomData"):
            self.hidden[key, "all"] = None  # it is not clear which markers are left
        elif args and isinstance(args[0], (int, float)):
            if name == "AddMarker":
                self.hidden[key, args[0]] = str(args[5] or "") if len(args) > 5 else ""
            elif name == "UpdateMarkerCustomData" and len(args) > 1:
                self.hidden[key, args[0]] = str(args[1])
            elif name == "DeleteMarkerAtFrame":
                self.hidden[key, args[0]] = None

    def result(self, thing, name, args):
        """Follow what the change would do, and return what the script would get."""
        returns = self.returns(thing._owner, name)
        if name.startswith("Delete"):
            self.removed |= {self.key(item) for item in self.things(args)}
        if name == "SetName" and thing._real is None and args:
            thing._known["GetName"] = args[0]
            thing._label = None
        if name in SETS_CURRENT and args:
            self.current[SETS_CURRENT[name]] = args[0]
        if name in MAY_CHANGE_CURRENT:
            self.current[MAY_CHANGE_CURRENT[name]] = NOT_KNOWN
        if name in LEAVES_PROJECT:
            self.left_project = True

        if not returns:
            return None
        if returns == "bool":
            return True
        created = [owner for owner in re.findall(r"\w+", returns) if owner in self.index["objects"]]
        if created and re.fullmatch(r"\w+( \| None)?", returns):
            known = {}
            position = NEW_NAME.get(name)
            if position is not None and len(args) > position:
                known["GetName"] = args[position]
            return Thing(self, created[0], known=known, key=("new", self.recorded))
        return Unknown(self, f"{thing._owner}.{name}", success=True)

    def open_timeline(self):
        """The key of the timeline that would be open now, or None if it is not known."""
        now = self.current.get("timeline", self.place[1])
        if isinstance(now, Thing):
            return self.key(now)
        return ("Timeline", now) if isinstance(now, str) else None

    def target_timeline(self, thing, name):
        """The timeline where this change would place something, or None if it is not known."""
        if name not in PLACES_AT or self.left_project:
            return None
        found = self.timeline_of(thing)
        if found is None and name == "AppendToTimeline":
            found = self.current.get("timeline")
            if found is None:
                resolve = self.look_resolve()
                project = self.look(resolve, "GetCurrentProject")
                found = self.look(project, "GetCurrentTimeline") if project else None
        return found if isinstance(found, Thing) and found._real is not None else None

    @staticmethod
    def timeline_of(thing):
        """The timeline that the script went through to reach this object, or None."""
        while thing._owner != "Timeline":
            if not thing._source:
                return None
            thing = thing._source[0]
        return thing

    def about(self, timeline):
        """What is needed to turn a frame number of this timeline into a timecode."""
        key = self.key(timeline)
        if key not in self.timelines:
            settings = self.look(timeline, "GetSettings") or {}
            self.timelines[key] = {
                "first": self.look(timeline, "GetStartFrame"),
                "end": self.look(timeline, "GetEndFrame"),
                "start": self.look(timeline, "GetStartTimecode"),
                "rate": str(settings.get("timelineFrameRate", ""))}
        return self.timelines[key]

    def what_is_current(self, thing, kind):
        """The label of the current timeline or bin, for a change that does not name it."""
        if kind in self.current:
            now = self.current[kind]
            return None if now is NOT_KNOWN else self.label(now)
        if thing._real is None or self.left_project or kind not in ("timeline", "bin"):
            return None
        project = self.look(self.look_resolve(), "GetCurrentProject")
        if project is None:
            return None
        if kind == "timeline":
            found = self.look(project, "GetCurrentTimeline")
        else:
            pool = self.look(project, "GetMediaPool")
            found = pool and self.look(pool, "GetCurrentFolder")
        return self.label(found) if found else None

    # --- Values --------------------------------------------------------------------------

    def constants(self, owner):
        return self.index["objects"].get(owner, {}).get("constants", ())

    def things(self, value):
        """Every stand-in inside a value."""
        if isinstance(value, Thing):
            yield value
        elif isinstance(value, dict):
            for item in value.values():
                yield from self.things(item)
        elif isinstance(value, (list, tuple, set)):
            for item in value:
                yield from self.things(item)

    def has_unknown(self, value):
        if isinstance(value, Unknown):
            return True
        if isinstance(value, dict):
            return any(self.has_unknown(item) for item in value.values())
        return isinstance(value, (list, tuple, set)) and any(map(self.has_unknown, value))

    def not_real(self, args):
        return self.has_unknown(args) or any(item._real is None for item in self.things(args))

    def unwrap(self, value):
        if isinstance(value, Thing):
            return value._real
        if isinstance(value, FootagePath):
            return str(value)
        if isinstance(value, dict):
            return {key: self.unwrap(item) for key, item in value.items()}
        if isinstance(value, (list, tuple, set)):
            return [self.unwrap(item) for item in value]
        return value

    def wrap(self, value, kind, source):
        """Replace the Resolve objects in an answer by stand-ins. kind is the documented type."""
        if isinstance(value, PLAIN):
            return value
        if isinstance(value, (list, tuple)):
            return [self.wrap(item, kind, (*source[:3], position))
                    for position, item in enumerate(value)]
        if isinstance(value, dict):
            return {key: self.wrap(item, self.field(kind, key), (*source[:3], key))
                    for key, item in value.items()}
        owners = {word for word in re.findall(r"\w+", kind) if word in self.index["objects"]}
        # An object of unclear type has no function in READ_ONLY, so nothing on it is sent.
        return Thing(self, owners.pop() if len(owners) == 1 else "?", value, source=source)

    def field(self, kind, key):
        for word in re.findall(r"\w+", kind):
            for field in self.index["types"].get(word, {}).get("fields", ()):
                if field["name"] == key:
                    return field["type"]
        return kind

    def look_resolve(self):
        """A stand-in of Resolve for the tool's own reads."""
        return Thing(self, "Resolve", self.real_resolve)

    # --- Descriptions ----------------------------------------------------------------------

    def look(self, thing, name, *args):
        """A read made by the tool itself, to describe an object. Same gate, no warning."""
        try:
            return self.wrap(self.send(thing, name, args), self.returns(thing._owner, name),
                             (thing, name, args, 0))
        except Exception:  # the object may be gone; the description is then shorter
            return None

    def key(self, thing):
        """The same for two stand-ins of the same Resolve object."""
        if thing._key is None:
            unique = None
            if "GetUniqueId" in READ_ONLY.get(thing._owner, ()):
                unique = self.look(thing, "GetUniqueId")
            if unique:
                thing._key = (thing._owner, unique)
            elif thing._source and thing._owner not in ("ProjectManager", "MediaPool", "Gallery",
                                                        "MediaStorage", "Resolve", "Fusion"):
                parent, name, args, position = thing._source
                thing._key = (thing._owner, self.key(parent), name, str(self.show(args)), position)
            else:
                thing._key = (thing._owner,)
        return thing._key

    def label(self, thing):
        """What a person needs to recognize the object."""
        if thing._label is None:
            owner = thing._owner
            label = {"type": owner, "new": thing._real is None}
            if thing._real is None:
                name = thing._known.get("GetName")
                label["name"] = name if isinstance(name, str) else None
            elif "GetName" in READ_ONLY.get(owner, ()):
                label["name"] = self.look(thing, "GetName")
                label["id"] = str(self.key(thing)[-1])
            elif thing._source and owner not in ("ProjectManager", "MediaPool", "Gallery",
                                                 "MediaStorage", "Resolve", "Fusion"):
                label["of"] = self.label(thing._source[0])
            if owner == "TimelineItem" and thing._real is not None:
                label["track"] = self.look(thing, "GetTrackTypeAndIndex")
                label["start"] = self.look(thing, "GetStart")
                timeline = self.timeline_of(thing)
                if timeline is not None and timeline._real is not None:
                    label["clock"] = {name: self.about(timeline)[name]
                                      for name in ("start", "rate")}
            elif owner == "MediaPoolItem" and thing._real is not None:
                folder = self.look(thing, "GetParentFolder")
                label["bin"] = self.look(folder, "GetName") if folder else None
            thing._label = label
        return thing._label

    def show(self, value):
        """A value as data that can leave this process."""
        if isinstance(value, Thing):
            return {"object": self.label(value)}
        if isinstance(value, Unknown):
            return {"unknown": value._what}
        if isinstance(value, dict):
            return {"dict": [[str(key), self.show(item)] for key, item in value.items()]}
        if isinstance(value, (list, tuple, set)):
            return {"list": [self.show(item) for item in value]}
        return {"value": value if isinstance(value, (str, int, float, bool, type(None)))
                else str(value)}

    # --- Start and end ------------------------------------------------------------------------

    def begin(self, real_resolve, only_project=None):
        """Say where the preview runs. Return the stand-in of Resolve for the script."""
        self.real_resolve = real_resolve
        resolve = Thing(self, "Resolve", real_resolve)
        project = self.look(resolve, "GetCurrentProject")
        name = self.look(project, "GetName") if project else None
        if only_project is not None and name != only_project:
            self.stop("wrong_project", name=name, expected=only_project)
        timeline = self.look(project, "GetCurrentTimeline") if project else None
        settings = (self.look(timeline, "GetSettings") if timeline else None) or {}
        self.place = self.where()
        self.playhead = self.look(timeline, "GetCurrentTimecode") if timeline else None
        self.emit({
            "kind": "start", "project": name, "project_id": self.place[0],
            "timeline": self.look(timeline, "GetName") if timeline else None,
            "timeline_id": self.place[1],
            "start": self.look(timeline, "GetStartTimecode") if timeline else None,
            "playhead": self.playhead,
            "rate": str(settings.get("timelineFrameRate", "")),
        })
        return resolve

    def where(self):
        """The current project and timeline in Resolve itself."""
        resolve = self.look_resolve()
        project = self.look(resolve, "GetCurrentProject")
        timeline = self.look(project, "GetCurrentTimeline") if project else None
        return tuple(self.look(item, "GetUniqueId") if item else None
                     for item in (project, timeline))

    def end(self):
        if self.where() != self.place:
            self.uncertain("moved")
        self.emit({"kind": "end", **self.counts()})
