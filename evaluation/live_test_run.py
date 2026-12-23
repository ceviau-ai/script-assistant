"""Prove in Resolve what a test run changes. Only for a project named PREVIEW_TEST.

python3 -m evaluation.live_test_run              list the steps, and touch nothing
python3 -m evaluation.live_test_run copy         step 1: a copy, and a script that changes nothing
python3 -m evaluation.live_test_run marker       step 2: one timeline marker
python3 -m evaluation.live_test_run SetTrackName one function, see the list

THIS REALLY CHANGES THE OPEN PROJECT: it adds a copy of the open timeline, then deletes it. Only
start it when the owner of the project has agreed. One step at a time, in the order of the list.

Each step compares the whole project before the test, after it, and after the deletion of the
copy. A function is only proven if its effect is seen on the copy, and nowhere else. Read what
changed on the copy: "CLEAN" does not know what the function should do. The result is then written
by hand in "proven", in script_assistant/testrun_rules.py.

It ends with 0 if clean, 1 if nothing is proven, and 3 if something changed outside the copy or was
not put back. After a 3, do not start another step: look at the project first.
"""

import sys

from evaluation.live_preview import open_project
from script_assistant.api_index import index_state, load_index
from script_assistant.config import load_config
from script_assistant.preview import module_paths
from script_assistant.preview_child import connect
from script_assistant.snapshot import read_rest
from script_assistant.station import delete_copy, test_run
from script_assistant.testrun_compare import compare_rest
from script_assistant.testrun_report import after_deletion, report
from script_assistant.testrun_rules import CANDIDATES, THROWAWAY

START = '''import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
if not project:
    sys.exit("No project is open")
timeline = project.GetCurrentTimeline()
if not timeline:
    sys.exit("No timeline is open")
'''
CLIPS = START + '''clips = timeline.GetItemListInTrack("video", 1) or []
if not clips:
    sys.exit("NEEDS: a clip on video track 1")
clip = clips[0]
last = clips[-1]
if not clip or not last:
    sys.exit("NEEDS: a clip on video track 1")
'''
MARKED = START + '''frames = list(timeline.GetMarkers() or {})
if not frames:
    sys.exit("NEEDS: a marker on the timeline")
frame = int(frames[0])
'''
LINKED = CLIPS + '''linked = last.GetLinkedItems() or []
if not linked:
    sys.exit("NEEDS: linked audio on the last clip of video track 1")
sound = linked[0]
if not sound:
    sys.exit("NEEDS: linked audio on the last clip of video track 1")
'''
SOURCE = CLIPS + '''pool = project.GetMediaPool()
source = clip.GetMediaPoolItem()
if not pool or not source:
    sys.exit("NEEDS: a source clip for the first clip of video track 1")
'''
# Two markers, so that a deletion leaves something to see: only one of them must be left.
TWO = [f'last.AddMarker({frame}, "{color}", "TEST RUN {frame}", "", 1, "TEST {frame}")'
       for frame, color in ((1, "Pink"), (3, "Blue"))]


def script(start, *changes):
    return start + "if not DRY_RUN:\n" + "".join(f"    {change}\n" for change in changes)


