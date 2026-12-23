"""A fake Resolve that really changes, for the test runs. Its project is a JSON file.

A test run uses several processes, so the state is in the file named by FAKE_STUDIO. Run as a
module with "preview" or "testrun", it is the child process with this fake instead of Resolve.
"faults" in the file makes it misbehave, in the ways that the test run must survive.
"""

import copy
import json
import os
import sys
import time
from pathlib import Path

from script_assistant import realrun_rules, testrun_rules
from script_assistant.preview_report import _frames, _timecode

STUB = '''
class MarkerInfo(TypedDict, total=False):
    color: str
class AppendClipInfo(TypedDict, total=False):
    mediaPoolItem: 'MediaPoolItem'
    startFrame: int
    endFrame: int
    trackIndex: int
    recordFrame: int
class TimelineItemPosition(TypedDict, total=False):
    startFrame: float
class ItemProperties(TypedDict, total=False):
    Opacity: float
    AudioVoiceIsolationAmount: int
class Resolve:
    def GetProjectManager(self) -> ProjectManager: ...
    def GetCurrentProject(self) -> Project: ...
    def GetMediaPool(self) -> MediaPool: ...
    def GetMediaStorage(self) -> MediaStorage: ...
    def OpenPage(self, pageName: str) -> bool: ...
class MarkInOut(TypedDict, total=False):
    video: dict
    audio: dict
class SpeedOptions(TypedDict, total=False):
    Percentage: float
class MediaStorageItemInfo(TypedDict, total=False):
    media: str
    startFrame: int
    endFrame: int
class MediaStorage:
    def AddItemListToMediaPool(self, itemInfos: list[MediaStorageItemInfo]) -> list[MediaPoolItem]: ...
class ProjectManager:
    def GetCurrentProject(self) -> Project: ...
    def SaveProject(self) -> bool: ...
class Project:
    def GetName(self) -> str: ...
    def GetUniqueId(self) -> str: ...
    def GetMediaPool(self) -> MediaPool: ...
    def GetSettings(self) -> dict: ...
    def GetCurrentTimeline(self) -> Timeline: ...
    def SetCurrentTimeline(self, timeline: Timeline) -> bool: ...
    def GetTimelineCount(self) -> int: ...
    def GetTimelineByIndex(self, idx: int) -> Timeline | None: ...
class MediaPool:
    def GetUniqueId(self) -> str: ...
    def GetRootFolder(self) -> Folder: ...
    def GetCurrentFolder(self) -> Folder: ...
    def AddSubFolder(self, folder: Folder, name: str) -> Folder | None: ...
    def SetCurrentFolder(self, folder: Folder) -> bool: ...
    def DeleteFolders(self, subfolders: list[Folder]) -> bool: ...
    def AppendToTimeline(self, clipInfos: list[AppendClipInfo]) -> list[TimelineItem]: ...
    def DeleteTimelines(self, timelines: list[Timeline]) -> bool: ...
    def DeleteClips(self, clips: list[MediaPoolItem]) -> bool: ...
class Folder:
    def GetName(self) -> str: ...
    def GetUniqueId(self) -> str: ...
    def GetClipList(self) -> list[MediaPoolItem]: ...
    def GetSubFolderList(self) -> list[Folder]: ...
class MediaPoolItem:
    def GetName(self) -> str: ...
    def GetUniqueId(self) -> str: ...
    def GetClipProperty(self, propertyName: str | None = None) -> str | dict: ...
    def SetClipProperty(self, propertyName: str, propertyValue: str) -> bool: ...
    def GetFlagList(self) -> list[str]: ...
    def ClearFlags(self, color: str) -> bool: ...
    def GetMarkers(self) -> dict[int, MarkerInfo]: ...
    def GetClipColor(self) -> str: ...
    def SetClipColor(self, colorName: str) -> bool: ...
class Timeline:
    def GetName(self) -> str: ...
    def SetName(self, timelineName: str) -> bool: ...
    def DetectSceneCuts(self) -> bool: ...
    def GetIsTrackLocked(self, trackType: str, trackIndex: int) -> bool: ...
    def SetTrackLock(self, trackType: str, trackIndex: int, locked: bool) -> bool: ...
    def DeleteMarkersByColor(self, color: str) -> bool: ...
    def GetUniqueId(self) -> str: ...
    def GetMediaPoolItem(self) -> MediaPoolItem: ...
    def GetTrackCount(self, trackType: str) -> int: ...
    def AddTrack(self, trackType: str) -> bool: ...
    def DeleteTrack(self, trackType: str, trackIndex: int) -> bool: ...
    def GetTrackSubType(self, trackType: str, trackIndex: int) -> str: ...
    def UpdateMarkerCustomData(self, frameId: int, customData: str) -> bool: ...
    def DeleteMarkerByCustomData(self, customData: str) -> bool: ...
    def GetTrackName(self, trackType: str, trackIndex: int) -> str: ...
    def SetTrackName(self, trackType: str, trackIndex: int, name: str) -> bool: ...
    def GetIsTrackEnabled(self, trackType: str, trackIndex: int) -> bool: ...
    def SetTrackEnable(self, trackType: str, trackIndex: int, enabled: bool) -> bool: ...
    def GetItemListInTrack(self, trackType: str, index: int) -> list[TimelineItem]: ...
    def DeleteClips(self, timelineItems: list[TimelineItem], rippleDelete=False) -> bool: ...
    def GetCurrentTimecode(self) -> str: ...
    def SetCurrentTimecode(self, timecode: str) -> bool: ...
    def GetStartTimecode(self) -> str: ...
    def GetStartFrame(self) -> int: ...
    def GetEndFrame(self) -> int: ...
    def GetSettings(self) -> dict: ...
    def GetMarkInOut(self) -> MarkInOut: ...
    def GetMarkers(self) -> dict[int, MarkerInfo]: ...
    def AddMarker(self, frameId: int, color: str, name: str, note: str, duration: int,
                  customData: str | None = None) -> bool: ...
    def DuplicateTimeline(self, timelineName: str) -> Timeline: ...
class TimelineItem:
    def GetType(self) -> str: ...
    def GetSpeed(self) -> SpeedOptions: ...
    def GetSourceStartFrame(self) -> int: ...
    def GetSourceEndFrame(self) -> int: ...
    def GetName(self) -> str: ...
    def GetUniqueId(self) -> str: ...
    def GetStart(self) -> float: ...
    def GetEnd(self) -> float: ...
    def GetDuration(self) -> float: ...
    def AddMarker(self, frameId: int, color: str, name: str, note: str, duration: int,
                  customData: str | None = None) -> bool: ...
    def GetTrackTypeAndIndex(self) -> list[str | int]: ...
    def GetClipEnabled(self) -> bool: ...
    def SetClipEnabled(self, enabled: bool) -> bool: ...
    def GetClipColor(self) -> str: ...
    def SetClipColor(self, colorName: str) -> bool: ...
    def GetFlagList(self) -> list[str]: ...
    def AddFlag(self, color: str) -> bool: ...
    def GetMarkers(self) -> dict[int, MarkerInfo]: ...
    def GetProperties(self) -> ItemProperties: ...
    def SetProperties(self, properties: ItemProperties) -> bool: ...
    def GetLinkedItems(self) -> list[TimelineItem]: ...
    def GetMediaPoolItem(self) -> MediaPoolItem | None: ...
    def SetEnd(self, endFrame: float, subframePrecision: bool | None = None,
               updateLinkedItems: bool | None = None) -> bool: ...
    def SetPosition(self, position: TimelineItemPosition, moveLinkedItems: bool | None = None,
                    subframePrecision: bool | None = None) -> bool: ...
def scriptapp(app: str) -> Resolve: ...
'''


