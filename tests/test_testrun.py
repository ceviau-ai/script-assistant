"""Test runs, with a fake Resolve that really changes: see fake_studio.py."""

import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from script_assistant import testrun_child, testrun_text
from script_assistant.api_index import build_index
from script_assistant.cancel import Token
from script_assistant.preview import Preview
from script_assistant.preview_child import compile_script, make_globals
from script_assistant.preview_gate import Thing
from script_assistant.preview_report import make_report
from script_assistant.preview_report import view as preview_view
from script_assistant.preview_rules import CHANGES, READ_ONLY
from script_assistant.preview_sentences import SENTENCES, SWITCHES
from script_assistant.testrun import (
    LIMITS, TestRun, copy_name, delete_copy, finish_run, same_state, test_run,
)
from script_assistant.testrun_report import after_deletion, edits, report, view
from script_assistant.testrun_rules import (
    CANDIDATES, OUTSIDE, SHARED, SWITCHES_AWAY, allowed, refused_in_code,
)
from tests import fake_studio
from tests.fake_studio import PREVIEW, TESTRUN, Studio, new_state
from tests.test_checker import local_index

INDEX = build_index("", fake_studio.STUB)
CONFIG = SimpleNamespace(resolve_docs_path=None, resolve_app_path=None)
START = '''import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
if not project:
    sys.exit("No project")
timeline = project.GetCurrentTimeline()
if not timeline:
    sys.exit("No timeline")
clips = timeline.GetItemListInTrack("video", 1)
first = clips[0]
second = clips[1]
if not first or not second:
    sys.exit("No clip")
'''
MARKER = START + '''if not DRY_RUN:
    timeline.AddMarker(10, "Blue", "Hi", "", 1)
'''
COLORS = START + '''if not DRY_RUN:
    first.SetClipColor("Orange")
    second.SetClipColor("Orange")
    timeline.AddMarker(10, "Blue", "Hi", "", 1)
'''
QUICK = {**LIMITS, "grace": 0.5}


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.studio = Studio(Path(folder.name) / "studio.json")
        self.studio.save(new_state())
        for patch in (mock.patch.dict(os.environ, {"FAKE_STUDIO": str(self.studio.path)}),
                      mock.patch.dict(CANDIDATES)):
            patch.start()
            self.addCleanup(patch.stop)
        fake_studio.prove()
        self.copies = 0
        patch = mock.patch("script_assistant.testrun.copy_name", self.copy_name)
        patch.start()
        self.addCleanup(patch.stop)

    def copy_name(self, timeline):
        """Two tests in the same second would want the same name."""
        self.copies += 1
        return copy_name(timeline, datetime(2026, 1, 1, 10, 0, self.copies))

    def change(self, **values):
        state = self.studio.load()
        state.update(values)
        self.studio.save(state)

    def run_test(self, source, progress=lambda run, done, total: None, limits=QUICK, **faults):
        self.change(faults=faults)
        self.before = self.studio.load()
        run = test_run(CONFIG, INDEX, source, "the request", progress, child=TESTRUN,
                       preview_child=PREVIEW, limits=limits)
        self.after = self.studio.load()
        # Every kind of result must be readable in both languages, and be plain data.
        for language in ("fr", "en"):
            json.dumps(view(run, INDEX, language))
            self.assertTrue(report(run, INDEX, language))
        return run

    def timeline(self, number, state=None):
        found = [t for t in (state or self.studio.load())["timelines"] if t["id"] == number]
        return found[0] if found else None

    def check_original(self, run):
        """Whatever happened: the original is open again, and nothing but the copy is new."""
        self.assertTrue(run.back)
        self.assertEqual(self.after["current"], "t1")
        for number in ("t1", "t2"):
            self.assertEqual(self.timeline(number, self.after), self.timeline(number, self.before))
        self.assertEqual(self.after["project"], self.before["project"])

    def delete(self, run, accepted=None):
        return delete_copy(CONFIG, INDEX, run, accepted, child=TESTRUN)


