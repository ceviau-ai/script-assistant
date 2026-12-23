"""The live test of real runs itself, on the fake: its scripts, its order, and its limits."""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from evaluation import live_real_run
from script_assistant.checker import check_script
from script_assistant.realrun_rules import ADDS_ONLY, refused_in_code
from tests.fake_studio import PREVIEW, REALRUN, Studio
from tests.test_checker import local_index
from tests.test_realrun import INDEX, SCRIPT, simple


class LiveTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = SimpleNamespace(resolve_docs_path=None, resolve_app_path=None, language="en",
                                      data_dir=Path(folder.name) / "data")
        self.studio = Studio(Path(folder.name) / "studio.json")
        self.studio.save(simple())
        found = {name: getattr(live_real_run, name) for name in ("prepare", "real_run", "undo_run")}
        options = {"prepare": {"preview_child": PREVIEW}, "undo_run": {"child": REALRUN},
                   "real_run": {"preview_child": PREVIEW, "child": REALRUN}}
        patches = [mock.patch.object(live_real_run, name, lambda *args, _name=name, **values:
                                     found[_name](*args, **values, **options[_name]))
                   for name in found]
        # Nothing is proven here: that is when this script is used.
        patches.append(mock.patch.dict(os.environ, {"FAKE_STUDIO": str(self.studio.path),
                                                    "FAKE_PROVEN": "0"}))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def step(self, name, **faults):
        state = self.studio.load()
        state["faults"] = faults
        self.studio.save(state)
        with contextlib.redirect_stdout(io.StringIO()):
            return live_real_run.run_step(self.config, INDEX, self.studio.resolve(), name)

    def same_project(self):
        now, first = self.studio.load(), simple()
        for name in ("clips", "bins", "timelines", "current"):
            self.assertEqual(now[name], first[name])

    def test_every_step(self):
        self.assertEqual(self.step("read"), [])
        self.assertEqual(self.studio.load()["log"], [])
        self.assertEqual(self.step("one"), [])
        self.same_project()
        self.assertTrue(self.step("undo"))  # nothing to undo
        self.assertEqual(self.step("script"), [])
        self.assertEqual(len(self.studio.load()["bins"]), 3)
        self.assertTrue(self.step("script"))  # the last one must be removed first
        self.assertEqual(self.step("undo"), [])
        self.same_project()

    def test_not_proven(self):
        self.assertIn(live_real_run.STOP + "something else changed",
                      self.step("one", leak="AddItemListToMediaPool"))

    def test_wrong_timecode(self):
        self.assertIn("a subclip is not as in the preview, or could not be checked",
                      self.step("one", late_by=1))

    def test_only_in_the_throwaway_project(self):
        self.studio.save({**simple(), "project": "REAL FILM"})
        for name in live_real_run.STEPS:
            with self.subTest(name), self.assertRaises(SystemExit):
                self.step(name)
        self.assertEqual(self.studio.load()["log"], [])

    def test_nothing_runs_without_a_name(self):
        for names in ([], ["everything"], ["read", "one"]):
            with mock.patch.object(live_real_run, "connect") as connect, \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                live_real_run.main(names)
            connect.assert_not_called()

    @unittest.skipIf(local_index() is None, "no API index on this machine")
    def test_the_scripts_are_accepted(self):
        for source in (live_real_run.ONE, SCRIPT):
            self.assertEqual([(r.line, r.reason["en"]) for r in check_script(
                source, local_index())], [])
            self.assertEqual(refused_in_code(source, local_index(), throwaway=True), [])

    def test_only_a_person_marks_a_function_as_proven(self):
        """Without a live test, a script cannot be run for real."""
        for proven in ADDS_ONLY.values():
            self.assertTrue(proven == "" or "21." in proven)


if __name__ == "__main__":
    unittest.main()
