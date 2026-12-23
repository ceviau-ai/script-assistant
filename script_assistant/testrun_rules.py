"""What a test run may send to Resolve. Anything else is refused.

A copy of a timeline does not protect everything: what a clip of the timeline shares with its
source clip in the bin would change in every timeline. Resolve's documentation does not say what
is shared. So a function is only allowed after a live test proved, in a throwaway project, that
it changes the copy and nothing else: see evaluation/live_test_run.py.
"""

import ast
from dataclasses import dataclass

from .checker_rules import RESOLVE_MODULE
from .preview_rules import CHANGES, READ_ONLY

THROWAWAY = "PREVIEW_TEST"  # the only project where a function that is not proven can be tried


@dataclass(frozen=True)
class Candidate:
    """effects: what this function may change on the copy, as the names of the reads that show it.

    proven: the date and the Resolve version of the live test, or "" if it was not done.
    """
    effects: frozenset
    proven: str = ""


# What moves or disappears when clips of the timeline change place
_PLACES = ("GetStart GetEnd GetLeftOffset GetRightOffset GetSourceStartFrame GetSourceEndFrame "
           "GetEndFrame GetItemListInTrack GetTrackTypeAndIndex")
_TRACKS = "GetTrackCount GetTrackName GetIsTrackEnabled GetIsTrackLocked GetTrackSubType"
_REMOVED = f"items GetLinkedItems {_PLACES}"  # "items": a clip appears or disappears

LIVE = "2026-12-23, Resolve 21.2.1"

# {(object, function): Candidate}. Only fill in "proven" from the result of the live test.
# SetClipsLinked was tested on the same day, and is still refused: the video clip also lost the
# PitchCorrection value of GetSpeed, and nobody knows yet if that matters.
CANDIDATES = {key: Candidate(frozenset(effects.split()), proven) for key, effects, proven in (
    # Timeline
    (("Timeline", "AddMarker"), "GetMarkers", LIVE),
    (("Timeline", "DeleteMarkersByColor"), "GetMarkers", LIVE),
    (("Timeline", "DeleteMarkerAtFrame"), "GetMarkers", LIVE),
    (("Timeline", "DeleteMarkerByCustomData"), "GetMarkers", LIVE),
    (("Timeline", "UpdateMarkerCustomData"), "GetMarkers", LIVE),
    (("Timeline", "AddTrack"), _TRACKS + " GetItemListInTrack GetTrackTypeAndIndex", LIVE),
    (("Timeline", "DeleteTrack"), f"{_TRACKS} {_REMOVED}", LIVE),
    (("Timeline", "SetTrackName"), "GetTrackName", LIVE),
    (("Timeline", "SetTrackEnable"), "GetIsTrackEnabled", LIVE),
    (("Timeline", "SetTrackLock"), "GetIsTrackLocked", LIVE),
    (("Timeline", "DeleteClips"), _REMOVED, LIVE),
    (("Timeline", "DeleteGaps"), _PLACES, LIVE),
    (("Timeline", "MoveItems"), _REMOVED, LIVE),
    (("Timeline", "SetClipsLinked"), "GetLinkedItems", ""),
    # Clips of the timeline
    (("TimelineItem", "AddMarker"), "GetMarkers", LIVE),
    (("TimelineItem", "DeleteMarkersByColor"), "GetMarkers", LIVE),
    (("TimelineItem", "DeleteMarkerAtFrame"), "GetMarkers", LIVE),
    (("TimelineItem", "DeleteMarkerByCustomData"), "GetMarkers", LIVE),
    (("TimelineItem", "UpdateMarkerCustomData"), "GetMarkers", LIVE),
    (("TimelineItem", "SetClipEnabled"), "GetClipEnabled", LIVE),
    (("TimelineItem", "SetClipColor"), "GetClipColor", LIVE),
    (("TimelineItem", "ClearClipColor"), "GetClipColor", LIVE),
    (("TimelineItem", "SetProperties"), "GetProperties", LIVE),
    (("TimelineItem", "SetFades"), "GetFades GetProperties", LIVE),
    (("TimelineItem", "SetStart"), _REMOVED, LIVE),
    (("TimelineItem", "SetEnd"), _REMOVED, LIVE),
    (("TimelineItem", "SetLeftOffset"), _REMOVED, LIVE),
    (("TimelineItem", "SetRightOffset"), _REMOVED, LIVE),
    (("TimelineItem", "SetPosition"), _REMOVED, LIVE),
    # Adds clips to the current timeline, so the tool checks where they really went
    (("MediaPool", "AppendToTimeline"), f"{_TRACKS} {_REMOVED}", LIVE),
)}

# Why a function is refused, for the message. Anything that is not here is "not reviewed".
SHARED = frozenset((
    "AddFlag ClearFlags SetLUT SetCDL AddVersion LoadVersionByName DeleteVersionByName "
    "RenameVersionByName CopyGrades CopyAttributes ApplyGradeFromDRX ApplyArriCdlLut "
    "ApplyAutoColor SetAutoColorEnabled ClearAutoColor ResetAllGrades SetNodeLabel SetNodeColor "
    "SetNodeEnabled SetNodeCacheMode ResetAllNodeColors AssignToColorGroup RemoveFromColorGroup "
    "AddColorGroup DeleteColorGroup").split())