class ResultTest(Case):
    def test_no_change(self):
        run = self.run_test(START)
        self.check_original(run)
        self.assertEqual(self.after["log"], [
            "Timeline.DuplicateTimeline", *["Project.SetCurrentTimeline"] * 4])
        self.assertRegex(run.copy_name, r"^Assembly TEST \d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d$")
        self.assertEqual(self.timeline(run.copy_id)["name"], run.copy_name)
        self.assertEqual(run.result["rest"]["changes"], [])
        self.assertTrue(run.result["matches"])
        self.assertEqual(view(run, INDEX, "en")["tone"], "good")

        shown = view(run, INDEX, "en")
        self.assertEqual((shown["copy_changes"], shown["notes"]), ([], []))

    def test_a_value_that_only_an_open_timeline_has(self):
        """Voice Isolation, for example: found in the first live test."""
        code = START + '''sound = timeline.GetItemListInTrack("audio", 1)[0]
if not sound:
    sys.exit("No sound")
if not DRY_RUN:
    sound.SetProperties({"AudioVoiceIsolationAmount": 50})
'''
        run = self.run_test(code)
        line, = view(run, INDEX, "en")["copy_changes"]
        self.assertIn("AudioVoiceIsolationAmount: 0 → 50", line)
        self.assertTrue(run.result["matches"])

    def test_readings_are_only_compared_in_the_same_state(self):
        def reading(is_open):
            return {"open": is_open, "values": {}, "names": {}}
        run = TestRun("", "", copy_before=reading(True), copy_closed=reading(False),
                      copy_open=reading(True), copy_after=reading(False))
        self.assertEqual(same_state(run), (run.copy_before, run.copy_open))
        for stopped in (None, reading(None)):  # stopped, or closed by someone during the reading
            run.copy_open = stopped
            first, last = same_state(run)
            self.assertIs(first, run.copy_closed)
            self.assertIs(last, run.copy_after)
        run.copy_after = reading(True)  # it did not go back
        self.assertIs(same_state(run)[0], run.copy_before)
        run.copy_before = None
        self.assertEqual(same_state(run), (None, None))

    def test_changes_are_only_on_the_copy(self):
        run = self.run_test(COLORS)
        self.check_original(run)
        copy = self.timeline(run.copy_id)
        self.assertEqual([clip["color"] for clip in copy["tracks"]["video"][0]["clips"]],
                         ["Orange", "Orange"])
        self.assertEqual(list(copy["markers"]), ["10"])
        self.assertTrue(run.result["matches"])
        self.assertEqual([change["state"] for change in run.changes], ["done"] * 3)
        shown = view(run, INDEX, "en")
        self.assertEqual((shown["tone"], shown["rest"]), ("good", []))
        self.assertIn('The timeline. Marker frame 10: nothing → Blue "Hi", length 1',
                      shown["copy_changes"])
        self.assertEqual(len(shown["usage"]["clips"]), 2)  # said, not hidden

    def test_the_project_is_never_saved(self):
        self.run_test(COLORS)
        self.assertFalse([name for name in self.after["log"] if "Save" in name])
        for tool in testrun_child.TOOL.values():
            self.assertFalse([name for _, name in tool if "Save" in name])
        self.assertFalse([name for _, name in CANDIDATES if "Save" in name])

    def test_a_change_that_leaks_is_seen(self):
        for source, name, words in ((MARKER, "AddMarker", 'timeline "Assembly". Marker frame 10'),
                                    (COLORS, "SetClipColor", 'bin clip "A_001.mov" (Rushes). Color')):
            with self.subTest(name):
                run = self.run_test(source, leak=name)
                shown = view(run, INDEX, "en")
                self.assertEqual(shown["tone"], "danger")
                self.assertTrue(any(words in line for line in shown["rest"]), shown["rest"])

    def test_refused_by_resolve(self):
        run = self.run_test(MARKER, refuse="AddMarker")
        self.check_original(run)
        self.assertEqual(run.changes[0]["state"], "refused")
        self.assertFalse(run.result["matches"])
        self.assertEqual(len(view(run, INDEX, "en")["missing"]), 1)

    def test_success_without_effect_is_said(self):
        run = self.run_test(START + '''if not DRY_RUN:
    timeline.SetTrackEnable("video", 1, True)
''')
        self.assertEqual(run.result["unseen"], [0])
        self.assertEqual(view(run, INDEX, "en")["tone"], "warn")

    def test_the_playhead_is_the_same_on_the_copy(self):
        state = self.studio.load()
        state["timelines"][0]["playhead"] = "01:00:02:00"
        self.studio.save(state)
        run = self.run_test(START + "print(timeline.GetCurrentTimecode())\n")
        self.assertEqual(run.said, ["01:00:02:00"])
        self.check_original(run)

    def test_append(self):
        source = START + '''pool = project.GetMediaPool()
if not pool:
    sys.exit("No pool")
bin = pool.GetCurrentFolder()
if not bin:
    sys.exit("No bin")
clip = bin.GetClipList()[0]
if not clip:
    sys.exit("No clip")
if not DRY_RUN:
    pool.AppendToTimeline([{"mediaPoolItem": clip}])
'''
        run = self.run_test(source)
        self.check_original(run)
        self.assertEqual(len(run.result["copy"]["added"]), 1)
        self.assertEqual(run.changes[0]["state"], "done", run.stop)
        run = self.run_test(source, appends_elsewhere=True)
        self.assertEqual(run.stop["code"], "wrong_place")
        self.assertEqual(view(run, INDEX, "en")["tone"], "danger")


    def test_tracks(self):
        for code, count in (('AddTrack("video")', 2), ('DeleteTrack("video", 1)', 0)):
            run = self.run_test(START + f"if not DRY_RUN:\n    timeline.{code}\n")
            self.check_original(run)
            self.assertTrue(run.result["matches"], run.result["unexplained"])
            self.assertEqual(len(self.timeline(run.copy_id)["tracks"]["video"]), count)

    def test_hidden_data_of_a_marker(self):
        """The old and the new value, in the preview, in what was done, and on the copy."""
        state = self.studio.load()
        state["timelines"][0]["markers"]["10"] = {
            "color": "Blue", "name": "Hi", "note": "", "duration": 1, "customData": "old"}
        self.studio.save(state)
        run = self.run_test(START + '''if not DRY_RUN:
    timeline.UpdateMarkerCustomData(10, "new")
    timeline.UpdateMarkerCustomData(10, "newer")
    timeline.AddMarker(20, "Red", "A", "", 1)
    timeline.UpdateMarkerCustomData(20, "mine")
''')
        self.assertTrue(run.result["matches"])
        for changes in (view(run, INDEX, "en")["changes"],
                        preview_view(Preview(**run.preview), INDEX, "en")["changes"]):
            said = " ".join(change["sentence"] for change in changes)
            for words in ('"old" → "new".', '"new" → "newer".', 'nothing → "mine".'):
                self.assertIn(words, said)
        self.assertIn('The timeline. Marker frame 10: Blue "Hi", length 1, hidden data "old" → '
                      'Blue "Hi", length 1, hidden data "newer"',
                      view(run, INDEX, "en")["copy_changes"])


