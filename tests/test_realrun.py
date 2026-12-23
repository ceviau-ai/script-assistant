"""Real runs, with a fake Resolve that really changes: see fake_studio.py."""

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from script_assistant import realrun_rules
from script_assistant.api_index import build_index
from script_assistant.cancel import Token
from script_assistant.checker import check_script
from script_assistant.preview import Preview
from script_assistant.preview_report import make_report
from script_assistant.preview_report import view as preview_view
from script_assistant.preview_rules import CHANGES
from script_assistant.realrun import LIMITS, finish_run, prepare, real_run, undo_run
from script_assistant.realrun_report import confirm_view, report, view
from tests import fake_studio
from tests.fake_studio import PREVIEW, REALRUN, Studio, cut_state, part

INDEX = build_index("", fake_studio.STUB)
CONFIG = SimpleNamespace(resolve_docs_path=None, resolve_app_path=None)
SCRIPT = (Path(__file__).parent.parent / "scripts" / "subclips_in_out.py").read_text("utf-8")
T = 86400  # the first frame of the timeline
QUICK = {**LIMITS, "grace": 0.5}


def simple():
    """Linked picture and sound that cross In, then one clip of another frame rate, then a WAV."""
    return cut_state(
        [[part("v1", T, T + 200, "f1", 500, ["a1"]), part("v2", T + 200, T + 400, "f2", 50)]],
        [[part("a1", T, T + 200, "f1", 500, ["v1"])], [part("a2", T + 150, T + 250, "f3", 1000)]])


def ranges(run):
    return [(entry["name"], entry["start"], entry["end"]) for change in run.preview["changes"]
            for entry in change.get("subclips", ())]


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.studio = Studio(Path(folder.name) / "studio.json")
        self.studio.save(simple())
        for patch in (mock.patch.dict(os.environ, {"FAKE_STUDIO": str(self.studio.path)}),
                      mock.patch.dict(realrun_rules.ADDS_ONLY)):
            patch.start()
            self.addCleanup(patch.stop)
        fake_studio.prove_adds()

    def edit(self, change):
        state = self.studio.load()
        change(state)
        self.studio.save(state)

    def fault(self, **faults):
        self.edit(lambda state: state.update(faults=faults))

    def prepare(self, source=SCRIPT, state=None):
        if state:
            self.studio.save(state)
        self.before = self.studio.load()
        run = prepare(CONFIG, INDEX, source, "the request", preview_child=PREVIEW)
        self.assertEqual(self.studio.load(), self.before)  # nothing is ever changed here
        self.readable(run)
        return run

    def readable(self, run):
        """Every kind of result can be shown in both languages, and is plain data."""
        for language in ("fr", "en"):
            json.dumps(view(run, language))
            self.assertTrue(report(run, language))
            if run.preview:
                found = Preview(**run.preview)
                self.assertTrue(make_report(found, INDEX, language))
                json.dumps(preview_view(found, INDEX, language))
            if run.ready:
                json.dumps(confirm_view(run, language))

    def go(self, run, source=SCRIPT, progress=lambda run, done, total: None, limits=QUICK):
        real_run(CONFIG, INDEX, source, run, progress, child=REALRUN, preview_child=PREVIEW,
                 limits=limits)
        self.after = self.studio.load()
        json.dumps(vars(run))
        self.readable(run)
        return run

    def undo(self, run, accepted=None):
        return undo_run(CONFIG, INDEX, run, accepted, child=REALRUN)

    def check_only_added(self):
        """Every object that was there is exactly as before. Return the new bin and its clips."""
        for number, clip in self.before["clips"].items():
            self.assertEqual(self.after["clips"][number], clip)
        self.assertEqual(self.after["timelines"], self.before["timelines"])
        self.assertEqual(self.after["current"], self.before["current"])
        self.assertEqual(self.after.get("folder", "b1"), "b1")
        new = set(self.after["bins"]) - set(self.before["bins"])
        self.assertEqual(len(new), 1)
        found = self.after["bins"][new.pop()]
        self.assertEqual(set(self.after["clips"]) - set(self.before["clips"]), set(found["clips"]))
        return found


