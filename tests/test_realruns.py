"""Real runs from the library page: who can do what, the confirmation, Cancel, restart, Undo."""

import json
import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from script_assistant import assistant as assistant_module
from script_assistant import jobs as jobs_module
from script_assistant import realrun_rules
from script_assistant.assistant import Assistant
from script_assistant.identity import ROLE_COOKIE
from script_assistant.jobs import Jobs
from script_assistant.page_text import PAGE
from script_assistant.realrun_text import FAILED, REAL_PAGE_TEXT, TEXT
from script_assistant.station import (
    finish_real_run, prepare, real_run, run_preview, undo_run,
)
from script_assistant.store import (
    DATABASE_NAME, INTERRUPTED, LIBRARY_SCHEMA, RUN, RUNNING, SCHEMA, TEST_SCHEMA, Store,
)
from tests import fake_studio, test_assistant
from tests.fake_studio import PREVIEW, REALRUN, Studio, cut_state, large_state, part
from tests.test_assistant import OTHER, USER
from tests.test_realrun import INDEX, QUICK, SCRIPT, T, simple
from tests.test_td import BOSS, NAMES, serve

YES = {"confirm": True, "saved": True}


class Case(test_assistant.Case):
    """The real runs, on the fake that changes, behind the real jobs and pages."""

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
        super().setUp()
        for module in (jobs_module, assistant_module):
            patch = mock.patch.object(module, "load_index", return_value=INDEX)
            patch.start()
            self.addCleanup(patch.stop)
        self.where.timeline_id, self.where.project = "t1", "PREVIEW_TEST"
        self.library = self.app.library
        request = self.app.store.create(USER, "Subclips", None, "sent")
        script = self.app.store.add_script(request, SCRIPT)
        found = run_preview(self.config, INDEX, SCRIPT, "Subclips", child=PREVIEW)
        self.item = self.app.store.approve(BOSS, {
            **NAMES, "name": "Subclips", "script_id": script,
            "preview_id": self.app.store.add_preview(script, found)}, request_id=request)

    def make(self, ask=None, preview=None):
        def previews(config, index, source, request):
            return run_preview(config, index, source, request, child=PREVIEW)

        def prepares(config, index, source, request, progress):
            return prepare(config, index, source, request, progress, preview_child=PREVIEW)

        def runs(config, index, source, run, progress):
            return real_run(config, index, source, run, progress, child=REALRUN,
                            preview_child=PREVIEW, limits=QUICK)

        def finishes(config, index, run, progress):
            finish_real_run(config, index, run, progress, child=REALRUN)

        def undoes(config, index, run, accepted, progress):
            return undo_run(config, index, run, accepted, progress, child=REALRUN)

        app = Assistant(self.config, lambda config, saved: Jobs(
            config, saved, preview=previews, prepare=prepares, real=runs, finish_real=finishes,
            undo=undoes), place=lambda config, index: self.where, check=lambda config: None)
        self.addCleanup(app.close)
        return app

    def fault(self, **faults):
        state = self.studio.load()
        state["faults"] = faults
        self.studio.save(state)

    def shown(self, user=USER):
        return self.app.library.show(user, self.item)

    def settle(self, until=lambda run: not run["busy"], user=USER):
        for _ in range(3000):
            runs = self.shown(user)["reals"]
            if runs and until(runs[0]):
                return runs[0]
            time.sleep(0.01)
        self.fail(f"still {runs}")

    def start(self, user=USER):
        self.app.library.run(user, self.item, {"script": self.shown(user)["script"]})
        return self.settle(user=user)

    def confirm(self, run, user=USER):
        self.app.reals.confirm(user, run["id"], {**YES, "digest": run["confirm"]["digest"]})

    def go(self):
        self.confirm(self.start())
        return self.settle()