class LinkedTest(Case):
    def alone(self, code):
        """What the preview says before the run."""
        run = self.run_test(START + "if not DRY_RUN:\n    " + code + "\n")
        found = [preview_view(Preview(**run.preview), INDEX, name)["alone"] for name in ("en", "fr")]
        self.assertEqual(len(found[0]), len(found[1]))
        report = make_report(Preview(**run.preview), INDEX, "en")
        self.assertEqual("LEFT ALONE" in report, bool(found[0]))
        return found[0]

    def test_the_preview_warns(self):
        line = ('Line 15: the video clip "Two" (video track 1, 01:00:04:04) would be deleted, but '
                "its audio would stay on the timeline (audio track 1, 01:00:04:04).")
        self.assertEqual(self.alone("timeline.DeleteClips([second], False)"), [line])
        self.assertEqual(self.alone('timeline.DeleteTrack("video", 1)'),
                         [line.replace("Two", "One").replace("04:04", "00:00"), line])
        self.assertIn("its video would stay", self.alone('timeline.DeleteTrack("audio", 1)')[0])

    def test_the_preview_does_not_warn_when_both_go(self):
        self.assertEqual(self.alone('timeline.DeleteTrack("video", 1)\n'
                                    '    timeline.DeleteTrack("audio", 1)'), [])
        self.assertEqual(self.alone('second.SetClipColor("Blue")'), [])

    def test_a_track_number_after_an_earlier_deletion(self):
        state = self.studio.load()
        tracks = state["timelines"][0]["tracks"]["video"]
        tracks.insert(0, {"name": "Empty", "enabled": True, "clips": []})
        self.studio.save(state)
        code = START.replace('"video", 1', '"video", 2') + '''if not DRY_RUN:
    timeline.DeleteTrack("video", 1)
    timeline.DeleteTrack("video", 1)
'''
        run = self.run_test(code)
        shown = preview_view(Preview(**run.preview), INDEX, "en")["alone"]
        self.assertEqual(len(shown), 2)  # the clips of the second track, which became the first
        self.assertEqual(len(run.result["linked"]), 2)

    def lines(self, code):
        run = self.run_test(START + "if not DRY_RUN:\n    " + code + "\n")
        self.check_original(run)
        self.assertEqual(run.changes[0]["state"], "done")
        return view(run, INDEX, "en")["linked"]

    def test_deleted(self):
        line, = self.lines("timeline.DeleteClips([second], False)")
        self.assertIn('The clip "Two" (video track 1, 01:00:04:04) was deleted.', line)
        self.assertIn('the clip "Two" (audio track 1, 01:00:04:04), did not change', line)
        self.assertIn("left alone", line)

    def test_moved_alone_or_together(self):
        line, = self.lines('second.SetPosition({"startFrame": 86700.0})')
        self.assertIn("was moved (+200 frame(s))", line)
        self.assertIn("out of sync", line)
        line, = self.lines('second.SetPosition({"startFrame": 86700.0}, True)')
        self.assertEqual(line.count("was moved (+200 frame(s))"), 2)
        self.assertNotIn("out of sync", line)

    def test_trimmed(self):
        line, = self.lines("second.SetEnd(86550.0)")
        self.assertIn("was trimmed or extended (start 0, end -50)", line)
        self.assertIn("out of sync", line)

    def test_nothing_to_say(self):
        self.assertEqual(self.lines('first.SetClipColor("Blue")'), [])


