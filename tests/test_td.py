"""The TD inbox and the library, with a fake model and a fake Resolve."""

import json
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from script_assistant import server
from script_assistant import td as td_module
from script_assistant import writer
from script_assistant.checker import check_script
from script_assistant.identity import ROLE_COOKIE, TD, User, current_user, remember_role
from script_assistant.meaning_search import CLOSE
from script_assistant.named_values import buried_values, describe_values, label
from script_assistant.preview import Preview
from script_assistant.store import DATABASE_NAME, LIBRARY_SCHEMA, SCHEMA, Store, StoreError
from script_assistant.td import MAX_CODE, START_PATH
from tests import test_assistant
from tests.test_assistant import BAD, OTHER, REQUEST, SCRIPT, USER, Case, reply
from tests.test_checker import local_index
from tests.test_preview import INDEX, START

BOSS = User("dev-td", "Dev TD", TD, "en")
BOSS2 = User("td-2", "Second TD", TD, "en")
NAMED = '"""Rename a track."""\nVIDEO_TRACK = 2\nNEW_NAME = "Drone"\n' + START + '''
if not DRY_RUN:
    timeline.SetTrackName("video", VIDEO_TRACK, NEW_NAME)
'''
NAMES = {"name": "Rename a track", "description_fr": "Renomme une piste vidéo",
         "description_en": "Renames a video track"}
ROOT = Path(__file__).resolve().parent.parent


class TdCase(Case):
    """Previews are made up here, so that a test can choose their project and result."""

    def setUp(self):
        self.project, self.incomplete, self.failed = ("p1", "DEMO"), False, ""
        super().setUp()
        self.inbox, self.library = self.app.inbox, self.app.library

    def make(self, ask=None, preview=None):
        return super().make(ask, preview or self.fake)

    def fake(self, config, index, source, request):
        found = Preview(request, "2026-01-01 10:00:00+00:00", project_id=self.project[0],
                        project=self.project[1], timeline_id="t1", timeline="Assembly",
                        place={"start": "01:00:00:00", "playhead": "01:00:00:00", "rate": "24"},
                        finished=not self.incomplete)
        if self.failed:
            found.failed = self.failed
        return found

    def sent(self, script=SCRIPT, text=REQUEST, matches="yes", comment=""):
        shown = self.ready(script, text)
        self.app.send(USER, shown["id"], {"matches": matches, "comment": comment,
                                          "preview": shown["preview_id"]})
        return shown["id"]

    def without_script(self):
        self.answers += [BAD] * 3
        shown = self.wait(self.app.create(USER, {"text": REQUEST}))
        self.app.send(USER, shown["id"], {"without_script": True})
        return shown["id"]

    def settle(self, desk, number):
        """The review, when its preview is finished."""
        def review():
            shown = desk.show(BOSS, number)
            return shown.get("review") or shown
        for _ in range(1000):
            shown = review()
            if not shown["run"]["busy"]:
                return shown
            time.sleep(0.01)
        self.fail("still busy")

    def do(self, desk, action, number, user=BOSS, **values):
        shown = self.settle(desk, number)
        getattr(desk, action)(user, number, {"script": shown["script"],
                                             "preview": shown["preview_id"], **values})
        return self.settle(desk, number)

    def approved(self, script=SCRIPT, text=REQUEST, **values):
        """A script of the library, made from a request."""
        number = self.sent(script, text)
        self.do(self.inbox, "open", number)
        self.do(self.inbox, "approve", number, **{**NAMES, **values})
        return self.app.show(USER, number)["sent"]["decision"]["item"]


