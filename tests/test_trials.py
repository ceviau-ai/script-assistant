"""Test runs from the pages: who can do what, progress, cancel, restart, and the copy."""

import json
import os
import re
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest import mock

from script_assistant import assistant as assistant_module
from script_assistant import jobs as jobs_module
from script_assistant import trials as trials_module
from script_assistant.assistant import Assistant
from script_assistant.identity import ROLE_COOKIE
from script_assistant.jobs import Jobs
from script_assistant.memory import make_room
from script_assistant.store import DATABASE_NAME, LIBRARY_SCHEMA, SCHEMA, Store
from script_assistant.station import delete_copy, finish_run, run_preview, test_run
from script_assistant.testrun import copy_name
from script_assistant.testrun_rules import CANDIDATES
from tests import fake_studio, test_assistant
from tests.fake_studio import PREVIEW, TESTRUN, Studio, new_state
from tests.test_assistant import OTHER, USER
from tests.test_td import BOSS, NAMES, serve
from tests.test_testrun import COLORS, INDEX, MARKER, QUICK, START

TEXT = "Color the timeline clips orange"
GO = {"reminded": True}


def one_change_done(test):
    """Not "0 change(s) of 3": a cancel would then come before the first change."""
    return re.search(r"\b[1-9] change\(s\) of 3", test["progress"])