def _clip(number, name, start, end, source, linked):
    return {"id": number, "name": name, "start": start, "end": end, "source": source,
            "linked": linked, "color": "", "enabled": True, "markers": {}, "props": {"Opacity": 100}}


def _timeline(number, name, entry, video, audio):
    return {"id": number, "name": name, "entry": entry, "markers": {}, "playhead": "01:00:00:00",
            "tracks": {"video": video, "audio": audio, "subtitle": []}}


def _track(name, *clips):
    return {"name": name, "enabled": True, "locked": False, "clips": list(clips)}


def new_state(name="PREVIEW_TEST"):
    """Timeline t1 "Assembly", open: two clips on V1, linked to two on A1. t2 "Other": one clip."""
    return {
        "project": name, "project_id": "p1", "current": "t1", "next": 100, "log": [], "faults": {},
        "bins": {"b0": {"name": "Master", "clips": ["e1", "e2"], "bins": ["b1"]},
                 "b1": {"name": "Rushes", "clips": ["m1", "m2"], "bins": []}},
        "clips": {number: {"name": title, "color": "", "flags": [], "usage": usage}
                  for number, title, usage in (("m1", "A_001.mov", 3), ("m2", "A_002.mov", 2),
                                               ("e1", "Assembly", 0), ("e2", "Other", 0))},
        "timelines": [
            _timeline("t1", "Assembly", "e1",
                      [_track("Video 1", _clip("v1", "One", 86400, 86500, "m1", ["a1"]),
                              _clip("v2", "Two", 86500, 86600, "m2", ["a2"]))],
                      [_track("Audio 1", _clip("a1", "One", 86400, 86500, "m1", ["v1"]),
                              _clip("a2", "Two", 86500, 86600, "m2", ["v2"]))]),
            _timeline("t2", "Other", "e2",
                      [_track("Video 1", _clip("w1", "One", 86400, 86450, "m1", []))], []),
        ]}