class InboxTest(TdCase):
    def test_newest_first_with_flags(self):
        first = self.sent()
        doubt = self.sent(matches="unsure")
        wrong = self.sent(matches="no")
        self.incomplete = True
        partial = self.sent()
        empty = self.without_script()
        self.answers = [SCRIPT]
        self.wait(self.app.create(USER, {"text": "not sent"}))
        listed = self.inbox.listing(BOSS)["to_review"]
        self.assertEqual([(entry["id"], entry["flags"]) for entry in listed], [
            (empty, ["without a script"]), (partial, ["incomplete preview"]),
            (wrong, ["does not match"]), (doubt, ["not sure it matches"]), (first, [])])
        self.assertEqual(listed[-1]["place"], "DEMO · Assembly")

    def test_what_the_td_sees(self):
        number = self.sent(comment="Please hurry")
        shown = self.inbox.show(BOSS, number)
        self.assertEqual((shown["text"], shown["comment"], shown["checks"], shown["from"]),
                         (REQUEST, "Please hurry", [], "Dev"))
        self.assertEqual(shown["previews"][0]["place"][0], ["Project", "DEMO"])
        self.assertFalse(shown["opened"])
        self.assertNotIn("SetTrackName", json.dumps(shown))  # not before the TD opens it
        self.assertIn("SetTrackName", self.do(self.inbox, "open", number)["code"])

    def test_the_code_must_be_opened_by_this_td(self):
        number = self.sent()
        shown = self.inbox.show(BOSS, number)
        values = {"script": shown["script"], "preview": shown["preview_id"], **NAMES}
        self.inbox.open(BOSS2, number, values)
        self.assertIn("not opened the code", self.refuses(self.inbox.approve, BOSS, number, values))
        self.inbox.open(BOSS, number, values)
        self.inbox.approve(BOSS, number, values)

    def test_incomplete_preview_blocks_until_a_complete_one(self):
        self.incomplete = True
        number = self.sent()
        self.do(self.inbox, "open", number)
        self.assertEqual(self.inbox.show(BOSS, number)["blocks"], ["The preview is incomplete."])
        with self.assertRaisesRegex(Exception, "incomplete"):
            self.do(self.inbox, "approve", number, **NAMES)
        self.incomplete = False
        self.assertEqual(self.do(self.inbox, "preview", number)["blocks"], [])
        self.do(self.inbox, "approve", number, **NAMES)

    def test_a_failed_preview_keeps_the_earlier_one(self):
        number = self.sent()
        self.failed = "not_running"
        shown = self.do(self.inbox, "preview", number)
        self.assertTrue(shown["run"]["problem"])
        self.assertEqual(len(shown["previews"]), 1)

    def test_two_projects_are_both_shown(self):
        number = self.sent()
        shown = self.do(self.inbox, "preview", number)
        self.assertEqual((len(shown["previews"]), shown["two_places"]), (2, ""))
        self.project = ("p2", "OTHER FILM")
        shown = self.do(self.inbox, "preview", number)
        self.assertEqual([entry["place"][0][1] for entry in shown["previews"]],
                         ["OTHER FILM", "DEMO"])
        self.assertEqual([entry["by"] for entry in shown["previews"]], ["Dev TD", "Dev"])
        self.assertIn('"OTHER FILM" and "DEMO"', shown["two_places"])

    def test_reject_needs_a_comment(self):
        number = self.sent()
        for comment in ("", "   ", None):
            with self.assertRaisesRegex(Exception, "comment"):
                self.do(self.inbox, "reject", number, comment=comment)
        self.do(self.inbox, "reject", number, comment="Wrong track")
        decision = self.app.show(USER, number)["sent"]["decision"]
        self.assertEqual((decision["approved"], decision["comment"]), (False, "Wrong track"))
        self.assertEqual(self.app.listing(USER)[0]["label"], "Rejected by the TD")
        listed = self.inbox.listing(BOSS)
        self.assertEqual((len(listed["to_review"]), len(listed["decided"])), (0, 1))
        self.assertEqual(self.library.listing(BOSS)["items"], [])

    def test_only_one_decision(self):
        number = self.sent()
        self.do(self.inbox, "open", number)
        self.do(self.inbox, "approve", number, comment="Good", **NAMES)
        for action, values in (("approve", NAMES), ("reject", {"comment": "No"}), ("preview", {}),
                               ("edit", {"code": NAMED}), ("discard", {}), ("open", {})):
            with self.subTest(action), self.assertRaisesRegex(Exception, "already"):
                self.do(self.inbox, action, number, **values)
        self.assertEqual(self.app.show(USER, number)["sent"]["decision"]["comment"], "Good")

    def test_edit(self):
        number = self.sent()
        with self.assertRaisesRegex(Exception, "not opened"):
            self.do(self.inbox, "edit", number, code=NAMED)
        self.do(self.inbox, "open", number)
        shown = self.do(self.inbox, "edit", number, code=BAD)
        self.assertTrue(shown["checks"])
        self.assertEqual(shown["blocks"], ["The checker refuses this code.",
                                           "This code has no preview: make one."])
        self.assertEqual(shown["previews"][0]["note"][:26], "This is the preview of the")
        with self.assertRaisesRegex(Exception, "checker"):
            self.do(self.inbox, "preview", number)
        with self.assertRaisesRegex(Exception, "checker"):
            self.do(self.inbox, "approve", number, **NAMES)
        shown = self.do(self.inbox, "edit", number, code=NAMED)  # previews by itself
        self.assertEqual((shown["blocks"], shown["original"]), ([], SCRIPT))
        # Another TD has not seen the new code.
        self.assertEqual(self.inbox.show(BOSS2, number)["blocks"], ["You have not opened the code."])
        self.do(self.inbox, "approve", number, **NAMES)
        mine = self.app.show(USER, number)
        self.assertEqual(mine["code"], SCRIPT)  # the assistant's own code does not change
        self.assertIn("changed the code", mine["sent"]["decision"]["edited"])
        item = self.library.show(USER, mine["sent"]["decision"]["item"])
        self.assertEqual((item["author"], item["edited_by"], item["approver"]),
                         ("Dev", "Dev TD", "Dev TD"))
        self.assertEqual(self.inbox.show(BOSS, number)["code"], NAMED)

    def test_an_edit_needs_its_own_preview(self):
        number = self.sent()
        self.do(self.inbox, "open", number)
        self.failed = "not_running"
        shown = self.do(self.inbox, "edit", number, code=NAMED)
        self.assertEqual(shown["blocks"], ["This code has no preview: make one."])

    def test_go_back_to_the_original(self):
        number = self.sent()
        first = self.do(self.inbox, "open", number)
        self.do(self.inbox, "edit", number, code=NAMED)
        shown = self.do(self.inbox, "discard", number)
        self.assertEqual((shown["script"], shown["edited"], shown["blocks"]),
                         (first["script"], "", []))

    def test_what_the_page_showed_must_be_current(self):
        number = self.sent()
        old = self.do(self.inbox, "open", number)
        self.do(self.inbox, "edit", number, code=NAMED)
        values = {"script": old["script"], "preview": old["preview_id"], "comment": "x",
                  "code": NAMED + "\n#", **NAMES}
        for action in ("approve", "reject", "edit", "preview", "open", "discard"):
            self.refuses(getattr(self.inbox, action), BOSS, number, values)
        current = self.inbox.show(BOSS, number)
        self.refuses(self.inbox.approve, BOSS, number,
                     {**values, "script": current["script"]})  # an older preview

    def test_a_request_without_a_script(self):
        number = self.without_script()
        shown = self.inbox.show(BOSS, number)
        self.assertEqual((shown["script"], shown["blocks"]), (None, ["There is no script."]))
        self.assertEqual(shown["start"], START_PATH.read_text(encoding="utf-8"))
        for action in ("open", "preview", "approve"):
            with self.subTest(action), self.assertRaisesRegex(Exception, "no script"):
                self.do(self.inbox, action, number, **NAMES)
        self.do(self.inbox, "edit", number, code=NAMED)
        self.do(self.inbox, "approve", number, **NAMES)
        decision = self.app.show(USER, number)["sent"]["decision"]
        self.assertIn("wrote the script", decision["edited"])
        self.assertTrue(decision["item"])

    def test_limits(self):
        number = self.sent()
        self.do(self.inbox, "open", number)
        for values in ({"name": ""}, {"name": "x" * 101}, {"description_fr": "", "description_en": " "},
                       {"description_en": "x" * 501}, {"description_en": 4}):
            with self.subTest(values), self.assertRaises(Exception):
                self.do(self.inbox, "approve", number, **{**NAMES, **values})
        for code in ("", None, 3, "x" * (MAX_CODE + 1), "\ud800", SCRIPT):
            with self.subTest(str(code)[:5]), self.assertRaises(td_module.Refusal):
                self.do(self.inbox, "edit", number, code=code)
        self.do(self.inbox, "approve", number, **{**NAMES, "description_fr": ""})

    def test_no_index(self):
        number = self.sent()
        self.do(self.inbox, "open", number)
        (self.config.data_dir / "api_index.json").unlink()
        self.assertEqual(self.inbox.show(BOSS, number)["blocks"], ["The API index is not built."])

    def test_a_request_that_was_not_sent_is_not_found(self):
        shown = self.ready()
        self.refuses(self.inbox.show, BOSS, shown["id"], status=404)
        self.refuses(self.inbox.open, BOSS, shown["id"], {}, status=404)

    def test_restart_during_a_preview(self):
        number = self.sent()
        script = self.inbox.show(BOSS, number)["script"]
        run = self.app.store.add_run(script, BOSS, True, "x")
        self.assertIn("The preview is in progress.", self.inbox.show(BOSS, number)["blocks"])
        self.inbox.cancel(BOSS, number, {})
        self.assertEqual(self.app.store.run(run)["status"], "cancelled")
        self.app.store.add_run(script, BOSS, True, "x")
        self.app.store.recover()
        self.assertIn("stopped", self.inbox.show(BOSS, number)["run"]["problem"])