class SubclipTest(Case):
    def test_the_checker_accepts_the_script(self):
        self.assertEqual(check_script(SCRIPT, INDEX), [])

    def test_run_and_undo(self):
        run = self.prepare()
        self.assertTrue(run.ready, vars(run))
        # f1: cut at In. f2: 25 fps, 100 frames of the timeline are 104.17 of the source.
        self.assertEqual(ranges(run), [("A_010.mov", 600, 699), ("B_020.mov", 50, 154),
                                       ("SOUND_1.wav", 1000, 1099)])
        self.go(run)
        self.assertTrue(run.finished and run.back, vars(run))
        self.assertEqual((run.failed, run.stop, run.crash), ("", None, None))
        self.assertEqual(run.result["rest"]["changes"], [])
        self.assertEqual([entry["problem"] for entry in run.result["made"]], ["", "", ""])
        self.assertEqual(run.result["missing"], 0)
        found = self.check_only_added()
        self.assertEqual(found["name"], "Assembly subclips")
        self.assertEqual([self.after["clips"][n]["tc"] for n in found["clips"]],
                         ["10:00:25:00", "00:00:02:00", "10:00:31:16"])
        answer = self.undo(run)
        self.assertEqual((answer["status"], answer["undone"]["kept"]), ("undone", False), answer)
        self.assertEqual(answer["undone"]["rest"]["changes"], [])
        self.assertEqual(answer["undone"]["left"], [])
        now = self.studio.load()
        for name in ("clips", "bins", "timelines", "current"):
            self.assertEqual(now[name], self.before[name])
        self.assertEqual(self.undo(run)["status"], "gone")

    def skips(self, run):
        return [(entry["name"], entry["why"]) for entry in run.preview["coverage"]["skipped"]]

    def test_what_is_skipped(self):
        """Multicam clips first. Nothing of this depends on the messages of the script."""
        run = self.prepare(state=cut_state([
            [part("v1", T, T + 120, "f6"), part("v2", T + 120, T + 140, "f5"),
             part("v3", T + 140, T + 160, "f4", linked=["a3"]),
             part("v4", T + 160, T + 180, "f1", speed=50.0),
             part("v5", T + 180, T + 200, "", shape="generator"),
             part("v6", T + 200, T + 220, "f1", 100)],
            [part("w1", T + 95, T + 105, "", shape="transition"),
             part("w2", T + 300, T + 320, "f4")]],
            [[part("a3", T + 140, T + 160, "f4", linked=["v3"])]]))
        self.assertTrue(run.ready, vars(run))
        self.assertEqual(self.skips(run), [
            ("Multi 1", "multicam"), ("Scene 1", "compound"), ("Title", "generated"),
            ("C_030.mov", "offline"), ("A_010.mov", "speed")])
        self.assertEqual(run.preview["coverage"]["skipped"][0]["tracks"],
                         [["video", 1], ["audio", 1]])
        self.assertEqual(run.preview["coverage"]["clips"], 6)
        self.assertEqual(ranges(run), [("A_010.mov", 100, 119)])

    def test_a_clip_that_the_script_forgets_is_said(self):
        shorter = SCRIPT.replace('for kind in ("video", "audio"):\n    for track',
                                 'for kind in ("video",):\n    for track')
        self.assertNotEqual(shorter, SCRIPT)
        run = self.prepare(shorter)
        self.assertEqual(self.skips(run), [("SOUND_1.wav", "missed")])

    def test_only_the_sound_of_a_video_file(self):
        run = self.prepare(state=cut_state([[]], [[part("a1", T, T + 400, "f1")]]))
        self.assertEqual(run.preview["coverage"]["sound_only"], [0])
        run = self.prepare(state=cut_state([[]], [[part("a1", T, T + 400, "f3")]]))
        self.assertEqual(run.preview["coverage"]["sound_only"], [])

    def test_the_four_defaults(self):
        # 1. Linked picture and sound of different lengths: one subclip covers both.
        run = self.prepare(state=cut_state(
            [[part("v1", T + 120, T + 200, "f1", 520, ["a1"])]],
            [[part("a1", T + 110, T + 210, "f1", 510, ["v1"])]]))
        self.assertEqual(ranges(run), [("A_010.mov", 510, 609)])
        # 2. The same part twice makes one, another part of the same file another one.
        run = self.prepare(state=cut_state([[part("v1", T + 120, T + 140, "f1", 20),
                                             part("v2", T + 140, T + 160, "f1", 20),
                                             part("v3", T + 160, T + 180, "f1", 90)]]))
        self.assertEqual(ranges(run), [("A_010.mov", 20, 39), ("A_010.mov", 90, 109)])
        self.assertEqual(self.skips(run), [])
        # 4. Disabled clips and tracks are included.
        state = cut_state([[part("v1", T + 120, T + 140, "f1", enabled=False)]])
        state["timelines"][0]["tracks"]["video"][0]["enabled"] = False
        self.assertEqual(ranges(self.prepare(state=state)), [("A_010.mov", 0, 19)])

    def test_no_range(self):
        for marks in (None, (None, 200), (100, None)):
            state = simple()
            state["timelines"][0]["marks"] = marks and {
                kind: {"in": marks[0], "out": marks[1]} for kind in ("video", "audio")}
            run = self.prepare(state=state)
            self.assertEqual((run.failed, run.ready), ("script_stopped", False))
            self.assertIn("no In point or no Out point", run.preview["exit"]["text"])

    def test_edges_of_the_range(self):
        """Out is included, and a clip that only touches the range is not in it."""
        run = self.prepare(state=cut_state([[
            part("v1", T, T + 100, "f1"), part("v2", T + 100, T + 101, "f1", 7),
            part("v3", T + 299, T + 330, "f1", 40), part("v4", T + 330, T + 350, "f1")]]))
        self.assertEqual(ranges(run), [("A_010.mov", 7, 7), ("A_010.mov", 40, 40)])

    def test_the_name_of_the_bin(self):
        self.go(self.prepare())
        run = self.go(self.prepare())
        self.assertEqual(self.after["bins"][run.bin_id]["name"], "Assembly subclips 2")