RUSHES = {  # {clip: (name, type, start timecode, frame rate, frames, online status)}
    "f1": ("A_010.mov", "Video + Audio", "10:00:00:00", "24", 2400, "Online"),
    "f2": ("B_020.mov", "Video", "00:00:00:00", "25", 2500, "Online"),
    "f3": ("SOUND_1.wav", "Audio", "09:59:50:00", "24", 4800, "Online"),
    "f4": ("Multi 1", "Multicam", "10:00:00:00", "24", 2400, ""),
    "f5": ("Scene 1", "Compound", "01:00:00:00", "24", 240, ""),
    "f6": ("C_030.mov", "Video + Audio", "10:00:00:00", "24", 2400, "Offline"),
}
WITHOUT_PATH = ("f4", "f5")


def part(number, start, end, source, first=0, linked=(), **values):
    """A clip of the timeline that uses its source from frame first. Its rate is 24."""
    rate = float(RUSHES[source][3]) if source in RUSHES else 24
    return {**_clip(number, RUSHES[source][0] if source in RUSHES else "Title", start, end, source,
                    list(linked)),
            "from": first, "to": first + round((end - start) * rate / 24), **values}


def cut_state(video, audio=(), marks=(100, 299)):
    """A project whose open timeline has these clips on V1, V2... and A1, A2..., and In and Out.

    The timeline starts at frame 86400. In and Out count from there, and Out is included.
    """
    state = new_state()
    state["clips"].update({
        number: {"name": name, "color": "", "flags": [], "usage": 1, "type": kind, "tc": tc,
                 "fps": rate, "frames": frames, "online": online,
                 "path": "" if number in WITHOUT_PATH else f"/Volumes/Footage/{name}"}
        for number, (name, kind, tc, rate, frames, online) in RUSHES.items()})
    state["bins"]["b1"]["clips"] += list(RUSHES)
    state["timelines"][0]["tracks"] = {
        "video": [_track(f"Video {n}", *clips) for n, clips in enumerate(video, 1)],
        "audio": [_track(f"Audio {n}", *clips) for n, clips in enumerate(audio, 1)], "subtitle": []}
    state["timelines"][0]["marks"] = marks and {
        kind: {"in": marks[0], "out": marks[1]} for kind in ("video", "audio")}
    return state


def large_state(count=500):
    """count clips of picture with linked sound, one after the other, all between In and Out."""
    video, audio = [], []
    for n in range(count):
        start, first = 86400 + n * 4, n * 4 % 2000
        video.append(part(f"v{n}", start, start + 4, "f1", first, [f"a{n}"]))
        audio.append(part(f"a{n}", start, start + 4, "f1", first, [f"v{n}"]))
    state = cut_state([video], [audio], (0, count * 4 - 1))
    state["clips"]["f1"]["frames"] = 100000
    for n, clip in enumerate(video + audio):  # each part is used once
        clip["from"], clip["to"] = n % count * 4, n % count * 4 + 4
    return state