# In this order. {name: (what it does, the function that it proves or None, the script)}
STEPS = {
    "copy": ("A copy with no change at all", None, START),
    "marker": ("One timeline marker", ("Timeline", "AddMarker"), script(
        START, 'timeline.AddMarker(1, "Pink", "TEST RUN", "Added by the live test", 1)')),
    "SetTrackName": ("Rename video track 1", ("Timeline", "SetTrackName"), script(
        START, 'timeline.SetTrackName("video", 1, "TEST RUN")')),
    "SetTrackEnable": ("Disable video track 1", ("Timeline", "SetTrackEnable"), script(
        START, 'timeline.SetTrackEnable("video", 1, False)')),
    "SetTrackLock": ("Lock video track 1", ("Timeline", "SetTrackLock"), script(
        START, 'timeline.SetTrackLock("video", 1, True)')),
    "AddTrack": ("Add a video track", ("Timeline", "AddTrack"), script(
        START, 'timeline.AddTrack("video")')),
    "DeleteTrack": ("Delete video track 1", ("Timeline", "DeleteTrack"), script(
        START, 'timeline.DeleteTrack("video", 1)')),
    "UpdateMarkerCustomData": (
        "Change the hidden data of a timeline marker", ("Timeline", "UpdateMarkerCustomData"),
        script(MARKED, 'timeline.UpdateMarkerCustomData(frame, "TEST RUN")')),
    "DeleteMarkerAtFrame": ("Delete a timeline marker", ("Timeline", "DeleteMarkerAtFrame"), script(
        MARKED, "timeline.DeleteMarkerAtFrame(frame)")),
    "DeleteMarkersByColor": (
        "Delete all the timeline markers", ("Timeline", "DeleteMarkersByColor"),
        script(MARKED, 'timeline.DeleteMarkersByColor("All")')),
    "DeleteMarkerByCustomData": (
        "Delete a timeline marker by its hidden data", ("Timeline", "DeleteMarkerByCustomData"),
        script(MARKED, 'timeline.UpdateMarkerCustomData(frame, "TEST RUN")',
               'timeline.DeleteMarkerByCustomData("TEST RUN")')),
    "clip.AddMarker": ("One marker on a clip", ("TimelineItem", "AddMarker"), script(
        CLIPS, TWO[0])),
    "clip.UpdateMarkerCustomData": (
        "Change the hidden data of a clip marker", ("TimelineItem", "UpdateMarkerCustomData"),
        script(CLIPS, TWO[0], 'last.UpdateMarkerCustomData(1, "CHANGED")')),
    "clip.DeleteMarkerAtFrame": (
        "Add two clip markers, delete the pink one", ("TimelineItem", "DeleteMarkerAtFrame"),
        script(CLIPS, *TWO, "last.DeleteMarkerAtFrame(1)")),
    "clip.DeleteMarkersByColor": (
        "Add two clip markers, delete the pink one", ("TimelineItem", "DeleteMarkersByColor"),
        script(CLIPS, *TWO, 'last.DeleteMarkersByColor("Pink")')),
    "clip.DeleteMarkerByCustomData": (
        "Add two clip markers, delete the pink one", ("TimelineItem", "DeleteMarkerByCustomData"),
        script(CLIPS, *TWO, 'last.DeleteMarkerByCustomData("TEST 1")')),
    "SetClipEnabled": ("Disable a clip", ("TimelineItem", "SetClipEnabled"), script(
        CLIPS, "last.SetClipEnabled(False)")),
    "SetClipColor": ("Color a clip", ("TimelineItem", "SetClipColor"), script(
        CLIPS, 'last.SetClipColor("Lime")')),
    "ClearClipColor": (
        "Color the first and last clips, then clear the last", ("TimelineItem", "ClearClipColor"),
        script(CLIPS, 'clip.SetClipColor("Lime")', 'last.SetClipColor("Lime")',
               "last.ClearClipColor()")),
    "SetProperties": ("Rotate a clip", ("TimelineItem", "SetProperties"), script(
        CLIPS, 'last.SetProperties({"RotationAngle": 5.0})')),
    "SetProperties.audio": (
        "Volume and Voice Isolation of a sound", ("TimelineItem", "SetProperties"), script(
            LINKED, 'sound.SetProperties({"AudioVolume": -6.0, "AudioVoiceIsolationEnabled": True})')),
    "SetFades": ("Fade a clip in", ("TimelineItem", "SetFades"), script(
        CLIPS, 'last.SetFades({"FadeIn": 5, "FadeOut": 0})')),
    # The clip with linked audio. The report says what happened to its audio.
    "SetStart": ("Trim the start of the last clip", ("TimelineItem", "SetStart"), script(
        LINKED + "frame = last.GetStart() + 5\n", "last.SetStart(frame)")),
    "SetEnd": ("Trim the end of the last clip", ("TimelineItem", "SetEnd"), script(
        LINKED + "frame = last.GetEnd() - 5\n", "last.SetEnd(frame)")),
    "SetLeftOffset": (
        "Trim the last clip by its start handle", ("TimelineItem", "SetLeftOffset"), script(
            LINKED + "frame = last.GetLeftOffset() + 5\n", "last.SetLeftOffset(frame)")),
    "SetRightOffset": (
        "Trim the last clip by its end handle", ("TimelineItem", "SetRightOffset"), script(
            LINKED + "frame = last.GetRightOffset() + 5\n", "last.SetRightOffset(frame)")),
    "SetPosition": ("Move the last clip later", ("TimelineItem", "SetPosition"), script(
        LINKED + "frame = last.GetStart() + 24\n", 'last.SetPosition({"startFrame": frame})')),
    "MoveItems": ("Move the last clip later, from the timeline", ("Timeline", "MoveItems"), script(
        LINKED + "frame = last.GetStart() + 24\n",
        'timeline.MoveItems([last], {"startFrame": frame})')),
    "SetClipsLinked": ("Unlink the last clip from its audio", ("Timeline", "SetClipsLinked"),
                       script(LINKED, "timeline.SetClipsLinked([last, sound], False)")),
    "DeleteClips": ("Delete the last clip", ("Timeline", "DeleteClips"), script(
        LINKED, "timeline.DeleteClips([last], False)")),
    "DeleteGaps": ("Close the gaps (needs a gap)", ("Timeline", "DeleteGaps"), script(
        START, "timeline.DeleteGaps()")),
    "AppendToTimeline": ("Add a clip at the end", ("MediaPool", "AppendToTimeline"), script(
        SOURCE, 'pool.AppendToTimeline([{"mediaPoolItem": source}])')),
}


