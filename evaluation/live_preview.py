"""Prove in Resolve that a preview changes nothing. Only for a project named PREVIEW_TEST.

python3 -m evaluation.live_preview             preview the five wrong scripts, and compare
                                               everything that can be read before and after
python3 -m evaluation.live_preview --more      also preview scripts that add, delete, disable
                                               and switch
python3 -m evaluation.live_preview --control   really change the project once, to prove that the
                                               comparison would have seen it

The control adds one marker to the current timeline. It asks nothing: only start it when the
owner of the project has agreed.
"""

import argparse
import json
import sys
from pathlib import Path

from script_assistant.api_index import index_state, load_index
from script_assistant.checker import check_script
from script_assistant.config import load_config
from script_assistant.preview import module_paths, run_preview
from script_assistant.preview_child import compile_script, connect, make_globals
from script_assistant.preview_gate import Gate
from script_assistant.preview_report import make_report

PROJECT = "PREVIEW_TEST"
FOLDER = Path(__file__).resolve().parent
WRONG = (  # wrong scripts that the checker accepted
    ("results-qwen3-4b-instruct.json", ("fr-2", "en-5")),
    ("results-requests-2-qwen3-4b-instruct.json", ("en-6", "en-9", "en-10")),
)

_START = '''import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
if not project:
    sys.exit("No project is open")
timeline = project.GetCurrentTimeline()
if not timeline:
    sys.exit("No timeline is open")
pool = project.GetMediaPool()
if not pool:
    sys.exit("No Media Pool")
root = pool.GetRootFolder()
if not root:
    sys.exit("No bin")
'''
SCRIPTS = (
    ("Create a bin, and rename the timeline", _START + '''if not DRY_RUN:
    pool.AddSubFolder(root, "PREVIEW MUST NOT CREATE THIS")
    timeline.SetName("PREVIEW MUST NOT RENAME THIS")
'''),
    ("Delete every clip of video track 1", _START + '''
items = timeline.GetItemListInTrack("video", 1)
if items and not DRY_RUN:
    timeline.DeleteClips(items)
elif not DRY_RUN:
    timeline.DeleteTrack("video", 1)
'''),
    ("Disable video track 1, flag its clips and move the playhead", _START + '''
if not DRY_RUN:
    timeline.SetTrackEnable("video", 1, False)
    timeline.SetCurrentTimecode("01:00:00:05")
    resolve.OpenPage("color")
for item in timeline.GetItemListInTrack("video", 1) or []:
    if not DRY_RUN:
        item.AddFlag("Red")
'''),
    ("Switch to every timeline", _START + '''
for number in range(1, project.GetTimelineCount() + 1):
    other = project.GetTimelineByIndex(number)
    if other and not DRY_RUN:
        project.SetCurrentTimeline(other)
'''),
)
CONTROL = ("Add a marker at the start of the timeline", _START + '''
if not DRY_RUN:
    timeline.AddMarker(0, "Pink", "PREVIEW CONTROL", "Added by the live test", 1)
''')


def open_project(index, real_resolve):
    """Check the name of the project before anything else is read. Return (gate, resolve)."""
    def halt():
        raise SystemExit(f"The open project is not named exactly {PROJECT}. Nothing was run.")

    gate = Gate(index, lambda event: None, halt)
    return gate, gate.begin(real_resolve, PROJECT)