class RefusedTest(Case):
    """Nothing is copied when the test may not run."""

    def check_nothing(self, run, failed):
        self.assertEqual(run.failed, failed)
        self.assertFalse(run.duplicating)
        self.assertEqual(self.after, self.before)
        self.assertIn("Nothing was changed", view(run, INDEX, "en")["title"])

    def test_functions_that_are_not_on_the_list(self):
        pool = "pool = project.GetMediaPool()\nif not pool:\n    sys.exit('x')\n"
        for code, why in (
                ('if not DRY_RUN:\n    first.AddFlag("Red")\n', "shared"),
                ("if not DRY_RUN:\n    project.SetCurrentTimeline(timeline)\n", "switches"),
                ('if not DRY_RUN:\n    timeline.DuplicateTimeline("x")\n', "switches"),
                (pool + "if not DRY_RUN:\n    pool.DeleteTimelines([timeline])\n", "switches"),
                (pool + 'root = pool.GetRootFolder()\nif not root:\n    sys.exit("x")\n'
                 'if not DRY_RUN:\n    pool.AddSubFolder(root, "x")\n', "outside"),
                ('if not DRY_RUN:\n    resolve.OpenPage("color")\n', "not_reviewed")):
            with self.subTest(code):
                run = self.run_test(START + code)
                self.check_nothing(run, "blocked")
                self.assertEqual(run.blocked[0]["why"], why)
                self.assertIsNone(run.preview)  # refused from the code, before the preview

    def test_a_part_of_the_script_that_does_not_run(self):
        run = self.run_test(START + 'if timeline.GetTrackCount("video") > 90:\n'
                                    '    if not DRY_RUN:\n        first.AddFlag("Red")\n')
        self.check_nothing(run, "blocked")

    def test_the_same_name_on_another_object(self):
        run = self.run_test(START + '''source = first.GetMediaPoolItem()
if not source:
    sys.exit("x")
if not DRY_RUN:
    source.SetClipColor("Blue")
''')
        self.check_nothing(run, "blocked")
        self.assertEqual((run.blocked[0]["name"], run.blocked[0]["why"]),
                         ("MediaPoolItem.SetClipColor", "outside"))

    def test_another_timeline(self):
        run = self.run_test(START + '''other = project.GetTimelineByIndex(2)
if not other:
    sys.exit("x")
if not DRY_RUN:
    other.AddMarker(1, "Blue", "", "", 1)
''')
        self.check_nothing(run, "blocked")
        self.assertEqual(run.blocked[0]["why"], "other_timeline")

    def test_ripple_deletion(self):
        """Refused from the code, from the preview, and once more by the process."""
        code = START + "if not DRY_RUN:\n    timeline.DeleteClips([second], {})\n"
        run = self.run_test(code.format("True"))
        self.check_nothing(run, "blocked")
        self.assertIsNone(run.preview)
        self.assertIn("ripple deletion", view(run, INDEX, "en")["reasons"][1])
        self.assertIn("Without ripple, the deletion is allowed", view(run, INDEX, "en")["reasons"][1])
        value = START + "close = 1 < 2\nif not DRY_RUN:\n    timeline.DeleteClips([second], close)\n"
        run = self.run_test(value)
        self.check_nothing(run, "blocked")
        self.assertEqual([entry["why"] for entry in run.blocked], ["ripple"])
        with mock.patch("script_assistant.testrun.refused_in_preview", return_value=[]):
            run = self.run_test(value)
        self.assertEqual((run.stop["code"], run.changes), ("ripple", []))
        self.check_original(run)
        for allowed_one in ("False", ""):
            run = self.run_test(code.format(allowed_one).replace(", )", ")"))
            self.assertEqual(len(run.result["copy"]["removed"]), 1)

    def test_incomplete_preview(self):
        run = self.run_test(MARKER + "print(timeline.GetMarkers())\n")
        self.check_nothing(run, "preview")

    def test_checker(self):
        self.check_nothing(self.run_test("import os\n"), "refused")

    def test_not_proven(self):
        for key, found in list(CANDIDATES.items()):
            CANDIDATES[key] = fake_studio.testrun_rules.Candidate(found.effects)
        run = self.run_test(MARKER)
        self.check_nothing(run, "blocked")
        self.assertEqual(run.blocked[0]["why"], "not_proven")

    def test_the_process_checks_again(self):
        """Even if the first checks were skipped: this is what a helper on a station will do."""
        for source in ("import os\n", START + 'if not DRY_RUN:\n    first.AddFlag("Red")\n'):
            events = []
            testrun_child.run_job({"kind": "run", "source": source, "index": INDEX}, events.append,
                                  lambda job: self.fail("it must not connect"), None)
            self.assertEqual(events, [{"kind": "failed", "code": "refused"}])

    def test_not_proven_only_in_the_throwaway_project(self):
        self.change(project="REAL FILM")
        with mock.patch.dict(os.environ, {"FAKE_PROVEN": "0"}):
            run = test_run(CONFIG, INDEX, MARKER, "", throwaway=True, child=TESTRUN,
                           preview_child=PREVIEW)
        self.assertEqual(run.stop["code"], "wrong_project")
        self.assertEqual(self.studio.load()["log"], [])


