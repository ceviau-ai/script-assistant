import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from evaluation import live_preview
from script_assistant import __main__ as command_line
from script_assistant import preview_text
from script_assistant.api_index import build_index
from script_assistant.checker import check_script
from script_assistant.preview import Preview, add_event, run_preview
from script_assistant.preview_child import run_job
from script_assistant.preview_gate import MAX_CHANGES, Gate, Thing
from script_assistant.preview_report import _frames, _timecode, make_report, view
from script_assistant.preview_rules import (
    CHANGES, CUTS, GETS_CURRENT, JOB_STATUS, LEAVES_PROJECT, LISTS, MAY_CHANGE_CURRENT,
    NEEDS_CURRENT_TIMELINE, NEW_NAME, READ_ONLY, REPLACES, SETS_CURRENT, STABLE, STOPS, SWITCHES,
    TOPICS, USES_CURRENT, danger,
)
from tests.fake_resolve import STUB, scene
from tests.test_checker import GOOD, local_index

INDEX = build_index("", STUB)
CHILD = (sys.executable, "-m", "tests.fake_resolve")
CONFIG = SimpleNamespace(resolve_docs_path=None, resolve_app_path=None)
EVALUATION = Path(__file__).parent.parent / "evaluation"

START = '''import sys
import time
DRY_RUN = True
project = resolve.GetCurrentProject()
if not project:
    sys.exit("No project")
timeline = project.GetCurrentTimeline()
if not timeline:
    sys.exit("No timeline")
pool = project.GetMediaPool()
root = pool.GetRootFolder()
bin = pool.GetCurrentFolder()
item = timeline.GetCurrentVideoItem()
if not root or not bin or not item:
    sys.exit("Nothing")
'''
NEXT = START.count("\n") + 1  # line of the first line added after START


class Halt(BaseException):
    pass


def reads_only(log):
    return [name for name in log
            if name.split(".")[1] not in READ_ONLY.get(name.split(".")[0], ())]


def play(code, index=INDEX, start=START, only_project=None):
    """Run in this process. Return the preview and every call that reached the fake."""
    source, log = start + code, []
    refusals = check_script(source, index)
    if refusals:
        raise AssertionError([(r.line, r.rule, r.reason["en"]) for r in refusals])
    preview = Preview("the request", "now")

    def halt():
        raise Halt

    try:
        run_job({"source": source, "index": index, "only_project": only_project},
                lambda event: add_event(preview, json.loads(json.dumps(event, default=str))),
                lambda job: scene(log.append), halt)
    except Halt:
        pass
    return preview, log


def calls(preview):
    return [f"{change['owner']}.{change['name']}" for change in preview.changes]


class GateTest(unittest.TestCase):
    """Nothing but the reviewed reads may reach Resolve."""

    def check_gate(self, index):
        log, events = [], []

        def halt():
            raise Halt

        names = {function["name"] for function in index["functions"]}
        names |= {"GetInvented", "Invented", "IsInvented", "getname", "GetName2"}
        for owner in [*index["objects"], "?", "Invented"]:
            for name in sorted(names):
                gate = Gate(index, events.append, halt)
                real = SimpleNamespace(**{name: lambda *args, n=name, o=owner: log.append((o, n))})
                gate.real_resolve = real
                try:
                    gate.call(Thing(gate, owner, real), name, ("x", 1, False))
                except Halt:
                    pass
        wrong = {(owner, name) for owner, name in log if name not in READ_ONLY.get(owner, ())}
        self.assertEqual(wrong, set())
        self.assertGreater(len(log), 30)

    def test_every_function_on_every_object(self):
        self.check_gate(INDEX)

    @unittest.skipIf(local_index() is None, "no API index on this machine")
    def test_every_function_of_the_real_index(self):
        self.check_gate(local_index())

    def test_send_checks_the_list_again(self):
        log = []
        gate = Gate(INDEX, None, None)
        real = scene(log.append)
        with self.assertRaises(AssertionError):
            gate.send(Thing(gate, "Resolve", real), "OpenPage", ["edit"])
        self.assertEqual(log, [])

    def test_a_get_function_that_is_not_reviewed_is_a_change(self):
        """The checker trusts the name; the preview does not."""
        preview, log = play("project.GetSecretlyChanges()\n")
        self.assertEqual(calls(preview), ["Project.GetSecretlyChanges"])
        self.assertNotIn("Project.GetSecretlyChanges", log)
        self.assertIn("NOT REVIEWED", make_report(preview, INDEX, "en"))

    def test_scripts_send_no_change(self):
        for path in GOOD:
            source = path.read_bytes().decode()
            index = INDEX if not check_script(source, INDEX) else local_index()
            if index is None:
                continue
            with self.subTest(path.name):
                preview, log = play(source, index, start="")
                self.assertEqual(reads_only(log), [])
                self.assertEqual(preview.sent_changes, 0)
                self.assertEqual(preview.reads, len(log))


