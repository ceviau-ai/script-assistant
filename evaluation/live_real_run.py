"""Prove in Resolve what a real run adds. Only for a project named PREVIEW_TEST.

python3 -m evaluation.live_real_run          list the steps, and touch nothing
python3 -m evaluation.live_real_run read     what Resolve answers about the open timeline
python3 -m evaluation.live_real_run one      one subclip of 10 frames in a new bin, then the undo
python3 -m evaluation.live_real_run script   the subclip script between In and Out. It stays
python3 -m evaluation.live_real_run undo     remove what "script" added

"read" changes nothing. THE OTHERS REALLY CHANGE THE OPEN PROJECT. Only start one when the owner of
the project has agreed, one at a time, in this order. The project is never saved.

After "script", look at the pictures: the first and last image of each subclip must be the ones of
the timeline, with the same source timecode. The tool compares timecodes, not pictures. The result
is then written by hand in ADDS_ONLY, in script_assistant/realrun_rules.py.

It ends with 0 if clean, 1 if nothing is proven, and 3 if something else changed or was not removed.
After a 3, do not start another step: look at the project first.
"""

import json
import sys
import time
from pathlib import Path

from evaluation.live_preview import open_project
from script_assistant.api_index import index_state, load_index
from script_assistant.config import load_config
from script_assistant.preview import module_paths
from script_assistant.preview_child import connect
from script_assistant.realrun_report import report
from script_assistant.realrun_rules import ADDS_ONLY
from script_assistant.snapshot import read_rest
from script_assistant.station import RealRun, prepare, real_run, undo_run
from script_assistant.testrun_compare import compare_rest
from script_assistant.testrun_rules import THROWAWAY

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "subclips_in_out.py"
KEPT = "live_real_run.json"  # in the data folder: the last "script", for "undo"
ONE = '''import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("No timeline is open")
clips = timeline.GetItemListInTrack("video", 1) or []
item = clips[0] if clips else None
clip = item.GetMediaPoolItem() if item else None
pool, storage = project.GetMediaPool(), resolve.GetMediaStorage()
root = pool.GetRootFolder()
if not item or not clip or not root:
    sys.exit("NEEDS: a clip with a file, first on video track 1")
path = clip.GetClipProperty("File Path")
first = item.GetSourceStartFrame()
if not DRY_RUN:
    new_bin = pool.AddSubFolder(root, "LIVE TEST")
    if not new_bin:
        sys.exit("No bin")
    pool.SetCurrentFolder(new_bin)
    storage.AddItemListToMediaPool(
        [{"media": path, "startFrame": first, "endFrame": first + 9}])
'''
STEPS = {"read": "What Resolve answers about the open timeline. Changes nothing",
         "one": "One subclip of 10 frames in a new bin, then the undo",
         "script": "The subclip script between In and Out. What it adds stays",
         "undo": 'Remove what "script" added'}
STOP = "STOP: "
SOURCE = ("Type", "File Path", "Online Status", "FPS", "Start TC", "End TC", "Start", "End", "Frames",
          "Duration", "Usage")


def read(gate):
    """The raw answers that the documentation leaves open."""
    look = gate.look
    project = look(gate.look_resolve(), "GetCurrentProject")
    timeline = look(project, "GetCurrentTimeline")
    if not timeline:
        return ["no timeline is open"]
    for name in ("GetName", "GetStartFrame", "GetEndFrame", "GetStartTimecode", "GetMarkInOut"):
        print(f"timeline {name}: {look(timeline, name)!r}")
    print("timeline frame rate:", (look(timeline, "GetSettings") or {}).get("timelineFrameRate"))
    for kind in ("video", "audio"):
        for track in range(1, (look(timeline, "GetTrackCount", kind) or 0) + 1):
            for item in look(timeline, "GetItemListInTrack", kind, track) or []:
                print(f"\n{kind} {track}: {look(item, 'GetName')!r}")
                print("  " + ", ".join(f"{name[3:]}: {look(item, name)!r}" for name in (
                    "GetType", "GetStart", "GetEnd", "GetSourceStartFrame", "GetSourceEndFrame",
                    "GetSpeed")))
                print("  linked:", [look(other, "GetName") for other in
                                    look(item, "GetLinkedItems") or []])
                clip = look(item, "GetMediaPoolItem")
                found = look(clip, "GetClipProperty") if clip else None
                print("  source:", {name: found.get(name) for name in SOURCE} if found else None)
    return []