class TroubleTest(Case):
    def test_the_copy_is_not_right(self):
        for faults, code in (({"duplicate": "none"}, "not_duplicated"),
                             ({"duplicate": "short"}, "copy_differs"),
                             ({"cannot_open": "copy"}, "copy_not_current")):
            with self.subTest(code):
                run = self.run_test(MARKER, **faults)
                self.assertEqual((run.failed, run.changes), (code, []))
                self.check_original(run)
                self.assertEqual(run.has_copy, code != "not_duplicated")

    def test_cannot_go_back(self):
        run = self.run_test(MARKER, cannot_open="original")
        self.assertFalse(run.back)
        shown = view(run, INDEX, "en")
        self.assertEqual(shown["tone"], "danger")
        self.assertIn("by hand", shown["facts"][0]["text"])

    def test_someone_opens_another_timeline(self):
        run = self.run_test(COLORS, someone_switches_after=1)
        self.assertEqual(run.stop["code"], "place_changed")
        self.assertEqual([change["state"] for change in run.changes], ["done"])
        self.check_original(run)

    def test_the_script_fails(self):
        run = self.run_test(MARKER + "print(1 / 0)\n")
        self.assertEqual(run.failed, "preview")  # already seen by the preview
        run = self.run_test(COLORS, **{"raise": "AddMarker"})
        self.assertIn("Resolve failed", run.crash["text"])
        self.assertEqual([change["state"] for change in run.changes], ["done", "done", "error"])
        self.check_original(run)

    def test_the_script_reaches_the_original_by_its_name(self):
        """The preview sees the open timeline. During the test, that name is the original."""
        run = self.run_test(START + '''found = None
for number in range(1, project.GetTimelineCount() + 1):
    one = project.GetTimelineByIndex(number)
    if one and one.GetName() == "Assembly":
        if not DRY_RUN:
            one.AddMarker(1, "Blue", "", "", 1)
''')
        self.assertEqual((run.stop or {}).get("code"), "other_timeline", run.failed)
        self.check_original(run)

    def test_too_long_between_changes(self):
        run = self.run_test(COLORS + "while True:\n    pass\n", limits={**QUICK, "previewing": 1})
        self.assertEqual(run.failed, "preview")
        self.assertEqual(self.after["log"], [])

    def test_too_long_during_a_change(self):
        """The change was made, but its answer never came: that is what must be said."""
        run = self.run_test(COLORS, limits={**QUICK, "running": 1}, hang_after="AddMarker")
        self.assertEqual(run.timed_out, "running")
        self.assertEqual([change["state"] for change in run.changes], ["done", "done", "sent"])
        self.check_original(run)
        shown = view(run, INDEX, "en")
        self.assertEqual(shown["changes"][0]["state"], "RESULT UNKNOWN")
        self.assertTrue(any("Marker frame 10" in line for line in shown["copy_changes"]))
        self.assertFalse(run.result["matches"])

    def cancel_when(self, ready, source=COLORS, **faults):
        token = Token()

        def progress(run, done, total):
            if ready(run):
                threading.Thread(target=token.cancel).start()
        with token.active():
            return self.run_test(source, progress, **faults)

    def test_cancel(self):
        run = self.cancel_when(lambda run: len(run.changes) == 1, slow="SetClipColor")
        self.assertTrue(run.cancelled)
        self.assertFalse(run.finished)
        self.assertIn(len(run.changes), (1, 2))
        self.assertEqual({change["state"] for change in run.changes}, {"done"})
        self.check_original(run)
        self.assertIsNotNone(run.result)
        self.assertIn("cancelled", view(run, INDEX, "en")["title"])
        self.assertEqual({change["read"] for change in run.result["copy"]["clips"]},
                         {"GetClipColor"})
        self.assertEqual(run.result["unexplained"], [])
        for language, words in (("en", "could not be compared"), ("fr", "pas pu être comparés")):
            note = view(run, INDEX, language)["notes"][0]
            self.assertIn("Voice Isolation", note)
            self.assertIn("Dialogue Leveler", note)
            self.assertIn(words, note)

    def test_cancel_before_the_copy(self):
        for phase in ("previewing", "reading"):
            with self.subTest(phase):
                run = self.cancel_when(lambda run: run.phase == phase, slow="GetMarkers")
                self.assertTrue(run.cancelled)
                self.assertFalse(run.duplicating)
                self.assertEqual(self.after["log"], [])

    def test_cancel_during_the_copy(self):
        run = self.cancel_when(lambda run: run.duplicating, slow="DuplicateTimeline")
        self.assertTrue(run.cancelled)
        self.check_original(run)
        self.assertIsNotNone(run.copy_id)  # found again by its name
        self.assertIsNotNone(self.timeline(run.copy_id))

    def test_a_problem_of_the_page_does_not_stop_the_way_back(self):
        def progress(run, done, total):
            raise RuntimeError("the database is full")
        with mock.patch("sys.stderr"):
            self.check_original(self.run_test(MARKER, progress))

    def test_finish_after_a_stop_of_the_program(self):
        saved = {}

        def progress(run, done, total):
            if run.changes and run.phase == "running":
                saved["run"] = json.loads(json.dumps(vars(run)))
        self.run_test(MARKER, progress)
        self.change(current=saved["run"]["copy_id"])  # as if it had never gone back
        run = fake_studio_run(saved["run"])
        finish_run(CONFIG, INDEX, run, child=TESTRUN)
        self.assertTrue(run.back)
        self.assertEqual(self.studio.load()["current"], "t1")
        self.assertEqual(run.result["rest"]["changes"], [])

    def test_finish_in_another_project_changes_nothing(self):
        run = self.run_test(MARKER)
        self.change(project_id="p2", log=[], current="t2")
        run.result, run.before = None, {"names": {}, "values": {}}
        finish_run(CONFIG, INDEX, run, child=TESTRUN)
        self.assertEqual((run.back, run.result, run.detail), (False, None, "other_project"))
        self.assertEqual(self.studio.load()["log"], [])