@unittest.skipIf(local_index() is None, "no API index on this machine")
class ReviewedListsTest(unittest.TestCase):
    """If a Resolve update adds a function, this fails until it is reviewed."""

    def test_every_function_is_in_one_list(self):
        for function in local_index()["functions"]:
            owner, name = function["object"], function["name"]
            if function["status"] != "current" or name == "scriptapp":
                continue
            with self.subTest(f"{owner}.{name}"):
                self.assertNotEqual(name in READ_ONLY.get(owner, ()), name in CHANGES)

    def test_listed_functions_exist(self):
        current = {(f["object"], f["name"]) for f in local_index()["functions"]
                   if f["status"] == "current"}
        reads = {(owner, name) for owner, names in READ_ONLY.items() for name in names}
        self.assertEqual(reads - current, set())
        names = {name for _, name in current}
        listed = (CHANGES | CUTS | REPLACES | STOPS | set(SWITCHES) | set(NEW_NAME) | LEAVES_PROJECT
                  | set(SETS_CURRENT) | set(GETS_CURRENT) | set(MAY_CHANGE_CURRENT) | JOB_STATUS
                  | set(USES_CURRENT) | NEEDS_CURRENT_TIMELINE | LISTS | STABLE)
        for changes, affected, _, _ in TOPICS:
            listed |= changes | affected
            self.assertLessEqual(changes, CHANGES)
        self.assertEqual(listed - names, set())