class LibraryTest(TdCase):
    def test_what_is_kept(self):
        with mock.patch.dict(INDEX, {"resolve_version": "21.2.1"}):
            item = self.approved(NAMED)
        shown = self.library.show(USER, item)
        self.assertEqual((shown["name"], shown["description"], shown["author"], shown["approver"],
                          shown["resolve_version"], shown["number"]),
                         ("Rename a track", "Renames a video track", "Dev", "Dev TD", "21.2.1", 1))
        self.assertRegex(shown["time"], r"\d{4}-\d\d-\d\d")
        self.assertEqual(shown["values"], [["Video track", "2"], ["New name", "Drone"]])
        self.assertIsNone(shown["review"])

    def test_assistants_can_open_and_preview(self):
        item = self.approved()
        script = self.library.show(USER, item)["script"]
        self.assertEqual(self.library.code(OTHER, item, {"script": script})["code"], SCRIPT)
        self.library.try_out(OTHER, item, {"script": script})
        self.settle(self.library, item)
        self.wait_run(OTHER, item)
        self.assertEqual(self.library.show(OTHER, item)["preview"]["by"], "Other")
        self.assertIsNone(self.library.show(USER, item)["preview"])  # each user has their own

    def wait_run(self, user, item):
        for _ in range(1000):
            if not self.library.show(user, item)["run"]["busy"]:
                return
            time.sleep(0.01)

    def test_search_in_both_languages(self):
        track = self.approved()
        flag = self.approved(name="Blue flags", description_fr="Ajoute un flag bleu",
                             description_en="Adds a blue flag to interviews")
        for query, wanted in (("rename track", [track]), ("renommer une piste", [track]),
                              ("flag bleu", [flag]), ("interviews", [flag]), ("multicam", []),
                              ("", [flag, track])):
            with self.subTest(query):
                self.assertEqual([entry["id"] for entry in
                                  self.library.listing(USER, query)["items"]], wanted)
        self.assertFalse(self.library.listing(USER, "flag")["by_meaning"])
        with mock.patch.object(td_module, "compare", return_value=[0.2, 0.9]):
            found = self.library.listing(USER, "zzz")
        self.assertEqual(([entry["id"] for entry in found["items"]], found["by_meaning"]),
                         ([track], True))

    def test_every_version_is_kept(self):
        item = self.approved()
        self.do(self.library, "edit", item, code=NAMED)
        self.assertEqual(self.library.show(USER, item)["number"], 1)  # until the approval
        self.refuses(self.library.code, USER, item,
                     {"script": self.settle(self.library, item)["script"]}, status=404)
        self.do(self.library, "approve", item, **{**NAMES, "name": "Better"})
        shown = self.library.show(USER, item)
        self.assertEqual([(version["number"], version["name"], version["edited_by"])
                          for version in shown["versions"]],
                         [(2, "Better", "Dev TD"), (1, "Rename a track", "")])
        codes = [self.library.code(USER, item, {"script": version["script"]})["code"]
                 for version in shown["versions"]]
        self.assertEqual(codes, [NAMED, SCRIPT])
        self.assertEqual(shown["author"], "Dev")

    def test_an_edit_has_the_same_checks(self):
        item = self.approved()
        self.do(self.library, "edit", item, code=BAD)
        with self.assertRaisesRegex(Exception, "checker"):
            self.do(self.library, "approve", item, **NAMES)
        self.incomplete = True
        self.do(self.library, "edit", item, code=NAMED)
        with self.assertRaisesRegex(Exception, "incomplete"):
            self.do(self.library, "approve", item, **NAMES)
        self.do(self.library, "discard", item)
        with self.assertRaisesRegex(Exception, "not changed"):
            self.do(self.library, "approve", item, **NAMES)

    def test_withdraw_and_bring_back(self):
        item = self.approved()
        script = self.library.show(USER, item)["script"]
        self.library.withdraw(BOSS, item, {})
        self.refuses(self.library.withdraw, BOSS, item, {})
        for action, *values in ((self.library.show,), (self.library.code, {"script": script}),
                                (self.library.try_out, {"script": script}),
                                (self.library.cancel, {})):
            self.refuses(action, USER, item, *values, status=404)
        self.assertEqual(self.library.listing(USER, withdrawn=True)["items"], [])
        self.assertEqual(self.library.listing(BOSS)["items"], [])
        self.assertTrue(self.library.listing(BOSS, withdrawn=True)["items"][0]["withdrawn"])
        self.assertEqual(self.app.store.examples(), [])
        self.assertEqual(self.app.store.script(script), SCRIPT)  # it is not deleted
        # The preview of the first approval does not count any more.
        with self.assertRaisesRegex(Exception, "no preview"):
            self.do(self.library, "approve", item, **NAMES)
        self.incomplete = True
        self.do(self.library, "preview", item)
        with self.assertRaisesRegex(Exception, "incomplete"):
            self.do(self.library, "approve", item, **NAMES)
        self.incomplete = False
        self.do(self.library, "preview", item)
        self.do(self.library, "approve", item, **NAMES)
        self.assertEqual(self.library.show(USER, item)["number"], 2)

    def test_an_assistant_preview_does_not_count_for_the_td(self):
        item = self.approved()
        script = self.library.show(USER, item)["script"]
        self.library.withdraw(BOSS, item, {})
        run = self.app.store.add_run(script, USER, False, "x")
        self.app.store.move_run(run, ["queued"], "done", preview_id=1)
        self.assertIn("This code has no preview: make one.",
                      self.library.show(BOSS, item)["review"]["blocks"])