STOP = "STOP: "  # what changes the project outside the copy, or is not put back


def verdict(run, function):
    """Why this run proves nothing, or [] if it does."""
    problems = []
    if not run.duplicating:
        return ["it was refused before the copy"]
    if not run.back:
        problems.append(STOP + "Resolve did not go back to the original timeline")
    if run.result is None or run.result["copy"] is None:
        return [*problems, STOP + "there is no comparison"]
    if run.result["rest"]["changes"]:
        problems.append(STOP + "something changed outside the copy")
    if not run.finished or run.exit or run.failed:
        problems.append("the script did not reach its end")
    if not run.result["matches"]:
        problems.append("it does not match the preview")
    if run.result["unseen"]:
        problems.append("Resolve said yes, but no effect was seen on the copy")
    if function and not any((change["owner"], change["name"]) == function
                            and change["state"] == "done" for change in run.changes):
        problems.append("the function was not run")
    return problems


def different(old, new):
    """Only what differs, for two dicts."""
    if isinstance(old, dict) and isinstance(new, dict):
        keys = [key for key in {**old, **new} if old.get(key) != new.get(key)]
        old, new = ({key: values.get(key) for key in keys} for values in (old, new))
    return f"{old} -> {new}"


def run_step(config, index, real, name):
    """Run one step, delete its copy, and return what is wrong."""
    title, function, source = STEPS[name]

    def whole_project():
        gate, _ = open_project(index, real)  # checks the name of the project each time
        return read_rest(gate, gate.look(gate.look_resolve(), "GetCurrentProject"))

    print(f"=== {name}: {title} ===", flush=True)
    before = whole_project()
    print(f"{len(before['values'])} values read before.", flush=True)
    run = test_run(config, index, source, title, throwaway=True)
    print(report(run, index, config.language) + "\n")
    for change in (run.result or {}).get("copy") and run.result["copy"]["clips"] or []:
        about = run.copy_before["names"][change["id"]]
        print(f"  raw: {about['track']} {about['start']} {change['read']}: "
              f"{different(change['old'], change['new'])}")
    for change in (run.result or {}).get("copy") and run.result["copy"]["timeline"] or []:
        print(f"  raw: timeline {change['read']}: {different(change['old'], change['new'])}")
    problems, playhead = verdict(run, function), None
    if run.has_copy and run.copy_id and run.back:
        answer = delete_copy(config, index, run)
        print(f"Deletion of the copy: {answer['status']} {answer.get('code', '')}".rstrip())
        if answer["status"] != "deleted":
            problems.append(f"{STOP}the copy was not deleted: look for {run.copy_name}")
        else:
            playhead = answer["playhead"]
            run.deletion = {"usage": answer["usage"], "playhead": playhead}
            for fact in after_deletion(run, config.language):
                print(("[ok] " if fact["ok"] else "[NO] ") + fact["text"])
                if not fact["ok"]:
                    problems.append(STOP + "a check after the deletion failed")
    elif run.has_copy:
        problems.append(f"{STOP}the copy was not deleted: look for {run.copy_name}")
    left = compare_rest(before, whole_project(), None, None, playhead)
    print(f"{left['count']} values compared after the deletion: "
          f"{len(left['changes'] + left['usage'])} different.")
    for change in left["changes"] + left["usage"]:
        print(f"  still different: {change}")
    if left["changes"] or left["usage"]:
        problems.append(STOP + "after the deletion, the project is not as it was before")
    return problems


def main(names=None):
    names = sys.argv[1:] if names is None else names
    if len(names) != 1 or names[0] not in STEPS:
        for number, (name, (title, function, _)) in enumerate(STEPS.items(), 1):
            done = CANDIDATES[function].proven if function else ""
            print(f"{number:>2}. {name:<30} {title}{f'  [proven: {done}]' if done else ''}")
        sys.exit("\nGive the name of one step. Nothing was run." if not names or len(names) > 1
                 else f"\nThere is no step {names[0]!r}. Nothing was run.")
    config = load_config()
    index = load_index(config)
    if index_state(config, index) != "current":
        sys.exit("Rebuild the API index first: python3 -m script_assistant index")
    real = connect(module_paths(config))
    if real is None:
        sys.exit("Resolve does not answer. Is it open, with External scripting set to Local?")
    problems = run_step(config, index, real, names[0])
    if problems:
        print("\nNOT PROVEN: " + "; ".join(problems))
        sys.exit(3 if any(problem.startswith(STOP) for problem in problems) else 1)
    print(f"\nCLEAN in {THROWAWAY}, Resolve {index.get('resolve_version')}: only the copy changed. "
          "Is it the change that was asked for?")


if __name__ == "__main__":
    main()