def fake_studio_run(values):
    return TestRun(**values)


class DeleteTest(Case):
    def test_delete(self):
        run = self.run_test(COLORS)
        self.assertEqual(self.delete(run)["status"], "deleted")
        self.assertEqual([t["id"] for t in self.studio.load()["timelines"]], ["t1", "t2"])
        self.assertEqual(self.studio.load()["current"], "t1")
        self.assertEqual(self.delete(run)["status"], "gone")

    def edit(self, run, color):
        state = self.studio.load()
        self.timeline(run.copy_id, state)["tracks"]["video"][0]["clips"][0]["color"] = color
        self.studio.save(state)

    def test_an_edited_copy_is_asked_again(self):
        run = self.run_test(MARKER)
        self.edit(run, "Pink")
        answer = self.delete(run)
        self.assertEqual(answer["status"], "edited")
        self.assertIsNotNone(self.timeline(run.copy_id))
        self.assertIn("Color: nothing → Pink", edits(answer, run, "en")[0])
        self.edit(run, "Lime")  # edited again before the answer: that was not confirmed
        again = self.delete(run, answer["digest"])
        self.assertEqual(again["status"], "edited")
        self.assertEqual(self.delete(run, again["digest"])["status"], "deleted")

    def test_a_renamed_or_used_copy_is_edited(self):
        run = self.run_test(MARKER)
        state = self.studio.load()
        self.timeline(run.copy_id, state)["name"] = "My best version"
        self.studio.save(state)
        self.assertEqual(self.delete(run)["status"], "edited")

    def test_not_known(self):
        run = self.run_test(MARKER)
        run.copy_after = None
        self.assertEqual(self.delete(run)["status"], "edited")

    def deleted(self, run, playhead=None, **faults):
        """Delete the copy, and return what the tool says about it."""
        state = self.studio.load()
        state["faults"] = faults
        if playhead:
            self.timeline("t1", state)["playhead"] = playhead
        self.studio.save(state)
        answer = self.delete(run)
        self.assertEqual(answer["status"], "deleted")
        run.deletion = {"usage": answer["usage"], "playhead": answer["playhead"]}
        after_deletion(run, "fr")
        return [(fact["ok"], fact["text"]) for fact in after_deletion(run, "en")]

    def test_the_usage_goes_back(self):
        run = self.run_test(MARKER)
        self.assertIn("Expected while the copy exists", view(run, INDEX, "en")["usage"]["text"])
        self.assertEqual(self.deleted(run), [(True, "The usage counts of 2 clip(s) went back.")])

    def test_the_usage_does_not_go_back(self):
        (ok, text), = self.deleted(self.run_test(MARKER), usage_stuck=True)
        self.assertFalse(ok)
        self.assertIn("A_001.mov: 3 → 5", text)

    def test_the_playhead_is_put_back(self):
        facts = self.deleted(self.run_test(MARKER), "01:00:02:00", playhead_jumps=True)
        self.assertEqual(facts[1], (True, "The playhead was put back in its place."))
        self.assertEqual(self.timeline("t1")["playhead"], "01:00:02:00")

    def test_the_playhead_was_after_the_last_image(self):
        for jumps in (False, True):
            facts = self.deleted(self.run_test(MARKER), "01:00:08:08", playhead_jumps=jumps)
            self.assertTrue(facts[1][0])
            self.assertIn("on the last image (01:00:08:07): this is normal", facts[1][1])
            self.assertEqual(self.timeline("t1")["playhead"], "01:00:08:07")

    def test_when_the_copy_is_open(self):
        run = self.run_test(MARKER)
        self.change(current=run.copy_id)
        self.assertEqual(self.delete(run)["status"], "deleted")
        self.assertEqual(self.studio.load()["current"], "t1")

    def test_only_the_copy_of_this_test(self):
        run = self.run_test(MARKER)
        run.copy_id = "t1"
        self.assertEqual(self.delete(run)["code"], "not_a_copy")
        self.assertEqual(len(self.studio.load()["timelines"]), 3)

    def test_problems(self):
        run = self.run_test(MARKER)
        self.change(faults={"cannot_delete": True})
        self.assertEqual(self.delete(run)["code"], "not_deleted")
        self.change(project_id="p2")
        self.assertEqual(self.delete(run)["code"], "other_project")