class Studio:
    def __init__(self, path):
        self.path = Path(path)
        self.kept, self.stamp = None, None

    def load(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def look(self):
        """The same for a read, without reading a file that did not change: much faster."""
        found = self.path.stat()
        stamp = found.st_ino, found.st_mtime_ns
        if self.stamp != stamp:
            self.kept, self.stamp = self.load(), stamp
        return self.kept

    def save(self, state):
        # Another process can read it at any time.
        other = self.path.with_suffix(f".{os.getpid()}")
        other.write_text(json.dumps(state), encoding="utf-8")
        other.replace(self.path)

    def resolve(self):
        return Handle(self, "Resolve", None)


class Handle:
    """One object of the fake. Each call reads the file, and writes it if something changed."""

    def __init__(self, studio, owner, number):
        self._studio, self._owner, self._number = studio, owner, number

    def __getattr__(self, name):
        def call(*args):
            reads = name.startswith("Get")
            state = self._studio.look() if reads else self._studio.load()
            before = None if reads else json.dumps(state)
            fault = state["faults"]
            if fault.get("raise") == name:
                raise RuntimeError("Resolve failed")
            if fault.get("hang_before") == name and fault.get("hang_after_adding", 0) in (
                    0, sum(entry.endswith("AddItemListToMediaPool") for entry in state["log"])) \
                    and state.get("folder", "b1") != "b1" * bool(fault.get("hang_after_adding")):
                time.sleep(60)
            answer = getattr(Actions(self._studio, state), f"{self._owner}_{name}")(
                self._number, *args)
            if not reads and json.dumps(state) != before:
                state["log"].append(f"{self._owner}.{name}")
                done = len([entry for entry in state["log"] if entry.split(".")[1] in (
                    "AddMarker", "SetClipColor", "SetTrackName", "DeleteClips",
                    "AddItemListToMediaPool")])
                if fault.get("someone_switches_after") == done and name != "SetCurrentTimeline":
                    state["current"] = "t2"
                self._studio.save(state)
            if fault.get("hang_after") == name:
                time.sleep(60)
            if fault.get("slow") == name:
                time.sleep(0.15)
            return answer
        return call


class Actions:
    def __init__(self, studio, state):
        self.studio, self.state = studio, state

    def handle(self, owner, number):
        return Handle(self.studio, owner, number)

    def timeline(self, number):
        return next(t for t in self.state["timelines"] if t["id"] == number)

    def clips(self, timeline):
        for kind, tracks in timeline["tracks"].items():
            for position, track in enumerate(tracks, 1):
                for clip in track["clips"]:
                    yield kind, position, track, clip

    def clip(self, number):
        for timeline in self.state["timelines"]:
            for kind, position, track, clip in self.clips(timeline):
                if clip["id"] == number:
                    return timeline, kind, position, track, clip
        raise RuntimeError("this clip was deleted")

    def new(self, kind):
        self.state["next"] += 1
        return f"{kind}{self.state['next']}"

    def fault(self, name):
        return self.state["faults"].get(name)

    # Resolve, project, bins
    def Resolve_GetCurrentProject(self, _):
        return self.handle("Project", "p1")

    def Project_GetName(self, _):
        return self.state["project"]

    def Project_GetUniqueId(self, _):
        return self.state["project_id"]

    def Project_GetSettings(self, _):
        return {"timelineFrameRate": 24.0, "changed": self.state.get("setting", 0)}

    def Project_GetMediaPool(self, _):
        return self.handle("MediaPool", "mp")

    def Project_GetTimelineCount(self, _):
        return len(self.state["timelines"])

    def Project_GetTimelineByIndex(self, _, position):
        if 0 < position <= len(self.state["timelines"]):
            return self.handle("Timeline", self.state["timelines"][position - 1]["id"])
        return None

    def Project_GetCurrentTimeline(self, _):
        return self.handle("Timeline", self.state["current"]) if self.state["current"] else None

    def Project_SetCurrentTimeline(self, _, timeline):
        if self.fault("stuck_on") != self.state["current"] and self.fault("cannot_open") != (
                "original" if timeline._number == "t1" else "copy"):
            self.state["current"] = timeline._number
        return True

    def MediaPool_GetUniqueId(self, _):
        return "mp"

    def MediaPool_GetRootFolder(self, _):
        return self.handle("Folder", "b0")

    def MediaPool_GetCurrentFolder(self, _):
        return self.handle("Folder", self.state.get("folder", "b1"))

    def MediaPool_SetCurrentFolder(self, _, folder):
        if self.fault("cannot_open_bin") != folder._number:
            self.state["folder"] = folder._number
        return True

    def MediaPool_AddSubFolder(self, _, parent, name):
        number = self.new("b")
        self.state["bins"][number] = {"name": name, "clips": [], "bins": []}
        self.state["bins"][parent._number]["bins"].append(number)
        self.state["folder"] = number  # as in the real Resolve
        return self.handle("Folder", number)

    def MediaPool_DeleteFolders(self, _, folders):
        for folder in folders:
            for clip in self.state["bins"].pop(folder._number)["clips"]:
                del self.state["clips"][clip]
            for other in self.state["bins"].values():
                other["bins"] = [number for number in other["bins"] if number != folder._number]
        self.state["folder"] = "b0"  # as in the real Resolve, whatever bin was open
        return True

    def MediaPool_DeleteClips(self, _, clips):
        if self.fault("cannot_delete"):
            return False
        for clip in clips:
            del self.state["clips"][clip._number]
            for folder in self.state["bins"].values():
                folder["clips"] = [number for number in folder["clips"] if number != clip._number]
        return True

    def Resolve_GetMediaStorage(self, _):
        return self.handle("MediaStorage", "ms")

    def MediaStorage_AddItemListToMediaPool(self, _, infos):
        made = []
        folder = self.state["bins"]["b1" if self.fault("adds_elsewhere")
                                    else self.state.get("folder", "b1")]
        for info in infos:
            if self.fault("fails_at") == sum(
                    entry.endswith("AddItemListToMediaPool") for entry in self.state["log"]) + 1:
                return []
            source = next(clip for clip in self.state["clips"].values()
                          if clip.get("path") == info["media"])
            start = info["startFrame"] + self.state["faults"].get("late_by", 0)
            count = info["endFrame"] - info["startFrame"] + 1 - self.state["faults"].get("short", 0)
            rate = float(source["fps"])
            number = self.new("s")
            self.state["clips"][number] = {
                **source, "usage": 0, "frames": count, "flags": [],
                "tc": _timecode(_frames(source["tc"], rate) + start, rate, source["tc"])}
            folder["clips"].append(number)
            made.append(self.handle("MediaPoolItem", number))
            if self.fault("leak") == "AddItemListToMediaPool":
                source["color"] = "Orange"
        return made

    def MediaPool_AppendToTimeline(self, _, infos):
        target = "t2" if self.fault("appends_elsewhere") else self.state["current"]
        timeline, added = self.timeline(target), []
        for info in infos:
            source = info["mediaPoolItem"]._number
            end = max(clip["end"] for *_, clip in self.clips(timeline))
            clip = _clip(self.new("i"), self.state["clips"][source]["name"], end, end + 24, source, [])
            timeline["tracks"]["video"][0]["clips"].append(clip)
            added.append(self.handle("TimelineItem", clip["id"]))
            self.state["clips"][source]["usage"] += 1
        return added

    def MediaPool_DeleteTimelines(self, _, timelines):
        if self.fault("cannot_delete"):
            return False
        for number in [timeline._number for timeline in timelines]:
            entry = self.timeline(number)["entry"]
            for *_, clip in self.clips(self.timeline(number)):
                self.state["clips"][clip["source"]]["usage"] -= 0 if self.fault("usage_stuck") else 1
            self.state["timelines"] = [t for t in self.state["timelines"] if t["id"] != number]
            del self.state["clips"][entry]
            for folder in self.state["bins"].values():
                folder["clips"] = [clip for clip in folder["clips"] if clip != entry]
        here = self.timeline(self.state["current"])
        if self.fault("playhead_jumps"):
            here["playhead"] = "01:00:00:00"
        elif here["playhead"] > "01:00:08:07":  # as in the real Resolve
            here["playhead"] = "01:00:08:07"
        return True

    def Folder_GetName(self, number):
        return self.state["bins"][number]["name"]

    def Folder_GetUniqueId(self, number):
        return number

    def Folder_GetClipList(self, number):
        return [self.handle("MediaPoolItem", clip) for clip in self.state["bins"][number]["clips"]]

    def Folder_GetSubFolderList(self, number):
        return [self.handle("Folder", item) for item in self.state["bins"][number]["bins"]]

    def MediaPoolItem_GetUniqueId(self, number):
        return number

    def MediaPoolItem_GetName(self, number):
        return self.state["clips"][number]["name"]

    def MediaPoolItem_GetClipColor(self, number):
        return self.state["clips"][number]["color"]

    def MediaPoolItem_GetFlagList(self, number):
        return self.state["clips"][number]["flags"]

    def MediaPoolItem_GetMarkers(self, number):
        return {}

    def MediaPoolItem_GetClipProperty(self, number, name=None):
        clip = self.state["clips"][number]
        found = {"Usage": str(clip["usage"]), "FPS": clip.get("fps", "24")}
        if "type" in clip:
            found.update({"File Path": clip["path"], "Type": clip["type"], "Start TC": clip["tc"],
                          "Frames": str(clip["frames"]), "Online Status": clip["online"]})
        return found.get(name, "") if name else found

    # Timeline
    def Timeline_GetUniqueId(self, number):
        return number

    def Timeline_GetName(self, number):
        return self.timeline(number)["name"]

    def Timeline_GetMediaPoolItem(self, number):
        return self.handle("MediaPoolItem", self.timeline(number)["entry"])

    def Timeline_GetMarkInOut(self, number):
        return self.timeline(number).get("marks") or {}

    def Timeline_GetSettings(self, number):
        return {"timelineFrameRate": 24.0}

    def Timeline_GetStartTimecode(self, number):
        return "01:00:00:00"

    def Timeline_GetStartFrame(self, number):
        return 86400

    def Timeline_GetEndFrame(self, number):
        return max([clip["end"] for *_, clip in self.clips(self.timeline(number))], default=86400)

    def Timeline_GetCurrentTimecode(self, number):
        return self.timeline(number)["playhead"]

    def Timeline_SetCurrentTimecode(self, number, timecode):
        self.timeline(number)["playhead"] = timecode
        return True

    def Timeline_GetMarkers(self, number):
        return {int(frame): marker for frame, marker in self.timeline(number)["markers"].items()}

    def Timeline_AddMarker(self, number, frame, color, name, note, duration, custom=None):
        targets = [number] + (["t1"] if self.fault("leak") == "AddMarker" else [])
        if self.fault("refuse") == "AddMarker" or str(frame) in self.timeline(number)["markers"]:
            return False
        for target in targets:
            self.timeline(target)["markers"][str(frame)] = {
                "color": color, "name": name, "note": note, "duration": duration,
                "customData": custom or ""}
        return True

    def Timeline_UpdateMarkerCustomData(self, number, frame, custom):
        self.timeline(number)["markers"][str(frame)]["customData"] = custom
        return True

    def Timeline_DeleteMarkerByCustomData(self, number, custom):
        markers = self.timeline(number)["markers"]
        found = [frame for frame, marker in markers.items() if marker["customData"] == custom]
        for frame in found[:1]:
            del markers[frame]
        return bool(found)

    def Timeline_GetTrackSubType(self, number, kind, track):
        return "" if kind == "video" else "stereo"

    def Timeline_DeleteTrack(self, number, kind, track):
        for clip in self.timeline(number)["tracks"][kind].pop(track - 1)["clips"]:
            self.state["clips"][clip["source"]]["usage"] -= 1
        return True

    def Timeline_GetTrackCount(self, number, kind):
        return len(self.timeline(number)["tracks"][kind])

    def Timeline_AddTrack(self, number, kind):
        tracks = self.timeline(number)["tracks"][kind]
        tracks.append(_track(f"{kind.title()} {len(tracks) + 1}"))
        return True

    def Timeline_GetTrackName(self, number, kind, track):
        return self.timeline(number)["tracks"][kind][track - 1]["name"]

    def Timeline_SetTrackName(self, number, kind, track, name):
        self.timeline(number)["tracks"][kind][track - 1]["name"] = name
        return True

    def Timeline_GetIsTrackEnabled(self, number, kind, track):
        return self.timeline(number)["tracks"][kind][track - 1]["enabled"]

    def Timeline_SetTrackEnable(self, number, kind, track, enabled):
        self.timeline(number)["tracks"][kind][track - 1]["enabled"] = enabled
        return True

    def Timeline_GetIsTrackLocked(self, number, kind, track):
        return self.timeline(number)["tracks"][kind][track - 1].get("locked", False)

    def Timeline_SetTrackLock(self, number, kind, track, locked):
        self.timeline(number)["tracks"][kind][track - 1]["locked"] = locked
        return True

    def Timeline_DeleteMarkersByColor(self, number, color):
        markers = self.timeline(number)["markers"]
        found = [frame for frame, marker in markers.items() if color in ("All", marker["color"])]
        for frame in found:
            del markers[frame]
        return bool(found)

    def Timeline_GetItemListInTrack(self, number, kind, track):
        if not 0 < track <= len(self.timeline(number)["tracks"][kind]):
            return None  # as in the real Resolve
        return [self.handle("TimelineItem", clip["id"])
                for clip in self.timeline(number)["tracks"][kind][track - 1]["clips"]]

    def Timeline_DeleteClips(self, number, items, ripple=False):
        gone = {item._number for item in items}
        for number_ in gone:
            self.state["clips"][self.clip(number_)[4]["source"]]["usage"] -= 1
        for *_, track, _clip_ in list(self.clips(self.timeline(number))):
            track["clips"] = [clip for clip in track["clips"] if clip["id"] not in gone]
        return True

    def Timeline_DuplicateTimeline(self, number, name):
        if self.fault("duplicate") == "none":
            return None
        made = copy.deepcopy(self.timeline(number))
        made.update(id=self.new("t"), entry=self.new("e"), name=name, playhead="01:00:00:00")
        renamed = {clip["id"]: self.new("i") for *_, clip in self.clips(made)}
        for *_, clip in self.clips(made):
            clip["id"] = renamed[clip["id"]]
            clip["linked"] = [renamed[other] for other in clip["linked"]]
            self.state["clips"][clip["source"]]["usage"] += 1
        if self.fault("duplicate") == "short":
            made["tracks"]["video"][0]["clips"].pop()
        self.state["timelines"].insert(0, made)
        self.state["clips"][made["entry"]] = {"name": name, "color": "", "flags": [], "usage": 0}
        self.state["bins"]["b1"]["clips"].insert(0, made["entry"])
        return self.handle("Timeline", made["id"])

    # Clips of the timeline
    def TimelineItem_GetUniqueId(self, number):
        return number

    def TimelineItem_GetName(self, number):
        return self.clip(number)[4]["name"]

    def TimelineItem_GetType(self, number):
        _, kind, *_, clip = self.clip(number)
        return clip.get("shape", kind)

    def TimelineItem_GetSpeed(self, number):
        return {"Percentage": self.clip(number)[4].get("speed", 100.0)}

    def TimelineItem_GetSourceStartFrame(self, number):
        return self.clip(number)[4].get("from", 0)

    def TimelineItem_GetSourceEndFrame(self, number):
        clip = self.clip(number)[4]
        return clip.get("to", clip["end"] - clip["start"])

    def TimelineItem_GetStart(self, number):
        return self.clip(number)[4]["start"]

    def TimelineItem_GetEnd(self, number):
        return self.clip(number)[4]["end"]

    def TimelineItem_GetDuration(self, number):
        clip = self.clip(number)[4]
        return clip["end"] - clip["start"]

    def TimelineItem_GetTrackTypeAndIndex(self, number):
        return list(self.clip(number)[1:3])

    def TimelineItem_GetClipEnabled(self, number):
        return self.clip(number)[4]["enabled"]

    def TimelineItem_SetClipEnabled(self, number, enabled):
        self.clip(number)[4]["enabled"] = enabled
        return True

    def TimelineItem_GetClipColor(self, number):
        return self.clip(number)[4]["color"]

    def TimelineItem_SetClipColor(self, number, color):
        clip = self.clip(number)[4]
        clip["color"] = color
        if self.fault("leak") == "SetClipColor":
            self.state["clips"][clip["source"]]["color"] = color
        return True

    def TimelineItem_GetFlagList(self, number):  # really shared with the clip in the bin
        return self.state["clips"][self.clip(number)[4]["source"]]["flags"]

    def TimelineItem_AddFlag(self, number, color):
        self.state["clips"][self.clip(number)[4]["source"]]["flags"].append(color)
        return True

    def TimelineItem_GetMarkers(self, number):
        return self.clip(number)[4]["markers"]

    def TimelineItem_GetProperties(self, number):
        timeline, kind, *_, clip = self.clip(number)
        # As in the real Resolve: these values only exist while the timeline is open.
        audio = {"AudioVoiceIsolationAmount": clip.get("isolation", 0)} \
            if kind == "audio" and timeline["id"] == self.state["current"] else {}
        return {**clip["props"], **audio}

    def TimelineItem_SetProperties(self, number, values):
        clip = self.clip(number)[4]
        if "AudioVoiceIsolationAmount" in values:
            clip["isolation"] = values["AudioVoiceIsolationAmount"]
        clip["props"].update({name: value for name, value in values.items()
                              if not name.startswith("Audio")})
        return True

    def TimelineItem_GetLinkedItems(self, number):
        exists = {clip["id"] for *_, clip in self.clips(self.clip(number)[0])}
        return [self.handle("TimelineItem", other) for other in self.clip(number)[4]["linked"]
                if other in exists]

    def TimelineItem_GetMediaPoolItem(self, number):
        source = self.clip(number)[4]["source"]
        return self.handle("MediaPoolItem", source) if source else None

    def TimelineItem_SetEnd(self, number, end, precise=None, linked=None):
        for other in [number] + (self.clip(number)[4]["linked"] if linked else []):
            self.clip(other)[4]["end"] = end
        return True

    def TimelineItem_SetPosition(self, number, position, linked=None, precise=None):
        for other in [number] + (self.clip(number)[4]["linked"] if linked else []):
            clip = self.clip(other)[4]
            clip["end"] += position["startFrame"] - clip["start"]
            clip["start"] = position["startFrame"]
        return True


def prove(names=None):
    """Pretend that the live test was done: for every candidate, or for these."""
    for key, found in list(testrun_rules.CANDIDATES.items()):
        if names is None or key[1] in names:
            testrun_rules.CANDIDATES[key] = testrun_rules.Candidate(found.effects, "fake")


def prove_adds(proven="fake"):
    for key in realrun_rules.ADDS_ONLY:
        realrun_rules.ADDS_ONLY[key] = proven


def connect(job):
    print("noise from Resolve's library")
    return Studio(os.environ["FAKE_STUDIO"]).resolve()


PREVIEW = (sys.executable, "-m", "tests.fake_studio", "preview")
TESTRUN = (sys.executable, "-m", "tests.fake_studio", "testrun")
REALRUN = (sys.executable, "-m", "tests.fake_studio", "realrun")

if __name__ == "__main__":
    if sys.argv[1] == "preview":
        from script_assistant.preview_child import main
    elif sys.argv[1] == "realrun":
        from script_assistant.realrun_child import main
        if os.environ.get("FAKE_PROVEN", "1") == "1":
            prove_adds()
        else:
            prove_adds("")  # as before the live tests
    else:
        from script_assistant.testrun_child import main
        if os.environ.get("FAKE_PROVEN", "1") == "1":
            prove()
    main(connect)