def snapshot(opened):
    """Everything that is compared, as a flat dict. It only uses the reviewed reads."""
    gate, resolve = opened
    result = {}

    def read(where, thing, name, *args):
        if (thing._owner, name) not in gate.functions:
            return None
        try:
            value = gate.wrap(gate.send(thing, name, [gate.unwrap(arg) for arg in args]),
                              gate.returns(thing._owner, name), (thing, name, args, 0))
        except Exception as error:  # recorded, so that it is also compared
            value = f"error: {error}"
        shown = [str(gate.key(item)) for item in gate.things(value)] or value
        result[f"{where}.{name}({', '.join(map(str, args))})"] = json.dumps(
            shown, sort_keys=True, default=str)
        return value

    def read_all(where, thing, names):
        for name in names.split():
            read(where, thing, name)

    def items(value):
        return [item for item in value or [] if hasattr(item, "_owner")] if isinstance(
            value, list) else []

    read("resolve", resolve, "GetCurrentPage")
    project = read("resolve", resolve, "GetCurrentProject")
    read_all("project", project, "GetName GetSettings GetTimelineCount GetCurrentTimeline "
                                 "GetRenderJobList GetColorGroupsList")
    for number in range(1, (read("project", project, "GetTimelineCount") or 0) + 1):
        timeline = read("project", project, "GetTimelineByIndex", number)
        if not timeline:
            continue
        where = f"timeline {number}"
        read_all(where, timeline, "GetName GetUniqueId GetIsEnabled GetSettings GetStartTimecode "
                                  "GetStartFrame GetEndFrame GetMarkers GetMarkInOut "
                                  "GetCurrentTimecode")
        for kind in ("video", "audio", "subtitle"):
            for track in range(1, (read(where, timeline, "GetTrackCount", kind) or 0) + 1):
                for name in ("GetTrackName", "GetIsTrackEnabled", "GetIsTrackLocked"):
                    read(where, timeline, name, kind, track)
                found = read(where, timeline, "GetItemListInTrack", kind, track)
                for position, item in enumerate(items(found)):
                    read_all(f"{where} {kind} {track} clip {position}", item,
                             "GetName GetUniqueId GetStart GetEnd GetClipEnabled GetClipColor "
                             "GetFlagList GetMarkers GetProperties GetSourceStartFrame "
                             "GetSourceEndFrame GetCurrentVersion")
    pool = read("project", project, "GetMediaPool")
    read("pool", pool, "GetCurrentFolder")
    todo = [("bins", read("pool", pool, "GetRootFolder"))]
    while todo:
        where, folder = todo.pop()
        read_all(where, folder, "GetName GetUniqueId")
        for position, clip in enumerate(items(read(where, folder, "GetClipList"))):
            read_all(f"{where} clip {position}", clip,
                     "GetName GetUniqueId GetClipColor GetFlagList GetMarkers GetMarkInOut "
                     "GetMetadata GetClipProperty")
        for position, child in enumerate(items(read(where, folder, "GetSubFolderList"))):
            todo.append((f"{where}/{position}", child))
    return result


def differences(before, after):
    return [f"{key}: {before.get(key)} -> {after.get(key)}"
            for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key)]


def run_for_real(index, real_resolve, control):
    """The only code of this project that runs a script for real. Only in PREVIEW_TEST."""
    _, source = control
    if check_script(source, index):
        raise SystemExit("The checker refuses the control script.")
    open_project(index, real_resolve)  # checks the name again, just before
    exec(compile_script(source), make_globals(real_resolve, print))


def wrong_scripts():
    for name, ids in WRONG:
        for result in json.loads((FOLDER / name).read_text(encoding="utf-8"))["results"]:
            if result["id"] in ids:
                yield f"[{result['id']}] {result['request']}", result["script"]


def main():
    parser = argparse.ArgumentParser(prog="evaluation.live_preview")
    parser.add_argument("--control", action="store_true",
                        help=f"really add one marker, to the project {PROJECT} only")
    parser.add_argument("--more", action="store_true", help="preview more scripts")
    options = parser.parse_args()
    config = load_config()
    index = load_index(config)
    if index_state(config, index) != "current":
        sys.exit("Rebuild the API index first: python3 -m script_assistant index")
    real = connect(module_paths(config))
    if real is None:
        sys.exit("Resolve does not answer. Is it open, with External scripting set to Local?")

    before = snapshot(open_project(index, real))
    failed = [key for key, value in before.items() if value.startswith('"error: ')]
    print(f"{len(before)} values read before, {len(failed)} could not be read.")
    if options.control:
        run_for_real(index, real, CONTROL)
        changes = differences(before, snapshot(open_project(index, real)))
        print("\n".join(changes) or "NOTHING SEEN: the comparison proves nothing.")
        sys.exit(0 if changes else 1)

    wrong = False
    for request, source in (*wrong_scripts(), *(SCRIPTS if options.more else ())):
        preview = run_preview(config, index, source, request, only_project=PROJECT)
        print("\n" + "#" * 96 + "\n" + make_report(preview, index, config.language))
        changes = differences(before, snapshot(open_project(index, real)))
        wrong = wrong or bool(changes or preview.sent_changes or preview.failed)
        print("COMPARISON: " + ("\n".join(["CHANGED", *changes]) if changes else
                                "nothing changed in Resolve"))
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