class ConnectionTest(unittest.TestCase):
    """scriptapp("Resolve"), which starts every script that the model writes."""

    def refused(self, code):
        source = "import DaVinciResolveScript as dvr\n" + code
        return [entry["name"] for entry in refused_in_code(source, INDEX)]

    def test_only_the_exact_call(self):
        self.assertEqual(self.refused('resolve = dvr.scriptapp("Resolve")'), [])
        for code in ('dvr.scriptapp("Fusion")', 'dvr.scriptapp(app="Resolve")', "dvr.scriptapp()",
                     'dvr.scriptapp("Resolve", 1)', 'name = "Resolve"\ndvr.scriptapp(name)',
                     'connect = dvr.scriptapp\nconnect("Resolve")', 'timeline.scriptapp("Resolve")',
                     'dvr.scriptapp("Resolve")\ndvr.scriptapp("Other")'):
            with self.subTest(code):
                self.assertEqual(self.refused(code), ["scriptapp"])

    def test_it_gives_the_stand_in(self):
        """The same one as the preview, for each way to import. Never Resolve's own function."""
        gate = testrun_child.RunGate(INDEX, None, None, "run")
        stand_in = Thing(gate, "Resolve", object())
        for code in ("import DaVinciResolveScript as dvr\nfound = dvr.scriptapp('Resolve')",
                     "from DaVinciResolveScript import scriptapp\nfound = scriptapp('Resolve')"):
            names = make_globals(stand_in, None)
            exec(compile_script("DRY_RUN = True\n" + code), names)
            self.assertIs(names["found"], stand_in)
        with self.assertRaises(ValueError):
            names["scriptapp"]("Fusion")
        self.assertNotIn("DaVinciResolveScript", sys.modules)