class Case(test_assistant.Case):
    """The real test run, on the fake that changes, behind the real jobs and pages."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.studio = Studio(Path(folder.name) / "studio.json")
        self.studio.save(new_state())
        self.copies = 0

        def name(timeline):
            self.copies += 1
            return copy_name(timeline, datetime(2026, 1, 1, 10, 0, self.copies))
        for patch in (mock.patch.dict(os.environ, {"FAKE_STUDIO": str(self.studio.path)}),
                      mock.patch.dict(CANDIDATES),
                      mock.patch("script_assistant.testrun.copy_name", name)):
            patch.start()
            self.addCleanup(patch.stop)
        fake_studio.prove()
        super().setUp()
        for module in (jobs_module, assistant_module):
            patch = mock.patch.object(module, "load_index", return_value=INDEX)
            patch.start()
            self.addCleanup(patch.stop)
        self.where.timeline_id, self.where.project = "t1", "PREVIEW_TEST"

    def make(self, ask=None, preview=None):
        def answer(config, messages):
            return test_assistant.reply(self.answers.pop(0))

        def previews(config, index, source, request):
            return run_preview(config, index, source, request, child=PREVIEW)

        def tests(config, index, source, request, progress):
            return test_run(config, index, source, request, progress, child=TESTRUN,
                            preview_child=PREVIEW, limits=QUICK)

        def finishes(config, index, run, progress):
            finish_run(config, index, run, progress, child=TESTRUN)

        def deletes(config, index, run, accepted):
            return delete_copy(config, index, run, accepted, child=TESTRUN)

        app = Assistant(self.config, lambda config, saved: Jobs(
            config, saved, answer, previews, tests, finishes, deletes),
            place=lambda config, index: self.where, check=lambda config: None)
        self.addCleanup(app.close)
        return app

    def fault(self, **faults):
        state = self.studio.load()
        state["faults"] = faults
        self.studio.save(state)

    def start(self, shown, user=USER):
        self.app.test(user, shown["id"], {**GO, "preview": shown["preview_id"]})

    def settle(self, number, until=lambda test: not test["busy"], user=USER):
        for _ in range(1500):
            tests = self.app.show(user, number)["tests"]
            if tests and until(tests[0]):
                return tests[0]
            time.sleep(0.01)
        self.fail(f"still {tests}")

    def tested(self, script=COLORS):
        shown = self.ready(script, TEXT)
        self.start(shown)
        return shown, self.settle(shown["id"])


class PageTest(Case):
    def test_from_the_button_to_the_deletion(self):
        shown, test = self.tested()
        self.assertEqual(test["result"]["tone"], "good", test["result"])
        self.assertTrue(test["copy"]["there"])
        self.assertIn("until you delete it", test["copy"]["text"])
        row = self.app.store.test(test["id"])  # the log
        self.assertEqual((row["user_name"], row["project"], row["timeline"], row["copy"]),
                         ("Dev", "PREVIEW_TEST", "Assembly", "there"))
        self.assertEqual(row["before"], "")
        self.app.trials.keep(USER, test["id"], {})
        self.assertIn("You kept", self.settle(shown["id"])["copy"]["text"])
        self.refuses(self.app.trials.delete, USER, test["id"], {}, status=400)  # not confirmed
        self.app.trials.delete(USER, test["id"], {"confirm": True})
        test = self.settle(shown["id"])
        self.assertFalse(test["copy"]["there"])
        self.assertIn("Copy deleted on", test["copy"]["text"])
        self.assertEqual(test["result"]["tone"], "good")  # the result stays
        self.assertEqual(len(self.studio.load()["timelines"]), 2)
        self.refuses(self.app.trials.delete, USER, test["id"], {"confirm": True})

    def test_an_edited_copy_is_asked_again(self):
        shown, test = self.tested()
        state = self.studio.load()
        copy = next(t for t in state["timelines"] if "TEST" in t["name"])
        copy["tracks"]["audio"][0]["name"] = "Mine"
        self.studio.save(state)
        self.app.trials.delete(USER, test["id"], {"confirm": True})
        copy = self.settle(shown["id"])["copy"]
        self.assertIn("was edited since the test", copy["question"])
        self.assertIn("Audio 1 → Mine", copy["edits"][0])
        self.assertEqual(len(self.studio.load()["timelines"]), 3)
        self.refuses(self.app.trials.delete, USER, test["id"], {"confirm": True})
        self.app.trials.delete(USER, test["id"], {"confirm": True, "digest": copy["digest"]})
        self.assertFalse(self.settle(shown["id"])["copy"]["there"])

    def test_the_reminder_and_the_preview_are_needed(self):
        shown = self.ready(COLORS, TEXT)
        self.refuses(self.app.test, USER, shown["id"], {"preview": shown["preview_id"]}, status=400)
        self.refuses(self.app.test, USER, shown["id"], {**GO, "preview": 99})
        self.assertEqual(self.studio.load()["log"], [])

    def test_a_refused_test_says_why(self):
        shown, test = self.tested(START + 'if not DRY_RUN:\n    first.AddFlag("Red")\n')
        self.assertIn("did not run", test["result"]["title"])
        self.assertIn("AddFlag", test["result"]["reasons"][1])
        self.assertIsNone(test["copy"])

    def test_progress_and_cancel(self):
        self.fault(slow="SetClipColor")
        shown = self.ready(COLORS, TEXT)
        self.start(shown)
        seen = self.settle(shown["id"], one_change_done)
        self.assertTrue(seen["can_cancel"])
        self.refuses(self.start, shown)  # one test at a time
        self.refuses(self.app.send, USER, shown["id"],
                     {"matches": "yes", "preview": shown["preview_id"]})
        self.app.trials.cancel(USER, seen["id"], {})
        test = self.settle(shown["id"])
        self.assertIn("You cancelled during the test", test["result"]["title"])
        self.assertTrue(test["result"]["changes"])
        self.assertEqual(self.studio.load()["current"], "t1")

    def test_stop_of_the_program(self):
        """Ctrl+C: the test goes back to the original timeline before the program ends."""
        self.fault(slow="SetClipColor")
        shown = self.ready(COLORS, TEXT)
        self.start(shown)
        self.settle(shown["id"], one_change_done)
        self.app.close()
        self.assertEqual(self.studio.load()["current"], "t1")

    def test_restart_after_a_crash(self):
        """The program was killed, and the copy is still open in Resolve."""
        self.fault(slow="SetClipColor")
        shown = self.ready(COLORS, TEXT)
        self.start(shown)
        self.settle(shown["id"], one_change_done)
        with closing(sqlite3.connect(self.app.store.path)) as database:
            row = database.execute("SELECT data, before, copy_name FROM test_runs").fetchone()
        self.app.close()
        run = json.loads(row[0])
        state = self.studio.load()
        state.update(current=run["copy_id"], faults={})
        self.studio.save(state)
        with closing(sqlite3.connect(self.app.store.path)) as database:
            database.execute("UPDATE test_runs SET status = 'running', data = ?, before = ?", row[:2])
            database.commit()
        self.app = self.make()
        test = self.settle(shown["id"])
        self.assertIn("still be open", test["recover"]["text"])
        self.app.trials.recover(USER, test["id"], {})
        test = self.settle(shown["id"])
        self.assertIsNone(test["recover"])
        self.assertEqual(self.studio.load()["current"], "t1")
        self.assertIn("Nothing else changed", test["result"]["facts"][1]["text"])
        self.assertTrue(test["copy"]["there"])

    def test_who_can_see_and_do(self):
        shown, test = self.tested()
        for action in ("cancel", "keep", "delete", "recover"):
            self.refuses(getattr(self.app.trials, action), OTHER, test["id"], {"confirm": True},
                         status=404)
        self.assertEqual(self.app.trials.listing(OTHER, shown["id"]), [])
        self.app.trials.keep(BOSS, test["id"], {})
        self.assertEqual(self.app.store.test(test["id"])["copy_by"], "Dev TD")

    def test_inbox_and_library(self):
        shown, test = self.tested()
        self.app.send(USER, shown["id"], {"matches": "yes", "preview": shown["preview_id"]})
        number = shown["id"]
        review = self.app.inbox.show(BOSS, number)
        self.assertEqual(review["tests"][0]["id"], test["id"])  # the TD sees the assistant's test
        self.refuses(self.app.inbox.test, USER, number, {**GO, "script": review["script"]},
                     status=403)
        self.app.inbox.test(BOSS, number, {**GO, "script": review["script"]})
        self.assertEqual(self.settle(number)["id"], test["id"])  # not the TD's

        def last():
            return self.app.inbox.show(BOSS, number)["tests"][0]
        while last()["busy"]:
            time.sleep(0.01)
        self.assertEqual((last()["by"], last()["result"]["tone"]), ("Dev TD", "good"))
        self.app.inbox.open(BOSS, number, {"script": review["script"]})
        self.app.inbox.approve(BOSS, number, {"script": review["script"],
                                              "preview": review["preview_id"], **NAMES})
        item = self.app.show(USER, number)["sent"]["decision"]["item"]
        self.app.library.test(OTHER, item, {**GO, "script": review["script"]})
        while self.app.library.show(OTHER, item)["tests"][0]["busy"]:
            time.sleep(0.01)
        tests = self.app.library.show(OTHER, item)["tests"]
        self.assertEqual([(entry["by"], entry["result"]["tone"]) for entry in tests],
                         [("Other", "good")])
        self.refuses(self.app.library.test, OTHER, item, {**GO, "script": 99})


class MemoryTest(Case):
    def setUp(self):
        super().setUp()
        self.settle_time = 0  # seconds
        patch = mock.patch.object(jobs_module, "make_room",
                                  lambda config: make_room(config, self.settle_time))
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_model_is_unloaded_before_each_preview_and_test(self):
        seen = []

        def unload(config):
            seen.append(self.studio.load()["log"])
        with mock.patch("script_assistant.memory.unload", unload):
            shown, test = self.tested()
            self.assertEqual(seen, [[], []])  # before anything is changed in Resolve
            self.app.trials.delete(USER, test["id"], {"confirm": True})
            self.settle(shown["id"])
            self.assertEqual(len(seen), 2)  # not for a deletion
            self.start(shown)
            self.settle(shown["id"])
            self.assertEqual(len(seen), 3)

    def test_low_memory_then_stop(self):
        self.free = 9
        shown, test = self.tested()
        self.assertIn("9 %", test["low_memory"]["title"])
        self.assertEqual((test["error"], test["result"], test["copy"]), ("", None, None))
        self.refuses(self.app.trials.cancel, OTHER, test["id"], {}, status=404)
        self.app.trials.cancel(USER, test["id"], {})
        test = self.settle(shown["id"])
        self.assertIsNone(test["low_memory"])
        self.assertEqual(test["error"], "You cancelled.")
        self.assertEqual(self.studio.load()["log"], [])  # Resolve was never touched

    def test_low_memory_then_continue(self):
        self.free = 9
        shown, first = self.tested()
        self.app.test(USER, shown["id"], {**GO, "low_memory": True, "preview": shown["preview_id"]})
        test = self.settle(shown["id"], lambda test: test["id"] != first["id"] and not test["busy"])
        self.assertEqual(test["result"]["tone"], "good")

    def test_memory_that_is_not_known_stops_nothing(self):
        self.free = None
        self.assertEqual(self.tested()[1]["result"]["tone"], "good")

    def test_cancel_while_the_memory_is_freed(self):
        shown = self.ready(COLORS, TEXT)
        self.free, self.settle_time = 9, 30
        self.start(shown)
        seen = self.settle(shown["id"], lambda test: "Freeing memory" in test["progress"])
        self.assertTrue(seen["can_cancel"])
        self.app.trials.cancel(USER, seen["id"], {})
        self.assertEqual(self.settle(shown["id"])["error"], "You cancelled.")
        self.assertEqual(self.studio.load()["log"], [])

    def test_a_slow_copy_has_a_calm_message(self):
        def row(phase, seconds):
            times = {"copying": time.time() - seconds}
            return {"phase": phase, "data": json.dumps({"times": times})}
        slow = self.app.trials._slow_copy
        self.assertEqual([slow(row("copying", 14)), slow(row("copying", 16)),
                          slow(row("running", 16)), slow({"phase": "copying", "data": ""})],
                         [False, True, False, False])
        self.fault(slow="DuplicateTimeline")
        shown = self.ready(COLORS, TEXT)
        with mock.patch.object(trials_module, "SLOW_COPY", 0):
            self.start(shown)
            seen = self.settle(shown["id"], lambda test: test["note"])
            self.assertIn("Resolve is still working", seen["note"])
            self.settle(shown["id"])
        times = json.loads(self.app.store.test(seen["id"])["data"])["times"]
        self.assertGreater(times["copied"], times["copying"])


class HttpTest(Case):
    ask = test_assistant.HttpTest.ask

    def setUp(self):
        super().setUp()
        serve(self)

    def test_by_http(self):
        shown = self.ready(MARKER, TEXT)
        path = f"/api/requests/{shown['id']}"
        status, _, text = self.ask("POST", f"{path}/test", {**GO, "preview": shown["preview_id"]})
        self.assertEqual(status, 200, text)
        test = self.settle(shown["id"])
        self.assertEqual(self.ask("POST", f"/api/tests/{test['id']}/delete", {})[0], 400)
        self.assertEqual(self.ask("POST", f"/api/tests/{test['id']}/keep", {})[0], 200)
        self.assertEqual(self.ask("POST", f"/api/tests/{test['id']}/run", {})[0], 404)
        self.assertEqual(self.ask("POST", "/api/tests/99/keep", {})[0], 404)
        self.assertEqual(self.ask("GET", "/tests.js")[0], 200)
        cookie = f"{ROLE_COOKIE}=td"
        self.assertEqual(self.ask("POST", f"/api/tests/{test['id']}/delete", {"confirm": True},
                                  Cookie=cookie)[0], 200)


class MigrationTest(unittest.TestCase):
    def test_from_version_2(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            with closing(sqlite3.connect(folder / DATABASE_NAME)) as database:
                database.executescript(SCHEMA + LIBRARY_SCHEMA + '''
                    INSERT INTO requests (id, user_id, user_name, created, updated, text, status)
                    VALUES (7, 'dev', 'Dev', '2026', '2026', 'Keep me', 'ready');
                    PRAGMA user_version = 2;''')
            store = Store(folder)
            self.assertEqual(store.get(7)["text"], "Keep me")
            self.assertEqual(store.tests([1]), [])
            self.assertEqual([path.name for path in folder.glob("*backup*")],
                             ["requests-v2-backup.sqlite3"])


if __name__ == "__main__":
    unittest.main()