class PageTest(Case):
    def test_from_the_button_to_the_undo(self):
        before = self.studio.load()
        run = self.start()
        self.assertEqual(self.studio.load(), before)
        shown = run["confirm"]
        self.assertTrue(shown["mine"])
        self.assertIn(["New bin", "Assembly subclips"], shown["place"])
        self.assertEqual(shown["subclips"]["range"], "Between In (01:00:04:04) and Out (01:00:12:11)")
        self.assertEqual([(clip["name"], clip["times"], clip["frames"])
                          for clip in shown["subclips"]["clips"]], [
            ("A_010.mov", "10:00:25:00 → 10:00:29:03", "100 frames"),
            ("B_020.mov", "00:00:02:00 → 00:00:06:04", "105 frames"),
            ("SOUND_1.wav", "10:00:31:16 → 10:00:35:19", "100 frames")])
        self.assertEqual(shown["subclips"]["all"], "All 3 clips between In and Out are included.")
        self.confirm(run)
        run = self.settle()
        self.assertEqual(run["result"]["tone"], "good", run)
        self.assertEqual([fact["ok"] for fact in run["result"]["facts"]], [True] * 4)
        self.assertEqual(len(run["result"]["subclips"]["clips"]), 3)
        row = self.app.store.real(run["id"])  # the log
        self.assertEqual((row["user_name"], row["project"], row["timeline"], row["bin_name"],
                          row["added"], row["before"], row["undone"]),
                         ("Dev", "PREVIEW_TEST", "Assembly", "Assembly subclips", 3, "", ""))
        self.assertTrue(row["confirmed"])
        self.assertTrue(run["undo"]["there"])
        self.refuses(self.app.reals.undo, USER, run["id"], {}, status=400)  # not confirmed
        self.app.reals.undo(USER, run["id"], {"confirm": True})
        run = self.settle()
        self.assertFalse(run["undo"]["there"])
        self.assertIn("by Dev", run["undo"]["text"])
        self.assertEqual([fact["ok"] for fact in run["undo"]["facts"]], [True])
        self.assertEqual(run["result"]["tone"], "good")  # the result stays
        self.assertEqual(self.studio.load()["bins"], before["bins"])
        self.refuses(self.app.reals.undo, USER, run["id"], {"confirm": True})

    def test_from_a_request_without_a_script(self):
        """The way in for a script that a person wrote: see the README."""
        number = self.app.store.create(USER, "Subclips In Out", None, "cancelled")
        self.app.send(USER, number, {"without_script": True})
        inbox = self.app.inbox
        inbox.edit(BOSS, number, {"script": inbox.show(BOSS, number)["script"], "code": SCRIPT})
        for _ in range(1000):
            shown = inbox.show(BOSS, number)
            if shown["preview_id"] and not shown["run"]["busy"]:
                break
            time.sleep(0.01)
        inbox.approve(BOSS, number, {**NAMES, "name": "Subclips In Out", "script": shown["script"],
                                     "preview": shown["preview_id"]})
        self.item = next(item["id"] for item in self.app.library.listing(USER)["items"]
                         if item["name"] == "Subclips In Out")
        self.assertEqual(self.go()["result"]["tone"], "good")

    def test_skipped_clips_come_first(self):
        self.studio.save(cut_state([[
            part("v1", T + 100, T + 120, "f1", speed=0.0), part("v2", T + 120, T + 140, "f4"),
            part("v3", T + 140, T + 160, "f1", 100)]], [[part("a4", T + 200, T + 220, "f1", 9)]]))
        run = self.start()
        found = run["confirm"]["subclips"]
        self.assertEqual(found["skipped_title"], "2 clip(s) will NOT be included")
        self.assertEqual([(clip["name"], clip["place"], clip["why"]) for clip in found["skipped"]], [
            ("Multi 1", "video track 1, 01:00:05:00", "Multicam clip: it has no "
                                                      "file of its own."),
            ("A_010.mov", "video track 1, 01:00:04:04", "Speed change or freeze frame. (0 %)")])
        self.assertEqual([bool(clip["note"]) for clip in found["clips"]], [False, True])
        self.assertIn("ALSO contain the picture", found["clips"][1]["note"])
        # The usual preview says the same.
        self.app.library.try_out(USER, self.item, {"script": self.shown()["script"]})
        while self.shown()["run"]["busy"]:
            time.sleep(0.01)
        self.assertEqual(self.shown()["preview"]["subclips"], found)
        self.confirm(run)
        run = self.settle()
        self.assertEqual(run["result"]["subclips"]["skipped_title"],
                         "2 clip(s) were NOT included")
        self.assertIn("ALSO contains the picture", run["result"]["subclips"]["clips"][1]["note"])

    def test_no_in_or_out(self):
        self.studio.save(cut_state([[part("v1", T, T + 20, "f1")]], marks=None))
        run = self.start()
        self.assertIsNone(run["confirm"])
        self.assertIn("no In point or no Out point", run["result"]["reasons"][0])
        self.assertIn("Nothing was changed", run["result"]["title"])

    def test_the_confirmation(self):
        run = self.start()
        good = {**YES, "digest": run["confirm"]["digest"]}
        before = self.studio.load()
        for values, status in (({**good, "confirm": False}, 400), ({**good, "saved": None}, 400),
                               ({**good, "digest": "x"}, 409)):
            self.refuses(self.app.reals.confirm, USER, run["id"], values, status=status)
        for user in (OTHER, BOSS):  # only the person who read it
            self.refuses(self.app.reals.confirm, user, run["id"], good, status=404)
        self.app.reals.cancel(USER, run["id"], {})
        self.refuses(self.app.reals.confirm, USER, run["id"], good)
        self.assertEqual(self.studio.load(), before)

    def test_a_new_preview_replaces_an_old_question(self):
        first = self.start()
        self.start()
        self.refuses(self.app.reals.confirm, USER, first["id"],
                     {**YES, "digest": first["confirm"]["digest"]})

    def test_changed_since_the_confirmation(self):
        run = self.start()
        state = self.studio.load()
        state["timelines"][0]["tracks"]["audio"][1]["clips"] = []
        self.studio.save(state)
        self.confirm(run)
        run = self.settle()
        self.assertIn("changed since the preview", run["result"]["reasons"][0])
        self.assertEqual(self.studio.load(), state)

    def test_only_the_current_version(self):
        self.refuses(self.app.library.run, USER, self.item, {"script": 999})
        run = self.start()
        self.app.library.withdraw(BOSS, self.item, {})
        self.refuses(self.app.reals.confirm, USER, run["id"],
                     {**YES, "digest": run["confirm"]["digest"]})
        self.refuses(self.app.library.run, BOSS, self.item,
                     {"script": self.shown(BOSS)["script"]})
        self.assertEqual(set(self.studio.load()["bins"]), {"b0", "b1"})

    def test_who_sees_it(self):
        run = self.go()
        self.assertEqual(self.shown(OTHER)["reals"], [])
        self.assertEqual(len(self.shown(BOSS)["reals"]), 1)
        for action in ("cancel", "recover", "undo"):
            self.refuses(getattr(self.app.reals, action), OTHER, run["id"], {"confirm": True},
                         status=404)
        self.app.reals.undo(BOSS, run["id"], {"confirm": True})
        self.assertIn("by Dev TD", self.settle()["undo"]["text"])

    def test_one_at_a_time(self):
        self.fault(slow="AddItemListToMediaPool")
        run = self.start()
        self.confirm(run)
        self.refuses(self.app.library.run, OTHER, self.item, {"script": self.shown()["script"]})
        self.refuses(self.app.library.test, USER, self.item,
                     {"script": self.shown()["script"], "reminded": True})
        self.assertEqual(self.settle()["result"]["tone"], "good")

    def test_undo_questions(self):
        run = self.go()
        number = self.app.store.real(run["id"])
        clip = json.loads(number["data"])["clips"][0]["id"]
        state = self.studio.load()
        state["clips"][clip]["usage"] = 1
        self.studio.save(state)
        self.app.reals.undo(USER, run["id"], {"confirm": True})
        run = self.settle()
        self.assertIn("1 subclip(s) are in use", run["undo"]["question"])
        self.assertEqual(run["undo"]["lines"], ["A_010.mov (used somewhere)"])
        state["clips"][clip].update(usage=0, color="Orange")
        self.studio.save(state)
        self.app.reals.undo(USER, run["id"], {"confirm": True})
        run = self.settle()
        self.assertIn("would be lost", run["undo"]["question"])
        self.assertIn("Color", run["undo"]["lines"][0])
        self.refuses(self.app.reals.undo, USER, run["id"], {"confirm": True})
        self.app.reals.undo(USER, run["id"], {"confirm": True, "digest": run["undo"]["digest"]})
        self.assertFalse(self.settle()["undo"]["there"])

    def test_http(self):
        serve(self)
        ask = test_assistant.HttpTest.ask
        script = self.shown()["script"]
        self.assertEqual(ask(self, "POST", f"/api/library/{self.item}/run",
                             {"script": script})[0], 200)
        run = self.settle()
        path = f"/api/real/{run['id']}"
        self.assertEqual(ask(self, "POST", f"{path}/confirm", {})[0], 400)
        self.assertEqual(ask(self, "POST", f"{path}/finish", {})[0], 404)
        self.assertEqual(ask(self, "POST", f"{path}/confirm",
                             {**YES, "digest": run["confirm"]["digest"]},
                             Origin="http://example.com")[0], 403)
        self.assertEqual(ask(self, "POST", f"{path}/confirm",
                             {**YES, "digest": run["confirm"]["digest"]})[0], 200)
        self.assertEqual(self.settle()["result"]["tone"], "good")
        page = ask(self, "GET", "/library", Cookie=f"{ROLE_COOKIE}=td")[2]
        self.assertIn("/real.js", page)
        self.assertEqual(ask(self, "GET", "/real.js")[0], 200)

    def test_both_languages(self):
        def keys(value, path=""):
            return {found for name, item in value.items() for found in (
                keys(item, f"{path}{name}.") if isinstance(item, dict) else [path + name])}
        for texts in (TEXT, FAILED, REAL_PAGE_TEXT):
            self.assertEqual(keys(texts["fr"]), keys(texts["en"]))
        self.assertIn("real_go", PAGE["fr"])