class RulesTest(unittest.TestCase):
    def test_nothing_is_allowed_without_a_proof(self):
        for (owner, name), found in CANDIDATES.items():
            self.assertEqual(allowed(owner, name), bool(found.proven))
            self.assertIn(name, CHANGES)
            self.assertTrue(name in SENTENCES or name in SWITCHES or f"{owner}.{name}" in SENTENCES,
                            name)

    def test_what_the_owner_named_is_never_a_candidate(self):
        names = {name for _, name in CANDIDATES}
        self.assertFalse(names & (SHARED | SWITCHES_AWAY | OUTSIDE))
        self.assertFalse(allowed("TimelineItem", "AddFlag", throwaway=True))

    def test_every_effect_can_be_read(self):
        reads = frozenset().union(*READ_ONLY.values()) | {"items"}
        for key, found in CANDIDATES.items():
            self.assertLessEqual(found.effects, reads, key)

    def test_a_script_never_reaches_what_the_tool_uses(self):
        for tool in testrun_child.TOOL.values():
            self.assertFalse(tool & CANDIDATES.keys())

    @unittest.skipIf(local_index() is None, "no API index on this machine")
    def test_candidates_exist(self):
        known = {(f["object"], f["name"]) for f in local_index()["functions"]}
        self.assertLessEqual(set(CANDIDATES), known)
        self.assertEqual(refused_in_code("x.AddMarker()", local_index(), throwaway=True), [])

    def test_same_text_in_both_languages(self):
        def shape(value):
            return {key: shape(item) for key, item in value.items()} if isinstance(
                value, dict) else sorted(set(__import__("re").findall(r"\{\w+\}", value)))
        for text in (testrun_text.TEXT, testrun_text.FIELDS, testrun_text.FAILED,
                     testrun_text.PAGE_TEXT):
            self.assertEqual(shape(text["fr"]), shape(text["en"]))


if __name__ == "__main__":
    unittest.main()