SWITCHES_AWAY = frozenset((
    "SetCurrentTimeline DuplicateTimeline CreateEmptyTimeline CreateTimelineFromClips "
    "ImportTimelineFromFile DeleteTimelines ConvertTimelineToStereo LoadProject CreateProject "
    "CloseProject ImportProject ImportCloudProject RestoreProject DeleteProject SaveProject "
    "SetCurrentProjectLibrary LoadCloudProject CreateCloudProject RestoreCloudProject "
    "ArchiveProject ExportProject Quit").split())
OUTSIDE = frozenset((
    "SetSettings SetClipProperty SetMetadata SetThirdPartyMetadata AddSubFolder DeleteFolders "
    "MoveClips MoveFolders SetCurrentFolder ImportMedia AddItemListToMediaPool RelinkClips "
    "UnlinkClips LinkProxyMedia UnlinkProxyMedia ReplaceClip ReplaceClipPreserveSubClip "
    "CreateCompoundClip CreateFusionClip CreateMulticamClip GrabStill GrabAllStills "
    "TranscribeAudio ClearTranscription SetTranscription SetStartTimecode").split())


def why_refused(owner, name):
    """The reason, as a key of the text, or "" if it is on the list, proven or not."""
    if (owner, name) in CANDIDATES:
        return ""
    if owner in ("MediaPoolItem", "Folder", "Project", "ProjectManager", "PhotoAlbum",
                 "PhotoAlbumItem") and name not in SWITCHES_AWAY:
        return "outside"
    return ("shared" if name in SHARED else "switches" if name in SWITCHES_AWAY else
            "outside" if name in OUTSIDE else "not_reviewed")


def allowed(owner, name, throwaway=False):
    """throwaway: also what is not proven yet. Only the live test asks for it."""
    found = CANDIDATES.get((owner, name))
    return found is not None and (bool(found.proven) or throwaway)


def ripple(owner, name, args):
    """Is this a ripple deletion? It was never tested, so it is refused. args are as recorded.

    Anything but False counts, also a value that is not known.
    """
    return (owner, name) == ("Timeline", "DeleteClips") and len(args) > 1 \
        and args[1] != {"value": False}


def _connections(tree):
    """The "scriptapp" of each DaVinciResolveScript.scriptapp("Resolve"), in exactly this form.

    It changes nothing, and the process gives the script a stand-in: see make_globals().
    """
    names = {alias.asname or alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
             for alias in node.names if alias.name == RESOLVE_MODULE}
    return {node.func for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "scriptapp" and isinstance(node.func.value, ast.Name)
            and node.func.value.id in names and not node.keywords and len(node.args) == 1
            and isinstance(node.args[0], ast.Constant) and node.args[0].value == "Resolve"}


def refused_in_code(source, index, throwaway=False):
    """[{"line", "name", "why"}] of the functions that no object may use in a test run.

    It reads the names in the whole script, also in a part that the preview did not reach. A name
    that one object may use passes here: the preview and the gate then check the object.
    """
    known = {function["name"] for function in index["functions"]} | CHANGES
    reads = frozenset().union(*READ_ONLY.values())
    tree = ast.parse(source)
    connections = _connections(tree)
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and not throwaway \
                and node.func.attr == "DeleteClips" and len(node.args) > 1 \
                and isinstance(node.args[1], ast.Constant) and node.args[1].value:
            found["ripple"] = {"line": node.lineno, "name": "DeleteClips", "why": "ripple"}
        if not isinstance(node, ast.Attribute) or node.attr not in known or node.attr in reads \
                or node in connections:
            continue
        owners = [owner for owner, name in CANDIDATES if name == node.attr]
        if any(allowed(owner, node.attr, throwaway) for owner in owners):
            continue
        why = "not_proven" if owners else why_refused("", node.attr)
        found.setdefault(node.attr, {"line": node.lineno, "name": node.attr, "why": why})
    return sorted(found.values(), key=lambda entry: entry["line"])


def refused_in_preview(changes, timeline_id, throwaway=False):
    """The same, from the real calls of a preview: on this object, and in this timeline."""
    found = {}
    for change in changes:
        owner, name = change["owner"], change["name"]
        why = why_refused(owner, name)
        if not why and not allowed(owner, name, throwaway):
            why = "not_proven"
        if not why and not throwaway and ripple(owner, name, change["args"]):
            why = "ripple"
        if not why and owner != "MediaPool" and change["root"] != timeline_id:
            why = "other_timeline"
        if why:
            found.setdefault((owner, name, why), {
                "line": change["line"], "name": f"{owner}.{name}", "why": why})
    return sorted(found.values(), key=lambda entry: entry["line"])
