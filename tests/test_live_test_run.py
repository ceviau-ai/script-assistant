"""The live test itself, on the fake: its scripts, its order, and what it calls proven."""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from evaluation import live_test_run
from script_assistant.checker import check_script
from script_assistant.testrun_rules import CANDIDATES, refused_in_code
from tests import fake_studio
from tests.fake_studio import PREVIEW, TESTRUN, Studio, new_state
from tests.test_checker import local_index
from tests.test_testrun import INDEX

CONFIG = SimpleNamespace(resolve_docs_path=None, resolve_app_path=None, language="en")


class LiveTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.studio = Studio(Path(folder.name) / "studio.json")
        self.studio.save(new_state())
        real_run, real_delete = live_test_run.test_run, live_test_run.delete_copy
        for patch in (
                # Nothing is proven here: that is when this script is used.
                mock.patch.dict(os.environ, {"FAKE_STUDIO": str(self.studio.path),
                                             "FAKE_PROVEN": "0"}),
                mock.patch.object(live_test_run, "test_run", lambda *args, **options: real_run(
                    *args, **options, child=TESTRUN, preview_child=PREVIEW)),
                mock.patch.object(live_test_run, "delete_copy", lambda *args: real_delete(
                    *args, child=TESTRUN))):
            patch.start()
            self.addCleanup(patch.stop)

    def step(self, name, **faults):
        state = self.studio.load()
        state["faults"] = faults
        self.studio.save(state)
        with contextlib.redirect_stdout(io.StringIO()):
            return live_test_run.run_step(CONFIG, INDEX, self.studio.resolve(), name)

    def test_the_order(self):
        """First a copy without a change, then one marker, then every other function."""
        steps = list(live_test_run.STEPS.items())
        self.assertEqual([name for name, _ in steps[:2]], ["copy", "marker"])
        self.assertIsNone(steps[0][1][1])
        self.assertNotIn("if not DRY_RUN", steps[0][1][2])
        self.assertEqual({function for _, (_, function, _) in steps if function},
                         set(CANDIDATES))

    def test_nothing_runs_without_a_name(self):
        for names in ([], ["everything"], ["copy", "marker"]):
            with mock.patch.object(live_test_run, "connect") as connect, \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                live_test_run.main(names)
            connect.assert_not_called()

    def test_proven_and_put_back(self):
        for name in ("copy", "marker", "SetTrackName", "SetClipColor", "DeleteClips", "SetEnd",
                     "AppendToTimeline"):
            with self.subTest(name):
                self.assertEqual(self.step(name), [])
                self.assertEqual([t["id"] for t in self.studio.load()["timelines"]], ["t1", "t2"])

    def test_not_proven(self):
        self.assertIn(live_test_run.STOP + "something changed outside the copy", self.step("marker", leak="AddMarker"))
        self.studio.save(new_state())
        self.assertIn("the function was not run", self.step("marker", refuse="AddMarker"))

    def test_only_in_the_throwaway_project(self):
        self.studio.save(new_state("REAL FILM"))
        with self.assertRaises(SystemExit):
            self.step("copy")
        self.assertEqual(self.studio.load()["log"], [])

    @unittest.skipIf(local_index() is None, "no API index on this machine")
    def test_the_scripts_are_accepted(self):
        for name, (_, _, source) in live_test_run.STEPS.items():
            with self.subTest(name):
                self.assertEqual([(r.line, r.reason["en"]) for r in check_script(
                    source, local_index())], [])
                self.assertEqual(refused_in_code(source, local_index(), throwaway=True), [])


if __name__ == "__main__":
    unittest.main()
