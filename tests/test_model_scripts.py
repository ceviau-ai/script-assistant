"""Scripts written by the model, exactly as it wrote them, through the whole path.

The tests of the other files use scripts written by hand, and those missed a real problem: every
script of the model starts with scriptapp("Resolve"), which a test run refused. Here, the scripts
that the checker accepted in the evaluation go through the checker, the preview, the test on a
copy, the result and the deletion of the copy, with the fake Resolve.
"""

import json
import re
import unittest
from pathlib import Path

from script_assistant.checker import check_script
from script_assistant.preview import run_preview
from script_assistant.testrun_report import view
from tests import fake_studio
from tests.fake_studio import PREVIEW
from tests.test_assistant import USER
from tests.test_checker import local_index
from tests.test_testrun import CONFIG, INDEX, Case
from tests.test_trials import Case as PageCase

EVALUATION = Path(__file__).parent.parent / "evaluation"
MODEL = Path(__file__).parent / "scripts" / "model"  # asked on the real page

FIRST, SECOND, SEARCH = ("qwen3-4b-instruct", "requests-2-qwen3-4b-instruct",
                         "qwen3-4b-instruct-combined-search")
# What the test run must do with each script: the functions that it runs on the copy, in order...
RUNS = {
    (FIRST, "fr-1"): ["AddMarker"],
    (FIRST, "fr-2"): ["SetClipEnabled"] * 2,
    (FIRST, "en-1"): ["DeleteMarkersByColor"],
    (FIRST, "en-2"): ["SetTrackLock"],
    (SEARCH, "fr-2"): ["SetClipEnabled"] * 2,
    (SEARCH, "en-1"): ["DeleteMarkersByColor"],
    (SEARCH, "en-2"): ["SetTrackLock"],
    (SECOND, "fr-6"): [],  # it does nothing, because of the name of the timeline
    (SECOND, "fr-7"): [],
    (SECOND, "fr-10"): ["SetClipEnabled"],
    (SECOND, "en-8"): [],
    (SECOND, "en-10"): ["AddMarker"],
}
# ... or why it does not run: (function, reason), or a part of the message
REFUSED = {
    (FIRST, "fr-3"): ("SetName", "not_reviewed"),
    (FIRST, "fr-4"): ("AddSubFolder", "outside"),
    (FIRST, "en-4"): ("DuplicateTimeline", "switches"),
    (FIRST, "en-5"): ("DetectSceneCuts", "not_reviewed"),
    (SEARCH, "en-4"): ("DuplicateTimeline", "switches"),
    (SEARCH, "en-5"): ("DetectSceneCuts", "not_reviewed"),
    (SECOND, "fr-8"): ("ClearFlags", "shared"),
    (SECOND, "en-6"): ("SetCurrentTimeline", "switches"),
    (SECOND, "en-9"): ("SetClipProperty", "outside"),
    # They count tracks from 0, and Resolve gives None for that track
    (SEARCH, "fr-5"): "'NoneType' object is not iterable",
    (SEARCH, "en-3"): "'NoneType' object is not iterable",
}
STOPS = {
    (FIRST, "en-3"): "Cannot determine which clips are used",  # says the script itself
    # It removes the bin clips whose name contains "test": the copy is one, and only exists now
    (SECOND, "fr-9"): "MediaPool.DeleteClips is not allowed in a test. It was not done.",
}


def accepted(name):
    """{id: (request, script)} of one file of results."""
    results = json.loads((EVALUATION / f"results-{name}.json").read_text(encoding="utf-8"))
    return {entry["id"]: (entry["request"], entry["script"]) for entry in results["results"]
            if entry["checker"] == "accepted"}


class ModelCase(Case):
    def setUp(self):
        super().setUp()
        state = self.studio.load()
        timeline = state["timelines"][0]
        timeline["markers"] = {
            str(frame): {"color": color, "name": "", "note": "", "duration": 1, "customData": ""}
            for frame, color in ((5, "Green"), (9, "Red"))}
        clips = [fake_studio._clip("v3", "Off", 86400, 86500, "m1", []),
                 fake_studio._clip("v4", "Long", 86500, 87000, "m2", [])]
        clips[0]["enabled"] = False
        timeline["tracks"]["video"].append(fake_studio._track("Video 2", *clips))
        self.studio.save(state)

    def through(self, script):
        """The whole path. Return the test run and what its page says."""
        self.assertIn('.scriptapp("Resolve")', script)  # the lines that the model really writes
        self.assertEqual([(r.line, r.reason["en"]) for r in check_script(script, INDEX)], [])
        state = self.studio.load()
        run_preview(CONFIG, INDEX, script, "the request", child=PREVIEW)
        self.assertEqual(self.studio.load(), state)
        run = self.run_test(script)
        self.assertEqual(run.refusals, [])
        self.assertNotIn("scriptapp", str(run.blocked))
        if run.copy_id:
            self.check_original(run)
            self.assertEqual(run.result["rest"]["changes"], [])
            self.assertEqual(self.delete(run)["status"], "deleted")
        after = self.studio.load()
        for part in ("timelines", "bins", "clips", "current"):  # nothing is left
            self.assertEqual(after[part], state[part])
        return run, view(run, INDEX, "en")