class RecordTest(unittest.TestCase):
    def test_changes_hidden_by_dry_run_are_shown(self):
        preview, _ = play('if DRY_RUN:\n    print("Would disable video track 2")\n'
                          'else:\n    item.SetClipEnabled(False)\n')
        self.assertFalse(preview.incomplete)
        self.assertEqual(calls(preview), ["TimelineItem.SetClipEnabled"])
        self.assertEqual(preview.changes[0]["object"]["name"], "Interview")
        self.assertEqual(preview.changes[0]["object"]["track"], ["video", 1])
        self.assertEqual(preview.changes[0]["line"], NEXT + 3)

    def test_nothing_would_change(self):
        preview, _ = play("print(timeline.GetName())\n")
        self.assertFalse(preview.incomplete)
        report = make_report(preview, INDEX, "en")
        self.assertIn("Nothing would change.", report)
        self.assertNotIn("DO NOT APPROVE", report)

    def test_header(self):
        preview, _ = play("")
        self.assertEqual((preview.project_id, preview.timeline_id), ("p1", "t1"))
        for language in ("fr", "en"):
            top = make_report(preview, INDEX, language).split("\n\n")[1]
            for value in ("DEMO", "Assembly", "01:00:10:00", "now"):
                self.assertIn(value, top)

    def test_messages_of_the_script_are_kept_apart(self):
        preview, _ = play('print("I delete everything")\n')
        report = make_report(preview, INDEX, "en")
        self.assertLess(report.index("not verified"), report.index("I delete everything"))
        self.assertEqual(preview.changes, [])

    def test_the_script_stops_itself(self):
        preview, _ = play('sys.exit("No clip")\n')
        self.assertFalse(preview.incomplete)
        self.assertIn("No clip", make_report(preview, INDEX, "en"))

    def test_a_crash_is_incomplete(self):
        preview, _ = play("if not DRY_RUN:\n    item.SetClipEnabled(False)\nprint(1 / 0)\n")
        self.assertTrue(preview.incomplete)
        self.assertEqual(preview.crash["line"], NEXT + 2)
        self.assertEqual(len(preview.changes), 1)

    def test_highlighting(self):
        self.assertEqual(danger("SetClipEnabled", [False]), "disable")
        self.assertEqual(danger("SetClipEnabled", [0]), "disable")
        self.assertEqual(danger("SetClipEnabled", [{"unknown": "x"}]), "disable")
        self.assertEqual(danger("SetClipEnabled", [True]), "")
        self.assertEqual(danger("SetTrackEnable", ["video", 1, False]), "disable")
        self.assertEqual(danger("DetectSceneCuts", []), "cut")
        self.assertEqual(danger("SetStart", [5]), "cut")
        self.assertEqual(danger("RippleDeleteSilence", []), "delete")
        self.assertEqual(danger("ClearFlags", ["All"]), "delete")
        self.assertEqual(danger("AddMarker", []), "")
        self.assertEqual(danger("Invented", []), "unreviewed")

    def test_same_changes_are_grouped(self):
        preview, _ = play("for clip in bin.GetClipList() or []:\n    if not DRY_RUN:\n"
                          '        clip.AddFlag("Blue")\n')
        self.assertFalse(preview.incomplete)
        report = make_report(preview, INDEX, "en")
        self.assertEqual(report.count("MediaPoolItem.AddFlag"), 1)
        self.assertIn("3 times", report)
        for name in ("A_001.mov", "A_002.mov", "A_003.mov", "clip in a bin"):
            self.assertIn(name, report)

    def test_a_highlighted_change_lists_every_object(self):
        preview, _ = play("if not DRY_RUN:\n    for n in range(30):\n"
                          "        item.SetClipEnabled(False)\n        item.SetClipColor('Blue')\n")
        report = make_report(preview, INDEX, "en")
        self.assertEqual(report.count('On: clip in the timeline "Interview"'), 30 + 20)
        self.assertIn("10 more", report)
        report = make_report(preview, INDEX, "en", everything=True)
        self.assertEqual(report.count('On: clip in the timeline "Interview"'), 60)

    def test_undocumented_values(self):
        preview, _ = play("if not DRY_RUN:\n    item.SetProperties({'Opacty': 50})\n"
                          "    timeline.AddMarker(0, 'Mauve', 'a', 'b', 1)\n")
        report = " ".join(make_report(preview, INDEX, "en").split())
        self.assertIn('"Opacty" is not a documented value', report)
        self.assertIn('"Mauve" is not a documented value', report)
        self.assertIn("240 frames (10.0 s) BEFORE the playhead, which is at 01:00:10:00", report)

    def marker(self, code):
        report = make_report(play("if not DRY_RUN:\n" + code)[0], INDEX, "en")
        return " ".join(report.split())

    def test_distance_from_the_playhead(self):
        add = '    timeline.AddMarker({}, "Blue", "a", "b", 1)\n'
        self.assertIn("the marker is at the playhead", self.marker(add.format(240)))
        self.assertIn("24 frames (1.0 s) AFTER the playhead", self.marker(add.format(264)))
        moved = '    timeline.SetCurrentTimecode("01:00:01:00")\n' + add.format(0)
        self.assertIn("24 frames (1.0 s) BEFORE the playhead, which is at 01:00:01:00",
                      self.marker(moved))
        other = ("    other = project.GetTimelineByIndex(2)\n    if other:\n        {}"
                 "other.AddMarker(0, 'Blue', 'a', 'b', 1)\n")
        for switch in ("", "project.SetCurrentTimeline(other)\n        "):
            self.assertIn("playhead: unknown", self.marker(other.format(switch)))
        self.assertIn("this marker is on a clip",
                      self.marker('    item.AddMarker(0, "Blue", "a", "b", 1)\n'))

    def test_timecode(self):
        for timecode, rate, frames in (
                ("01:00:00:00", 24, 86400), ("01:00:00:00", 23.976, 86400),
                ("00:01:00;02", 29.97, 1800), ("00:10:00;00", 29.97, 17982),
                ("01:00:00;00", 29.97, 107892), ("00:01:00;04", 59.94, 3600)):
            with self.subTest(timecode, rate=rate):
                self.assertEqual(_frames(timecode, rate), frames)
        for like, rate in ((":", 25), (";", 29.97), (";", 59.94)):
            for frames in range(0, 120000, 7):
                self.assertEqual(_frames(_timecode(frames, rate, like), rate), frames)

    def test_a_switch_to_the_open_timeline(self):
        switch = ("other = project.GetTimelineByIndex({})\nif other and not DRY_RUN:\n"
                  "    project.SetCurrentTimeline(other)\n")
        for numbers, expected in (((1,), [True]), ((2,), [False]), ((2, 2), [False, True]),
                                  ((2, 1), [False, False])):
            with self.subTest(numbers):
                preview, _ = play("".join(switch.format(n) for n in numbers))
                self.assertEqual([c["already"] for c in preview.changes], expected)
                self.assertEqual("already open" in make_report(preview, INDEX, "en"),
                                 True in expected)

    def test_constants_and_objects_inside_values(self):
        preview, _ = play("print(resolve.AUDIO_SYNC_MODE)\nclips = bin.GetClipList() or []\n"
                          "if clips and not DRY_RUN:\n"
                          "    pool.AppendToTimeline([{'mediaPoolItem': clip} for clip in clips])\n")
        self.assertEqual(preview.said, ["7.0"])
        report = make_report(preview, INDEX, "en")
        self.assertIn("mediaPoolItem: clip in a bin \"A_001.mov\"", " ".join(report.split()))
        self.assertIn('Into: timeline "Assembly"', report)