def verdict(run):
    """Why this run proves nothing, or [] if it does."""
    if not run.changed:
        return ["nothing was added"]
    if run.result is None:
        return [STOP + "there is no comparison"]
    problems = []
    if run.result["rest"]["changes"]:
        problems.append(STOP + "something else changed")
    if not run.back:
        problems.append(STOP + "the earlier bin is not open")
    if not run.finished or run.exit or run.stop or run.failed or run.result["missing"]:
        problems.append("the script did not reach its end")
    if any(entry["problem"] for entry in run.result["made"]):
        problems.append("a subclip is not as in the preview, or could not be checked")
    return problems


def remove(config, index, run):
    """The undo, and what is wrong with it."""
    answer = undo_run(config, index, run)
    print(f"Undo: {answer['status']} {answer['code']} {answer.get('detail', '')}".rstrip())
    if answer["status"] != "undone":
        print(json.dumps({key: answer.get(key) for key in ("clips", "changes")}, default=str))
        return [f"{STOP}the undo was not made: look for the bin {run.bin_name}"]
    undone = answer["undone"]
    print(f"Other changes: {undone['rest']['changes']}; usage: {undone['rest']['usage']}")
    if undone["rest"]["changes"] or undone["left"] or undone["kept"]:
        return [STOP + "after the undo, the project is not as it was before"]
    return []


def run_step(config, index, real, name):
    """Run one step, and return what is wrong."""
    def whole_project():
        gate, _ = open_project(index, real)  # checks the name of the project each time
        return gate, read_rest(gate, gate.look(gate.look_resolve(), "GetCurrentProject"))

    def where(moment):
        """The open bin and the playhead, to know when one of them moves."""
        gate, _ = open_project(index, real)
        project = gate.look(gate.look_resolve(), "GetCurrentProject")
        folder = gate.look(gate.look(project, "GetMediaPool"), "GetCurrentFolder")
        timeline = gate.look(project, "GetCurrentTimeline")
        print(f"[{time.strftime('%H:%M:%S')}] {moment}: open bin "
              f"{gate.look(folder, 'GetName') if folder else None!r}, playhead "
              f"{gate.look(timeline, 'GetCurrentTimecode') if timeline else None}", flush=True)

    kept = config.data_dir / KEPT
    print(f"=== {name}: {STEPS[name]} ===", flush=True)
    if name == "read":
        return read(open_project(index, real)[0])
    before = whole_project()[1]
    where("before")
    if name == "undo":
        if not kept.exists():
            return ['there is nothing to undo: start "script" first']
        problems = remove(config, index, RealRun(**json.loads(kept.read_text("utf-8"))))
        where("after the undo")
        if not problems:
            kept.unlink()
        return problems
    if name == "script" and kept.exists():
        return ['"undo" the last one first']
    source = ONE if name == "one" else SCRIPT.read_text("utf-8")
    run = prepare(config, index, source, STEPS[name], throwaway=True, only_project=THROWAWAY)
    if run.ready:
        real_run(config, index, source, run, throwaway=True, only_project=THROWAWAY)
    where("after the run")
    print(report(run, config.language) + "\n")
    for clip in run.clips:
        print("  raw:", {key: clip[key] for key in ("name", "tc", "frames", "duration", "rate")})
    for change in run.result["rest"]["usage"] if run.result else []:
        print("  raw usage:", change)
    problems = verdict(run)
    if name == "script":
        if run.can_undo:
            kept.parent.mkdir(parents=True, exist_ok=True)
            kept.write_text(json.dumps(vars(run), default=str), encoding="utf-8")
            print('Compare the pictures, then start "undo".')
        return problems
    if run.can_undo:
        problems += remove(config, index, run)
        where("after the undo")
        left = compare_rest(before, whole_project()[1], None, None)
        print(f"{left['count']} values compared after the undo: "
              f"{len(left['changes'] + left['usage'])} different.")
        if left["changes"] or left["usage"]:
            print(json.dumps(left["changes"] + left["usage"], default=str))
            problems.append(STOP + "after the undo, the project is not as it was before")
    return problems


def main(names=None):
    names = sys.argv[1:] if names is None else names
    if len(names) != 1 or names[0] not in STEPS:
        for name, title in STEPS.items():
            print(f"{name:<8} {title}")
        for (owner, function), proven in ADDS_ONLY.items():
            print(f"  {owner}.{function}: {f'proven: {proven}' if proven else 'not proven'}")
        sys.exit("\nGive the name of one step. Nothing was run.")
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
    print(f"\nCLEAN in {THROWAWAY}, Resolve {index.get('resolve_version')}.")


if __name__ == "__main__":
    main()