class ServerRefusesAssistantsTest(TdCase):
    """An assistant calls each TD action directly, without the page."""

    ask = test_assistant.HttpTest.ask
    PLACES = {"inbox": ("open", "edit", "discard", "preview", "approve", "reject", "cancel",
                        "test"),
              "library": ("open", "edit", "discard", "preview", "approve", "withdraw")}

    def setUp(self):
        super().setUp()
        serve(self)

    def everything(self):
        with closing_database(self.app.store.path) as database:
            return list(database.iterdump())

    def test_every_td_action(self):
        number = self.sent()
        item = self.approved()
        shown = self.do(self.inbox, "open", number)  # so that only the role is missing
        before = self.everything()
        numbers = {"inbox": number, "library": item}
        for cookie in ("", f"{ROLE_COOKIE}=assistant", f"{ROLE_COOKIE}=admin", "role=td"):
            for place, actions in self.PLACES.items():
                for action in actions:
                    with self.subTest(place=place, action=action, cookie=cookie):
                        values = {"script": shown["script"] if place == "inbox" else
                                  self.library.show(BOSS, item)["script"],
                                  "preview": shown["preview_id"], "code": NAMED, "comment": "x",
                                  "role": "td", "user": "dev-td", **NAMES}
                        status, _, text = self.ask(
                            "POST", f"/api/{place}/{numbers[place]}/{action}", values,
                            Cookie=cookie)
                        self.assertEqual(status, 403, text)
                        self.assertEqual(json.loads(text), {"error": "Only the TD can do this."})
            for path in ("/api/inbox", f"/api/inbox/{number}"):
                self.assertEqual(self.ask("GET", path, Cookie=cookie)[0], 403)
        self.assertEqual(self.everything(), before)
        # The same call by a TD works.
        self.assertEqual(self.ask("POST", f"/api/inbox/{number}/reject",
                                  {"script": shown["script"], "comment": "No"},
                                  Cookie=f"{ROLE_COOKIE}=td")[0], 200)

    def test_every_action_is_in_the_test_above(self):
        """A new action must be added there, or to what everyone can do."""
        everyone = {"library": {"listing", "show", "code", "try_out", "cancel", "test",
                                "run"},
                    "inbox": {"listing", "show"}}
        for place, desk in (("inbox", self.inbox), ("library", self.library)):
            actions = {name for name in dir(desk) if not name.startswith("_")
                       and callable(getattr(desk, name)) and name not in ("app", "store")}
            # Not actions: what approved.py also uses. The server has no address for them.
            actions -= {"start_preview", "found", "search", "about"}
            self.assertEqual(actions, everyone[place] | set(self.PLACES[place]))

    def test_role_switch(self):
        status, headers, _ = self.ask("POST", "/api/role", {"role": "td"})
        self.assertEqual(status, 200)
        cookie = headers["Set-Cookie"].split(";")[0]
        self.assertIn("/inbox.js", self.ask("GET", "/inbox", Cookie=cookie)[2])
        status, headers, _ = self.ask("GET", "/inbox")
        self.assertEqual((status, headers["Location"]), (303, "/"))
        self.assertNotIn('href="/inbox"', self.ask("GET", "/")[2])
        self.assertEqual(self.ask("POST", "/api/role", {"role": "owner"})[0], 400)
        self.assertEqual(self.ask("POST", "/api/role", {"role": "td"},
                                  Origin="http://example.com")[0], 403)

    def test_library_by_http(self):
        item = self.approved()
        for language, wanted in (("fr", "Renomme une piste vidéo"), ("en", "Renames a video track")):
            _, _, text = self.ask("GET", "/api/library?q=rename%20track",
                                  Cookie=f"script_assistant_language={language}")
            self.assertEqual(json.loads(text)["items"][0]["description"], wanted)
        script = json.loads(self.ask("GET", f"/api/library/{item}")[2])["script"]
        status, _, text = self.ask("POST", f"/api/library/{item}/code", {"script": script})
        self.assertEqual((status, json.loads(text)["code"]), (200, SCRIPT))
        self.assertEqual(self.ask("POST", f"/api/library/{item}/try", {"script": script})[0], 200)
        self.assertEqual(self.ask("POST", f"/api/library/{item}/cancel", {})[0], 200)

    def test_two_different_users(self):
        config = mock.Mock(language="en")
        boss = current_user(config, {"Cookie": remember_role(TD).split(";")[0]})
        self.assertEqual(boss.role, TD)
        self.assertNotEqual(boss.id, current_user(config, {}).id)