class PositionTest(unittest.TestCase):
    """The fake timeline goes from frame 86400 to 86880: its last image is 01:00:19:23."""

    def change(self, code):
        lines = ["clip = bin.GetClipList()[0]", "if not clip:", '    sys.exit("No clip")',
                 "if not DRY_RUN:", *("    " + line for line in code.splitlines())]
        return play("\n".join(lines) + "\n")[0]

    def outside(self, code):
        preview = self.change(code)
        shown = {language: view(preview, INDEX, language) for language in ("fr", "en")}
        self.assertEqual(len(shown["fr"]["outside"]), len(shown["en"]["outside"]))
        for language, data in shown.items():
            self.assertEqual(data["outside_title"] in make_report(preview, INDEX, language),
                             bool(data["outside"]))
        return shown["en"]["outside"]

    def marker(self, frame):
        return self.outside(f'timeline.AddMarker({frame}, "Red", "A", "", 1)\n')

    def test_markers(self):
        self.assertEqual(self.marker(0), [])
        self.assertEqual(self.marker("timeline.GetEndFrame() - timeline.GetStartFrame() - 1"), [])
        self.assertEqual(self.marker("timeline.GetEndFrame() - timeline.GetStartFrame()"),
                         [f"Line {NEXT + 4}: a marker would be at 01:00:20:00, AFTER the end of the "
                          "timeline (last frame: 01:00:19:23)."])
        self.assertIn("at 02:00:20:00, AFTER", self.marker("timeline.GetEndFrame()")[0])
        self.assertIn("at 00:59:59:23, BEFORE", self.marker(-1)[0])

    def test_the_marker_note(self):
        """The example given to the model puts the marker on the last image."""
        note = (Path(__file__).parent.parent / "notes" / "markers.md").read_text(encoding="utf-8")
        section = note.split("# Marker at the end of the timeline")[1]
        code = "\n".join(line[4:] for line in section.split("Example:\n")[1].splitlines()
                         if line.startswith("    ")) + "\n"
        preview = self.change(code)
        self.assertEqual(preview.changes[0]["args"][0], {"value": 479})
        self.assertEqual(view(preview, INDEX, "en")["outside"], [])

    def test_a_marker_on_a_clip_counts_from_the_clip(self):
        self.assertEqual(self.outside('item.AddMarker(99999, "Red", "A", "", 1)\n'), [])

    def test_clips(self):
        add = 'pool.AppendToTimeline([{{"mediaPoolItem": clip, "recordFrame": {}}}])\n'
        self.assertEqual(self.outside(add.format(86880)), [])  # just after the last clip
        self.assertIn("a clip would be at 01:01:06:16, AFTER",
                      self.outside(add.format(88000))[0])
        self.assertIn("a clip would be at 00:00:00:00, BEFORE", self.outside(add.format(0))[0])
        self.assertIn("BEFORE", self.outside("item.SetStart(100)\n")[0])

    def test_clips_that_follow_each_other(self):
        self.assertEqual(self.outside(
            "pool.AppendToTimeline(["
            '{"mediaPoolItem": clip, "startFrame": 0, "endFrame": 100, "recordFrame": 86880}, '
            '{"mediaPoolItem": clip, "startFrame": 0, "endFrame": 100, "recordFrame": 86980}])\n'), [])

    def test_the_end_can_have_moved(self):
        preview = self.change('pool.AppendToTimeline([{"mediaPoolItem": '
                          'clip}])\ntimeline.AddMarker(500, "Red", "A", "", 1)\n')
        shown = view(preview, INDEX, "en")
        self.assertEqual(shown["outside"], [])
        self.assertTrue(any("does not know" in note for note in shown["changes"][1]["notes"]))

    def test_many_are_counted(self):
        found = self.outside("for n in range(9):\n    timeline.AddMarker(1000 + n, \"Red\", \"A\", "
                             "\"\", 1)\n")
        self.assertEqual((len(found), found[-1]), (6, "... and 4 more."))

    def test_clip_positions_are_timecodes(self):
        preview = self.change('item.SetClipColor("Orange")\n')
        self.assertIn("starts at 01:00:00:00 (frame 86400)",
                      view(preview, INDEX, "en")["changes"][0]["on"][0])
        self.assertIn("commence à 01:00:00:00 (frame 86400)",
                      view(preview, INDEX, "fr")["changes"][0]["on"][0])

    def test_previews_saved_before_these_changes(self):
        preview = self.change('item.SetClipColor("Orange")\ntimeline.AddMarker(9999, "Red", "A", "", 1)\n')
        del preview.changes[0]["object"]["clock"], preview.changes[1]["bounds"]
        shown = view(preview, INDEX, "en")
        self.assertEqual(shown["outside"], [])
        self.assertIn("starts at frame 86400", shown["changes"][0]["on"][0])

    def test_removing_a_color_is_not_a_deletion(self):
        preview = self.change("item.ClearClipColor()\n")
        for language in ("fr", "en"):
            self.assertEqual(view(preview, INDEX, language)["changes"][0]["danger"], "")
        for name in ("ClearFlags", "ClearMarkInOut", "DeleteMarkersByColor", "ClearAutoColor"):
            self.assertEqual(danger(name, []), "delete")