ADD = """import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
pool, storage = project.GetMediaPool(), resolve.GetMediaStorage()
root = pool.GetRootFolder()
item = timeline.GetItemListInTrack("video", 1)[0]
clip = item.GetMediaPoolItem() if item else None
if not root or not clip:
    sys.exit("Nothing to add")
path = clip.GetClipProperty("File Path")
if not DRY_RUN:
    new = pool.AddSubFolder(root, "New")
    if not new:
        sys.exit("No bin")
"""
OPEN = "    pool.SetCurrentFolder(new)\n"
ONE = '    storage.AddItemListToMediaPool([{"media": path, "startFrame": 0, "endFrame": 9}])\n'


class RefusedTest(Case):
    def refused(self, source, failed, why=None):
        run = self.prepare(source)
        self.assertEqual((run.failed, run.ready), (failed, False), vars(run))
        if why:
            self.assertEqual([entry["why"] for entry in run.blocked], [why])
        with self.assertRaises(ValueError):
            self.go(run, source)
        self.assertEqual(self.after if hasattr(self, "after") else self.before, self.before)

    def test_accepted(self):
        self.assertTrue(self.prepare(ADD + OPEN + ONE).ready)

    def test_only_the_list(self):
        for line in ('timeline.SetName("x")', 'clip.SetClipColor("Orange")',
                     "pool.DeleteClips([clip])", 'timeline.AddTrack("video")',
                     "pool.AppendToTimeline([{'mediaPoolItem': clip}])"):
            with self.subTest(line):
                self.refused(ADD + OPEN + ONE + f"    {line}\n", "blocked", "not_adds")

    def test_order_and_bins(self):
        cases = (("    pool.SetCurrentFolder(root)\n" + ONE, "other_bin"),
                 (OPEN + ONE + "    pool.SetCurrentFolder(root)\n" + ONE, "order"),
                 (OPEN + ONE + '    pool.AddSubFolder(root, "Second")\n', "order"),
                 (OPEN + ONE.replace(', "startFrame": 0, "endFrame": 9', ""), "no_frames"),
                 (OPEN + ONE.replace('"startFrame": 0', '"startFrame": 90'), "no_frames"),
                 (OPEN + ONE.replace("}]", '}, {"media": path, "startFrame": 3, "endFrame": 4}]'),
                  "one_by_one"))
        for code, why in cases:
            with self.subTest(code):
                self.refused(ADD + code, "blocked", why)

    def test_a_subclip_that_is_not_in_the_range(self):
        extra = ('    storage.AddItemListToMediaPool([{"media": subclips[0][0], "startFrame": 1, '
                 '"endFrame": 2}])\n')
        self.refused(SCRIPT + extra, "blocked", "strange")

    def test_other_reasons(self):
        self.refused(ADD.split("if not DRY_RUN")[0], "nothing")
        self.refused(ADD + ONE, "preview")  # the open bin is not known
        self.refused(ADD + OPEN + ONE.replace("path", '"/Volumes/Footage/A_010.mov"'), "refused")

    def test_nothing_is_allowed_without_a_proof(self):
        with mock.patch.dict(realrun_rules.ADDS_ONLY,
                             {key: "" for key in realrun_rules.ADDS_ONLY}):
            self.refused(SCRIPT, "blocked", None)
        self.assertEqual({key[1] for key in realrun_rules.ADDS_ONLY} - CHANGES, set())

    def test_the_process_checks_again(self):
        """Even if the parent says yes, the process refuses what is not proven."""
        run = self.prepare()
        with mock.patch.dict(os.environ, {"FAKE_PROVEN": "0"}):
            self.go(run)
        self.assertEqual((run.failed, run.changed), ("refused", False))
        self.assertEqual(self.after, self.before)

    def test_edited_after_the_confirmation(self):
        def move(state):
            state["timelines"][0]["tracks"]["video"][0]["clips"][1]["end"] -= 150

        def mark(state):
            state["timelines"][0]["marks"]["video"]["in"] = 120
            state["timelines"][0]["marks"]["audio"]["in"] = 120

        def other(state):
            state["current"] = "t2"
        for change, failed in ((move, "different"), (mark, "different"), (other, "")):
            with self.subTest(change.__name__):
                run = self.prepare(state=simple())
                self.edit(change)
                self.before = self.studio.load()
                self.go(run)
                self.assertTrue(run.failed)
                if failed:
                    self.assertEqual(run.failed, failed)
                self.assertFalse(run.changed)
                self.assertEqual(self.after, self.before)