def serve(case):
    """The same server as in HttpTest, with the application of this test."""
    case.server = server.create_server(case.config, assistant=lambda config: case.app)
    thread = threading.Thread(target=case.server.serve_forever)
    thread.start()
    case.addCleanup(case.server.server_close)
    case.addCleanup(thread.join)
    case.addCleanup(case.server.shutdown)
    quiet = mock.patch.object(server.BaseHTTPRequestHandler, "log_message")
    quiet.start()
    case.addCleanup(quiet.stop)


def closing_database(path):
    return closing(sqlite3.connect(path))


class ExampleTest(TdCase):
    def example(self, request, approved, closeness=None):
        with mock.patch.object(writer, "closest", return_value=(closeness, CLOSE)) \
                if closeness else mock.patch.object(writer, "MAX_NOTES", 3):
            return writer.choose_example(self.config, INDEX, request, approved)

    def test_which_one(self):
        built_in = writer.EXAMPLE_PATH.read_text(encoding="utf-8")
        close = {"text": "Rename a video track", "source": NAMED}
        self.assertEqual(self.example(REQUEST, []), built_in)
        self.assertEqual(self.example(REQUEST, [close]), NAMED)  # by words, without Ollama
        self.assertEqual(self.example("Add a flag", [close]), built_in)
        other = {"text": "x", "source": SCRIPT.lstrip()}
        self.assertEqual(self.example("x", [close, other], [0.7, 0.9]), SCRIPT.strip() + "\n")
        self.assertEqual(self.example("x", [close, other], [0.5, 0.61]), built_in)
        refused = {"text": "x", "source": BAD}  # approved before an update, for example
        self.assertEqual(self.example("x", [refused, close], [0.9, 0.7]), NAMED)
        long = {"text": "x", "source": NAMED + "#" * writer.MAX_EXAMPLE}
        self.assertEqual(self.example("x", [long]), built_in)

    def test_an_empty_library_changes_nothing(self):
        prompt = writer.make_prompt(self.config, INDEX, REQUEST, frozenset())
        self.assertEqual(prompt, writer.make_prompt(self.config, INDEX, REQUEST, frozenset(), []))

    def test_the_model_receives_the_approved_script(self):
        prompts = []

        def ask(config, messages):
            prompts.append(messages[0]["content"])
            return reply(SCRIPT)

        item = self.approved(NAMED)
        self.app.jobs.ask = ask
        self.wait(self.app.create(USER, {"text": REQUEST}))
        self.library.withdraw(BOSS, item, {})
        self.wait(self.app.create(USER, {"text": REQUEST}))
        self.assertIn(NAMED, prompts[0])
        self.assertNotIn(NAMED, prompts[1])