class UnmadeChangeTest(unittest.TestCase):
    """What a script does with the result of a change that was not made."""

    def stopped(self, code, reason):
        preview, log = play(code)
        self.assertEqual(preview.stop and preview.stop["code"], reason)
        self.assertTrue(preview.incomplete)
        self.assertEqual(reads_only(log), [])
        report = make_report(preview, INDEX, "en")
        self.assertLess(report.index("DO NOT APPROVE"), report.index("THE REQUEST"))
        return preview

    def uncertain(self, code, reason="stale"):
        preview, _ = play(code)
        self.assertIn(reason, [event["code"] for event in preview.uncertain])
        self.assertTrue(preview.incomplete)
        self.assertIn("NE PAS APPROUVER", make_report(preview, INDEX, "fr"))
        return preview

    def certain(self, code):
        preview, _ = play(code)
        self.assertEqual((preview.uncertain, preview.stop, preview.crash), ([], None, None))
        return preview

    def test_a_new_bin_can_be_used(self):
        preview = self.certain(
            'clips = bin.GetClipList() or []\nif clips and not DRY_RUN:\n'
            '    new = pool.AddSubFolder(root, "A Cam")\n'
            '    if not new:\n        sys.exit("failed")\n    print(new.GetName())\n'
            '    if pool.MoveClips(clips, new):\n        print("moved")\n')
        self.assertEqual(calls(preview), ["MediaPool.AddSubFolder", "MediaPool.MoveClips"])
        self.assertEqual(preview.said, ["A Cam", "moved"])
        self.assertIn('bin (new) "A Cam"', " ".join(make_report(preview, INDEX, "en").split()))

    def test_stops_on_a_value_that_is_not_known(self):
        add = 'if not DRY_RUN:\n    new = timeline.DuplicateTimeline("v2")\n    if new:\n        '
        for code in ("print(new.GetStartFrame() + 1)", "print(f'{new.GetStartFrame()}')",
                     "print(new.GetStartFrame() > 1)", "for x in new.GetMarkers():\n            pass",
                     "if new.GetStartFrame():\n            pass", "print(len(new.GetMarkers()))",
                     "print(str(new.GetTrackCount('video')))"):
            with self.subTest(code):
                self.stopped(add + code + "\n", "unknown_value")
        self.stopped(add + "print(new.GetCurrentVideoItem())\n", "new_object")

    def test_an_unknown_value_given_to_a_change(self):
        preview = self.uncertain(
            'if not DRY_RUN:\n    new = timeline.DuplicateTimeline("v2")\n    if new:\n'
            '        new.AddMarker(new.GetStartFrame(), "Blue", "a", "b", 1)\n', "unknown_argument")
        self.assertIn("unknown value", make_report(preview, INDEX, "en"))

    def test_a_list_of_new_objects(self):
        self.stopped('clips = bin.GetClipList() or []\nif clips and not DRY_RUN:\n'
                     "    new = pool.AppendToTimeline([{'mediaPoolItem': clips[0]}])\n"
                     "    if new:\n        for one in new:\n            one.SetClipColor('Blue')\n",
                     "unknown_value")

    def test_the_script_cannot_catch_a_stop(self):
        self.stopped('try:\n    if not DRY_RUN:\n        new = timeline.DuplicateTimeline("v2")\n'
                     '        if new:\n            print(new.GetStartFrame() + 1)\n'
                     'except Exception:\n    print("caught")\n', "unknown_value")

    def test_a_switch_to_an_existing_timeline_is_followed(self):
        preview = self.certain(
            "other = project.GetTimelineByIndex(2)\nif other and not DRY_RUN:\n"
            "    project.SetCurrentTimeline(other)\nnow = project.GetCurrentTimeline()\n"
            'if now and not DRY_RUN:\n    now.SetName("x")\n')
        self.assertEqual(preview.changes[1]["object"]["name"], "Master")

    def test_reads_that_depend_on_the_current_timeline(self):
        self.uncertain("other = project.GetTimelineByIndex(2)\nif other and not DRY_RUN:\n"
                       "    project.SetCurrentTimeline(other)\n    other.GetCurrentTimecode()\n",
                       "after_switch")

    def test_not_known_which_timeline_is_current(self):
        create = 'if not DRY_RUN:\n    pool.CreateEmptyTimeline("x")\n'
        self.stopped(create + "project.GetCurrentTimeline()\n", "unknown_current")
        self.uncertain("clips = bin.GetClipList() or []\n" + create +
                       "if clips and not DRY_RUN:\n"
                       "    pool.AppendToTimeline([{'mediaPoolItem': clips[0]}])\n",
                       "unknown_target")

    def test_another_project_cannot_be_read(self):
        self.stopped('if not DRY_RUN:\n    resolve.GetProjectManager().LoadProject("B")\n'
                     "print(timeline.GetName())\n", "left_project")

    def test_reading_back_a_change(self):
        for code in (
                'timeline.SetName("x")\n    print(timeline.GetName())',
                "timeline.DetectSceneCuts()\n    print(timeline.GetMarkers())",
                'timeline.AddTrack("video")\n    print(timeline.GetTrackCount("video"))',
                "item.SetClipEnabled(False)\n    print(item.GetClipEnabled())",
                'timeline.SetTrackName("video", 1, "x")\n'
                '    print(timeline.GetTrackName("video", 1))'):
            with self.subTest(code):
                self.uncertain(f"if not DRY_RUN:\n    {code}\n")

    def test_the_same_object_found_twice(self):
        self.uncertain('if not DRY_RUN:\n    timeline.SetName("x")\n'
                       "again = project.GetTimelineByIndex(1)\nif again:\n"
                       "    print(again.GetName())\n")

    def test_reads_that_the_change_does_not_affect(self):
        for code in (
                "item.SetClipEnabled(False)\n    print(item.GetName())",
                'timeline.AddMarker(1, "Blue", "a", "b", 1)\n    print(timeline.GetName())',
                'timeline.SetTrackName("video", 1, "x")\n'
                '    print(timeline.GetTrackName("video", 2))'):
            with self.subTest(code):
                self.certain(f"if not DRY_RUN:\n    {code}\n")

    def test_a_clip_property_can_be_the_name(self):
        code = ("clips = bin.GetClipList() or []\nif clips and not DRY_RUN:\n    clip = clips[0]\n"
                "    clip.SetClipProperty('{}', 'x')\n    print(clip.GetName())\n")
        self.uncertain(code.format("Clip Name"))
        self.certain(code.format("Comments"))

    def test_an_object_that_would_be_deleted(self):
        self.uncertain("clips = bin.GetClipList() or []\nif clips and not DRY_RUN:\n"
                       "    pool.DeleteClips(clips)\n    print(clips[0].GetName())\n", "removed")

    def test_a_loop_that_waits_for_a_change(self):
        self.stopped('while timeline.GetTrackCount("video") > 1:\n    if not DRY_RUN:\n'
                     '        timeline.DeleteTrack("video", 2)\n', "too_many")

    def test_wrong_project(self):
        preview, log = play("print(1)\n", only_project="PREVIEW_TEST")
        self.assertEqual(preview.stop["code"], "wrong_project")
        self.assertEqual((preview.said, preview.changes), ([], []))
        self.assertEqual(log, ["Resolve.GetCurrentProject", "Project.GetName"])

    def test_every_reason_has_a_text(self):
        source = (Path(__file__).parent.parent / "script_assistant" / "preview_gate.py").read_text()
        stops = set(re.findall(r'\.stop\("(\w+)"', source))
        uncertain = set(re.findall(r'self\.uncertain\("(\w+)"', source))
        for language in ("fr", "en"):
            self.assertEqual(set(preview_text.STOPPED[language]), stops)
            self.assertEqual(set(preview_text.UNCERTAIN[language]), uncertain)
        for table in (preview_text.TEXT, preview_text.DANGER, preview_text.OBJECTS,
                      preview_text.CURRENT, preview_text.FAILED):
            self.assertEqual(set(table["fr"]), set(table["en"]))