class TroubleTest(Case):
    def test_cancel_during_the_run(self):
        self.fault(slow="AddItemListToMediaPool")
        self.confirm(self.start())
        run = self.settle(lambda run: "of 5" in run["progress"] and "2 add" not in run["progress"])
        self.assertTrue(run["can_cancel"])
        self.app.reals.cancel(USER, run["id"], {})
        run = self.settle()
        self.assertEqual(run["result"]["tone"], "warn", run)
        self.assertIn("You cancelled", run["result"]["title"])
        if run["undo"]:
            self.app.reals.undo(USER, run["id"], {"confirm": True})
            self.settle()
        self.assertEqual(set(self.studio.load()["bins"]), {"b0", "b1"})

    def test_a_stop_of_the_program(self):
        """After a restart, the page offers to compare, then the undo works."""
        run = self.go()
        row = self.app.store.real(run["id"])
        saved = json.loads(row["data"])
        saved.update(result=None, values=None, finished=False, back=None)
        rest = fake_studio.Studio(self.studio.path).load()
        # As it is saved while the script runs: the first snapshot is still there.
        state = {**rest, "bins": {**rest["bins"]}, "clips": dict(rest["clips"])}
        del state["bins"][saved["bin_id"]]
        state["bins"]["b0"] = {**state["bins"]["b0"], "bins": ["b1"]}
        for clip in saved["clips"]:
            del state["clips"][clip["id"]]
        self.studio.save(state)
        before = self.snapshot()
        self.studio.save(rest)
        self.app.store.move_real(run["id"], ["done"], RUNNING, action=RUN,
                                 data=json.dumps(saved), before=json.dumps(before))
        self.app.store.recover()
        self.assertEqual(self.app.store.real(run["id"])["status"], INTERRUPTED)
        run = self.settle()
        self.assertIn("The tool stopped", run["recover"]["title"])
        self.app.reals.recover(USER, run["id"], {})
        run = self.settle()
        self.assertEqual((run["recover"], len(run["result"]["rest"])), (None, 0))
        self.app.reals.undo(USER, run["id"], {"confirm": True})
        self.settle()
        self.assertEqual(self.studio.load()["bins"], state["bins"])

    def snapshot(self):
        from script_assistant.preview_gate import Gate
        from script_assistant.snapshot import read_rest
        gate = Gate(INDEX, lambda event: None, lambda: None)
        gate.begin(self.studio.resolve(), None)
        return read_rest(gate, gate.look(gate.look_resolve(), "GetCurrentProject"))

    def test_an_older_database(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / DATABASE_NAME
            with closing(sqlite3.connect(path)) as database:
                database.executescript(SCHEMA + LIBRARY_SCHEMA + TEST_SCHEMA
                                       + "PRAGMA user_version = 3;")
            store = Store(Path(folder))
            self.assertEqual(store.reals(1), [])
            self.assertTrue((Path(folder) / "requests-v3-backup.sqlite3").exists())

    def test_500_clips(self):
        """Progress is shown, a cancel is quick, and everything can be undone."""
        self.studio.save(large_state(500))
        began = time.monotonic()
        run = self.start()
        self.assertEqual(len(run["confirm"]["subclips"]["clips"]), 500)
        self.assertLess(time.monotonic() - began, 60)
        self.confirm(run)
        seen = set()

        def far_enough(run):
            seen.add(run["progress"].split(" · ")[0])
            return "addition(s) of 502" in run["progress"] and "0 add" not in run["progress"]
        run = self.settle(far_enough)
        self.app.reals.cancel(USER, run["id"], {})
        asked = time.monotonic()
        run = self.settle()
        self.assertLess(time.monotonic() - asked, 30)
        self.assertIn("The script is adding to the project", seen)
        self.assertIn("You cancelled", run["result"]["title"])
        self.assertLess(run["undo"]["count"], 500)
        self.assertEqual(run["result"]["subclips"]["all"], "")  # not "all are included"
        self.app.reals.undo(USER, run["id"], {"confirm": True})
        self.assertFalse(self.settle()["undo"]["there"])
        self.assertEqual(set(self.studio.load()["bins"]), {"b0", "b1"})


if __name__ == "__main__":
    unittest.main()