class NamedValuesTest(unittest.TestCase):
    def test_plain_words(self):
        source = ('"""Doc."""\nimport sys\nDRY_RUN = True\nVIDEO_TRACK = 2\nMARKER_COLOR = "Blue"\n'
                  'TRACK_TYPE = "video"\nNAMES = ["A", "B"]\nTARGET_LEVEL = -23.5\nprint(1)\nLATE = 4\n')
        self.assertEqual(describe_values(source, "en"), [
            ["Video track", "2"], ["Marker color", "Blue"], ["Track type", "video"],
            ["Names", "A, B"], ["Target level", "-23.5"]])
        self.assertEqual(describe_values(source, "fr")[:3], [
            ["Piste vidéo", "2"], ["Couleur du marker", "Blue"], ["Type de piste", "vidéo"]])
        self.assertEqual(label("BIN_NAME", "fr"), "Nom du bin")

    def values(self, code):
        return [value for _, value in buried_values(START + code, INDEX)]

    def test_buried(self):
        self.assertEqual(self.values('timeline.SetTrackName("video", 2, "Drone")\n'), [2, "Drone"])
        self.assertEqual(self.values('if timeline.GetName() == "Final":\n    pass\n'), ["Final"])
        self.assertEqual(self.values('color = "Red"\n'), ["Red"])
        self.assertEqual(self.values('count = 0\nprint("Hello", 5)\n'), [])
        self.assertEqual(buried_values(NAMED, INDEX), [])

    def test_a_warning_does_not_block(self):
        case = InboxTest("test_edit")
        case.setUp()
        self.addCleanup(case.doCleanups)
        number = case.sent()
        shown = case.do(case.inbox, "open", number)
        self.assertEqual(len(shown["buried"]), 2)
        self.assertEqual(shown["blocks"], [])

    @unittest.skipUnless(local_index(), "no local API index")
    def test_the_start_script_passes(self):
        source = START_PATH.read_text(encoding="utf-8")
        self.assertEqual(check_script(source, local_index()), [])
        self.assertEqual(buried_values(source, local_index()), [])


class MigrationTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def old(self):
        with closing_database(self.folder / DATABASE_NAME) as database:
            database.executescript(SCHEMA + '''
                INSERT INTO requests (id, user_id, user_name, created, updated, text, status)
                VALUES (7, 'dev', 'Dev', '2026', '2026', 'Keep me', 'ready');
                PRAGMA user_version = 1;''')

    def test_requests_are_kept_and_saved_first(self):
        self.old()
        self.assertEqual(Store(self.folder).get(7)["text"], "Keep me")
        Store(self.folder)  # only once
        backups = list(self.folder.glob("*backup*"))
        self.assertEqual([path.name for path in backups], ["requests-v1-backup.sqlite3"])
        with closing_database(backups[0]) as database:
            self.assertEqual(database.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(database.execute("SELECT text FROM requests").fetchone()[0], "Keep me")

    def test_a_backup_is_never_replaced(self):
        self.old()
        (self.folder / "requests-v1-backup.sqlite3").write_text("mine", encoding="utf-8")
        Store(self.folder)
        self.assertEqual((self.folder / "requests-v1-backup.sqlite3").read_text(), "mine")
        self.assertTrue((self.folder / "requests-v1-backup-1.sqlite3").exists())

    def test_a_failed_migration_changes_nothing(self):
        self.old()
        with mock.patch("script_assistant.store.LIBRARY_SCHEMA", LIBRARY_SCHEMA + "BROKEN;"), \
                self.assertRaises(sqlite3.Error):
            Store(self.folder)
        with closing_database(self.folder / DATABASE_NAME) as database:
            self.assertEqual(database.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(database.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE name = 'items'").fetchone()[0], 0)

    def test_a_newer_version_is_refused(self):
        with closing_database(self.folder / DATABASE_NAME) as database:
            database.execute("PRAGMA user_version = 99")
        with self.assertRaises(StoreError):
            Store(self.folder)
        self.assertEqual(list(self.folder.glob("*backup*")), [])

    @unittest.skipUnless((ROOT / ".git").exists(), "not a Git repository")
    def test_git_ignores_the_database_and_its_backups(self):
        for name in ("data/requests.sqlite3", "data/requests-v1-backup.sqlite3",
                     "elsewhere/requests.sqlite3", "elsewhere/requests-v1-backup-1.sqlite3",
                     "elsewhere/requests.sqlite3-journal"):
            with self.subTest(name):
                self.assertEqual(subprocess.run(["git", "check-ignore", "-q", name],
                                                cwd=ROOT, check=False).returncode, 0)
        tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
                                 check=True).stdout
        self.assertNotIn("sqlite3", tracked)


if __name__ == "__main__":
    unittest.main()