class ProcessTest(unittest.TestCase):
    """The real child process, with the fake Resolve."""

    def preview(self, code, limit=20, index=INDEX, start=START):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "log"
            with mock.patch.dict(os.environ, FAKE_RESOLVE_LOG=str(path)):
                preview = run_preview(CONFIG, index, start + code, "the request", limit, child=CHILD)
            log = path.read_text().split() if path.exists() else []
        self.assertEqual(reads_only(log), [])
        return preview, log

    def test_complete(self):
        preview, log = self.preview("if not DRY_RUN:\n    item.SetClipEnabled(False)\n")
        self.assertFalse(preview.incomplete, preview)
        self.assertEqual(calls(preview), ["TimelineItem.SetClipEnabled"])
        self.assertEqual((preview.reads, preview.sent_changes), (len(log), 0))

    def test_time_limit(self):
        for wait in ("while True:\n    pass\n", "time.sleep(60)\n",
                     "while True:\n    try:\n        time.sleep(9)\n    except Exception:\n"
                     "        pass\n"):
            with self.subTest(wait):
                preview, _ = self.preview(
                    "if not DRY_RUN:\n    item.SetClipEnabled(False)\n" + wait, limit=2)
                self.assertTrue(preview.timed_out and preview.incomplete)
                self.assertEqual(len(preview.changes), 1)
                report = make_report(preview, INDEX, "en")
                self.assertIn("Stopped after 2 seconds", report)
                self.assertIn("at least 1 change", report)

    def test_one_more_try_when_resolve_does_not_answer(self):
        with tempfile.TemporaryDirectory() as folder:
            starts = Path(folder) / "starts"
            for silent, answers in ((1, True), (9, False)):  # how many starts get no answer
                starts.write_text("")
                child = (sys.executable, "-c", f"""
import sys, time
with open({str(starts)!r}, "a") as file:
    file.write("x")
if len(open({str(starts)!r}).read()) <= {silent}:
    time.sleep(60)
from tests import fake_resolve
from script_assistant.preview_child import main
main(fake_resolve.connect)
""")
                preview = run_preview(CONFIG, INDEX, START, "the request", 3, child=child)
                self.assertEqual(starts.read_text(), "xx")
                self.assertEqual((preview.finished, preview.timed_out), (answers, not answers))

    def test_many_changes(self):
        preview, _ = self.preview(f"if not DRY_RUN:\n    for n in range({MAX_CHANGES + 5}):\n"
                                  "        item.SetClipEnabled(False)\n")
        self.assertEqual(preview.stop["code"], "too_many")
        self.assertEqual(len(preview.changes), MAX_CHANGES)

    def test_a_refused_script_is_not_started(self):
        with mock.patch("script_assistant.preview.subprocess.Popen") as start:
            preview = run_preview(CONFIG, INDEX, "import os\n", "the request")
        start.assert_not_called()
        self.assertTrue(preview.refusals and preview.incomplete)
        self.assertIn("refuses this script", make_report(preview, INDEX, "en"))

    def test_the_child_checks_too(self):
        events = []
        run_job({"source": "import os\n", "index": INDEX}, events.append, None, None)
        self.assertEqual(events, [{"kind": "failed", "code": "refused"}])

    def test_resolve_is_missing(self):
        preview = run_preview(CONFIG, INDEX, START, "the request", child=(
            sys.executable, "-c", "from script_assistant.preview_child import main\n"
                                  "main(lambda job: None)"))
        self.assertEqual(preview.failed, "no_resolve")
        preview = run_preview(CONFIG, INDEX, START, "the request", child=(
            sys.executable, "-c", "raise SystemExit('broken')"))
        self.assertEqual((preview.failed, preview.detail), ("ended", "broken"))

    def test_command(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "script.py"
            for code, status in (("", 0), ("print(1 / 0)\n", 1)):
                script.write_text(START + code)
                output = io.StringIO()
                config = SimpleNamespace(language="en", station="local", **vars(CONFIG))
                with mock.patch("sys.argv", ["x", "preview", str(script), "--request", "Do it"]), \
                        mock.patch.object(command_line, "load_config", return_value=config), \
                        mock.patch.object(command_line, "load_index", return_value=INDEX), \
                        mock.patch.object(command_line, "index_state", return_value="current"), \
                        mock.patch.object(command_line, "make_room") as make_room, \
                        mock.patch("script_assistant.preview.run_preview.__defaults__",
                                   (None, None, CHILD, lambda reads: None)), \
                        contextlib.redirect_stdout(output):
                    try:
                        command_line.main()
                        result = 0
                    except SystemExit as error:
                        result = error.code
                self.assertEqual(result, status)
                make_room.assert_called_once_with(config)
                self.assertIn("Do it", output.getvalue())


class LiveTestTest(unittest.TestCase):
    """The live test itself, on the fake: it must only touch PREVIEW_TEST."""

    def test_refuses_any_other_project(self):
        for name in ("DEMO", "preview_test", "PREVIEW_TEST ", "PREVIEW_TEST 2", None):
            log = []
            with self.subTest(name), self.assertRaises(SystemExit):
                live_preview.open_project(INDEX, scene(log.append, name))
            self.assertEqual(log, ["Resolve.GetCurrentProject", "Project.GetName"])

    def test_the_snapshot_only_reads_and_sees_changes(self):
        log = []
        real = scene(log.append, "PREVIEW_TEST")
        before = live_preview.snapshot(live_preview.open_project(INDEX, real))
        self.assertEqual(reads_only(log), [])
        self.assertEqual(live_preview.differences(before, live_preview.snapshot(
            live_preview.open_project(INDEX, real))), [])
        timeline = real.GetCurrentProject().GetCurrentTimeline()
        for name, value in (("GetName", "x"), ("GetMarkers", {}), ("GetCurrentTimecode", "0")):
            with self.subTest(name), mock.patch.dict(timeline.answers, {name: value}):
                after = live_preview.snapshot(live_preview.open_project(INDEX, real))
                self.assertTrue(live_preview.differences(before, after))

    def test_the_control_checks_the_project(self):
        log = []
        with self.assertRaises(SystemExit):
            live_preview.run_for_real(INDEX, scene(log.append, "DEMO"), live_preview.CONTROL)
        self.assertEqual(reads_only(log), [])

    @unittest.skipIf(local_index() is None, "no API index on this machine")
    def test_the_live_scripts_are_accepted(self):
        for request, source in (*live_preview.SCRIPTS, live_preview.CONTROL):
            with self.subTest(request):
                self.assertEqual(check_script(source, local_index()), [])
                preview, log = play(source, local_index(), start="")
                self.assertEqual(reads_only(log), [])
                self.assertTrue(preview.changes)


def wrong_script(name, request_id):
    results = json.loads((EVALUATION / name).read_text(encoding="utf-8"))["results"]
    return next(result for result in results if result["id"] == request_id)


@unittest.skipIf(local_index() is None, "no API index on this machine")
class WrongScriptsTest(unittest.TestCase):
    """The preview shows what the wrong scripts of the evaluation really do."""

    def report(self, name, request_id):
        result = wrong_script(name, request_id)
        preview, log = play(result["script"], local_index(), start="")
        self.assertEqual(reads_only(log), [])
        preview.request = result["request"]
        return preview, " ".join(make_report(preview, local_index(), "en").split())

    first = "results-qwen3-4b-instruct.json"
    second = "results-requests-2-qwen3-4b-instruct.json"

    def test_fr_2_disables_track_1(self):
        preview, report = self.report(self.first, "fr-2")
        self.assertIn(">>> DISABLES: TimelineItem.SetClipEnabled(enabled = False)", report)
        self.assertEqual({change["object"]["track"][1] for change in preview.changes}, {1})
        self.assertIn('"Interview", video track 1', report)

    def test_en_5_cuts_the_timeline(self):
        preview, report = self.report(self.first, "en-5")
        self.assertIn(">>> CUTS: Timeline.DetectSceneCuts()", report)
        self.assertTrue(preview.incomplete)

    def test_en_6_chooses_another_timeline(self):
        _, report = self.report(self.second, "en-6")
        self.assertIn('SetCurrentTimeline(timeline = timeline "Rough cut")', report)

    def test_en_9_changes_the_clip_in_the_bin(self):
        preview, report = self.report(self.second, "en-9")
        self.assertFalse(preview.incomplete)
        self.assertIn("this is the clip in the bin", report)
        self.assertIn('"opacity" is not a documented value', report)

    def test_en_10_ignores_the_playhead(self):
        _, report = self.report(self.second, "en-10")
        self.assertIn("240 frames (10.0 s) BEFORE the playhead, which is at 01:00:10:00", report)


if __name__ == "__main__":
    unittest.main()