class TroubleTest(Case):
    def test_a_script_that_does_something_else(self):
        """The preview and the real run give another answer: the run stops before the call."""
        run = self.prepare()
        run.preview["changes"][3]["subclips"][0]["end"] += 1  # as if this had been confirmed
        with mock.patch("script_assistant.realrun.digest", return_value=run.digest):
            self.go(run)
        self.assertEqual(run.stop["code"], "not_confirmed")
        self.assertEqual((len(run.clips), run.back), (1, True))
        self.check_only_added()

    def test_wrong_subclips_are_seen(self):
        for fault, problem in (({"late_by": 3}, "tc"), ({"short": 1}, "frames")):
            with self.subTest(problem):
                run = self.prepare(state=simple())
                self.fault(**fault)
                self.go(run)
                self.assertEqual({entry["problem"] for entry in run.result["made"]}, {problem})
                self.assertEqual(self.undo(run)["status"], "undone")

    def test_other_changes_are_seen(self):
        run = self.prepare()
        self.fault(leak="AddItemListToMediaPool")
        self.go(run)
        self.assertEqual({change["read"] for change in run.result["rest"]["changes"]},
                         {"GetClipColor"})

    def test_added_in_another_bin(self):
        run = self.prepare()
        self.fault(adds_elsewhere=True)
        self.go(run)
        self.assertTrue(run.result["rest"]["changes"])

    def test_resolve_refuses(self):
        run = self.prepare()
        self.fault(fails_at=2)
        self.go(run)
        self.assertEqual([change["state"] for change in run.changes],
                         ["done", "done", "done", "refused"])
        self.assertEqual((len(run.clips), run.result["missing"]), (1, 2))
        self.assertIn("could not make", run.exit["text"])
        self.assertEqual(self.undo(run)["status"], "undone")
        self.assertEqual(self.studio.load()["bins"], self.before["bins"])

    def test_the_bin_cannot_be_opened(self):
        run = self.prepare()
        self.fault(cannot_open_bin="b1")
        self.go(run)
        self.assertFalse(run.back)
        self.assertTrue(run.can_undo)

    def test_stopped_during_a_call(self):
        """The answer never came, but what was added is found, and can be undone."""
        for name, clips in (("AddSubFolder", 0), ("AddItemListToMediaPool", 1)):
            with self.subTest(name):
                run = self.prepare(state=simple())
                self.fault(hang_after=name)
                self.go(run, limits={**QUICK, "running": 1})
                self.assertEqual(run.timed_out, "running")
                self.assertEqual(run.changes[-1]["state"], "sent")
                self.assertEqual((bool(run.bin_id), len(run.clips)), (True, clips))
                self.assertEqual(run.result["rest"]["changes"], [])
                self.fault()
                self.assertEqual(self.undo(run)["status"], "undone")
                self.assertEqual(self.studio.load()["clips"], self.before["clips"])

    def test_cancel(self):
        run, token = self.prepare(), Token()
        self.fault(slow="AddItemListToMediaPool")

        def progress(run, done, total):
            if run.clips:
                threading.Thread(target=token.cancel).start()
        with token.active():
            self.go(run, progress=progress)
        self.assertTrue(run.cancelled and run.back, vars(run))
        self.assertIn(len(run.clips), (1, 2))
        self.check_only_added()
        self.assertEqual(self.undo(run)["status"], "undone")

    def test_stopped_before_a_subclip_is_described(self):
        """Resolve made it, but the process ended before it said which one."""
        run = self.prepare()
        self.fault(hang_before="GetClipProperty", hang_after_adding=2)
        self.go(run, limits={**QUICK, "running": 1})
        self.assertEqual((run.timed_out, run.changes[-1]["state"], len(run.clips)),
                         ("running", "done", 2))
        self.assertEqual([entry["problem"] for entry in run.result["made"]], ["", ""])
        self.assertEqual(run.result["rest"]["changes"], [])

    def test_a_cancel_waits_until_the_subclip_is_known(self):
        """At any moment of the run, nothing is added without being in the list of the Undo."""
        for wait in range(4, 40, 5):
            with self.subTest(wait):
                run, token, seen = self.prepare(state=simple()), Token(), []

                def progress(run, done, total):
                    if run.phase == "running":
                        seen.append(done)
                        if len(seen) == wait // 4:
                            token.cancel()
                with token.active():
                    self.go(run, progress=progress)
                if run.changed:
                    self.assertEqual(run.result["rest"]["changes"], [])
                    self.assertEqual(self.undo(run)["status"], "undone")
                self.assertEqual(self.studio.load()["clips"], self.before["clips"])

    def test_finish_after_a_stop_of_the_program(self):
        kept = []

        def progress(run, done, total):
            if len(run.clips) == 2 and not kept:
                kept.append(json.dumps(vars(run)))
        run = self.go(self.prepare(), progress=progress)
        again = type(run)(**json.loads(kept[0]))
        finish_run(CONFIG, INDEX, again, child=REALRUN)
        self.assertTrue(again.back and again.result)
        # The third one was asked for, but its answer was not saved: it is found again.
        self.assertEqual((len(again.clips), again.result["rest"]["changes"]), (3, []))