class AcceptedCase:
    """One class for each file of results, so that they can run at the same time."""

    def test_the_whole_path(self):
        found = accepted(self.results)
        listed = {number for name, number in [*RUNS, *REFUSED, *STOPS] if name == self.results}
        self.assertEqual(set(found), listed, "say above what each accepted script must do")
        for number, (_, script) in found.items():
            key = self.results, number
            with self.subTest(number):
                run, shown = self.through(script)
                if key in RUNS:
                    self.assertEqual([change["name"] for change in run.changes], RUNS[key])
                    self.assertTrue(run.result["matches"], shown)
                    self.assertEqual(shown["tone"], "good", shown)
                    self.assertEqual(bool(shown["copy_changes"]), bool(RUNS[key]))
                elif key in STOPS:
                    self.assertIn(STOPS[key], " ".join(shown["reasons"]))
                    self.assertEqual((run.changes, shown["copy_changes"]), ([], []))
                else:
                    self.assertIsNone(run.copy_id)
                    if isinstance(REFUSED[key], str):
                        self.assertIn(REFUSED[key], " ".join(shown["reasons"]))
                    else:
                        self.assertEqual([(e["name"], e["why"]) for e in run.blocked],
                                         [REFUSED[key]])

    @unittest.skipIf(local_index() is None, "no API index on this machine")
    def test_with_the_real_index(self):
        for number, (_, script) in accepted(self.results).items():
            with self.subTest(number):
                self.assertEqual(check_script(script, local_index()), [])


class FirstTest(AcceptedCase, ModelCase):
    results = FIRST


class SecondTest(AcceptedCase, ModelCase):
    results = SECOND


class SearchTest(AcceptedCase, ModelCase):
    results = SEARCH


class AskedTest(ModelCase):
    """The two requests that failed on the real page."""

    def test_delete_the_last_clip(self):
        """The first script gives rippleDelete by name. The second one follows the message."""
        first, second = ((MODEL / f"delete_last_clip_{n}.py").read_text(encoding="utf-8")
                         for n in (1, 2))
        named, *used_after = check_script(first, INDEX)
        self.assertEqual(named.rule, "named_argument")
        exact = re.search(r"^Write exactly: (.+)$", named.fix["en"])[1]
        self.assertIn("DeleteClips(", exact)
        self.assertIn(exact, second)
        # It also prints the name of the clip after deleting it: both are said at once.
        self.assertTrue(used_after)
        for refusal in used_after:
            self.assertIn("the script has already deleted it", refusal.reason["en"])
        with_note = (MODEL / "delete_last_clip_with_note.py").read_text(encoding="utf-8")
        for script in (second, with_note):
            run, shown = self.through(script)
            self.assertEqual([change["name"] for change in run.changes], ["DeleteClips"])
            self.assertEqual(shown["tone"], "good", shown)
            self.assertIn('Deleted: the clip "Two"', shown["copy_changes"][0])
            self.assertIn("is left alone", " ".join(shown["linked"]))

    def test_color_the_first_clip(self):
        run, shown = self.through((MODEL / "color_first_clip.py").read_text(encoding="utf-8"))
        self.assertEqual([change["name"] for change in run.changes], ["SetClipColor"])
        self.assertEqual(shown["tone"], "good", shown)


class PageTest(PageCase):
    def test_from_the_request_to_the_deletion(self):
        """On the pages: the model corrects itself, then preview, test, result, deletion."""
        first, second = ((MODEL / f"delete_last_clip_{n}.py").read_text(encoding="utf-8")
                         for n in (1, 2))
        self.answers = [first]  # ready() adds the second one
        shown = self.ready(second, "Delete the last clip of video track 1 of the timeline")
        self.assertIn("its audio would stay", " ".join(shown["preview"]["alone"]))
        self.start(shown)
        test = self.settle(shown["id"])
        self.assertEqual(test["result"]["tone"], "good", test["result"])
        self.assertIn("is left alone", " ".join(test["result"]["linked"]))
        self.app.trials.delete(USER, test["id"], {"confirm": True})
        self.assertFalse(self.settle(shown["id"])["copy"]["there"])