class UndoTest(Case):
    def setUp(self):
        super().setUp()
        self.run_ = self.go(self.prepare())

    def test_used_in_a_timeline(self):
        clip = self.run_.clips[1]["id"]

        def use(state):
            state["timelines"][1]["tracks"]["video"][0]["clips"].append(
                part("x1", T + 500, T + 520, clip))
            state["clips"][clip]["usage"] = 1
        self.edit(use)
        before = self.studio.load()
        answer = self.undo(self.run_)
        self.assertEqual(answer["status"], "used")
        self.assertEqual([(entry["id"], entry["timelines"]) for entry in answer["clips"]],
                         [(clip, ["Other"])])
        self.assertEqual(self.studio.load(), before)

    def test_edited_since(self):
        clip = self.run_.clips[0]["id"]
        self.edit(lambda state: state["clips"][clip].update(name="My choice"))
        before = self.studio.load()
        answer = self.undo(self.run_)
        self.assertEqual(answer["status"], "edited")
        self.assertEqual([change["read"] for change in answer["changes"]], ["GetName"])
        self.assertEqual(self.studio.load(), before)
        self.edit(lambda state: state["clips"][clip].update(name="Another"))
        self.assertEqual(self.undo(self.run_, answer["digest"])["status"], "edited")  # again
        answer = self.undo(self.run_, self.undo(self.run_)["digest"])
        self.assertEqual(answer["status"], "undone")

    def test_the_open_bin_stays_open(self):
        """Resolve opens the first bin of the project when a bin is deleted."""
        answer = self.undo(self.run_)
        self.assertEqual(answer["undone"]["rest"]["changes"], [])
        self.assertEqual(self.studio.load()["folder"], "b1")

    def test_the_new_bin_was_open(self):
        self.edit(lambda state: state.update(folder=self.run_.bin_id))
        answer = self.undo(self.run_)
        self.assertEqual(answer["undone"]["rest"]["changes"], [])
        self.assertEqual(self.studio.load()["folder"], "b0")  # the bin that contained it

    def test_a_bin_with_something_else_stays(self):
        def move(state):
            state["bins"]["b1"]["clips"].remove("m1")
            state["bins"][self.run_.bin_id]["clips"].append("m1")
        self.edit(move)
        answer = self.undo(self.run_)
        self.assertEqual(answer["status"], "edited")
        answer = self.undo(self.run_, answer["digest"])
        self.assertTrue(answer["undone"]["kept"])
        self.assertEqual((answer["undone"]["left"], answer["undone"]["rest"]["changes"]), ([], []))
        now = self.studio.load()
        self.assertEqual(now["bins"][self.run_.bin_id]["clips"], ["m1"])
        self.assertIn("m1", now["clips"])

    def test_a_subclip_that_is_gone(self):
        clip = self.run_.clips[0]["id"]

        def delete(state):
            del state["clips"][clip]
            state["bins"][self.run_.bin_id]["clips"].remove(clip)
        self.edit(delete)
        self.assertEqual(self.undo(self.run_)["status"], "undone")
        self.assertEqual(self.studio.load()["bins"], self.before["bins"])

    def test_never_what_was_there_before(self):
        before = self.studio.load()
        self.run_.clips[0]["id"] = "m1"
        self.assertEqual(self.undo(self.run_)["code"], "not_ours")
        self.assertEqual(self.studio.load(), before)

    def test_problems(self):
        self.edit(lambda state: state.update(project_id="p9"))
        self.assertEqual(self.undo(self.run_)["code"], "other_project")
        self.edit(lambda state: state.update(project_id="p1", faults={"cannot_delete": True}))
        answer = self.undo(self.run_)
        self.assertEqual((answer["status"], len(answer["undone"]["left"])), ("undone", 3))
        self.assertTrue(answer["undone"]["kept"])

    def test_the_new_bin_is_open(self):
        self.edit(lambda state: state.update(folder=self.run_.bin_id))
        answer = self.undo(self.run_)
        self.assertEqual((answer["status"], answer["undone"]["rest"]["changes"]), ("undone", []))
        self.assertEqual(self.studio.load()["folder"], "b0")


if __name__ == "__main__":
    unittest.main()
