"""The assistant page, with a fake model and a fake Resolve: no test needs either."""

import ast
import inspect
import json
import re
import shutil
import string
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from script_assistant import assistant as assistant_module
from script_assistant import jobs as jobs_module
from script_assistant import named_values, ollama, preview_sentences, server, store, td
from script_assistant.api_index import build_index
from script_assistant.assistant import Assistant, Refusal
from script_assistant.cancel import Cancelled, Token
from script_assistant.config import Config, ConfigError
from script_assistant.identity import ASSISTANT, COOKIE, User, current_user
from script_assistant.jobs import Jobs
from script_assistant.ollama import ModelError, Reply
from script_assistant.page_text import PAGE
from script_assistant.preview import Preview, read_place, run_preview
from script_assistant.preview_report import view
from script_assistant.preview_rules import CHANGES
from script_assistant.preview_sentences import NOUNS, SENTENCES, SWITCHES, WORDS, sentence
from script_assistant.server import create_server, local_address
from script_assistant.store import Store
from tests.fake_resolve import STUB
from tests.test_checker import local_index
from tests.test_preview import CHILD, INDEX, START, play

USER = User("dev", "Dev", ASSISTANT, "en")
OTHER = User("other", "Other", ASSISTANT, "en")
SCRIPT = START + '''
print("Track 1 is off")
if not DRY_RUN:
    timeline.SetTrackName("video", 2, "Drone")
'''
BAD = START + "timeline.Invented()\n"
REQUEST = "Rename video track 2 to Drone"


def reply(script):
    return Reply(f"```python\n{script}```", True)


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = Config(
            host="127.0.0.1", port=0, language="en", data_dir=Path(folder.name),
            notes_dir=Path(folder.name), resolve_docs_path=None, resolve_app_path=None,
            ollama_url="http://127.0.0.1:1", ollama_model="m", ollama_search_model="")
        for module in (jobs_module, assistant_module):
            for name, value in (("load_index", INDEX), ("index_state", "current")):
                patch = mock.patch.object(module, name, return_value=value)
                patch.start()
                self.addCleanup(patch.stop)
        self.free = 50  # percent of free memory, instead of the real one
        patch = mock.patch("script_assistant.memory.free_percent", lambda: self.free)
        patch.start()
        self.addCleanup(patch.stop)
        (self.config.data_dir / "api_index.json").write_text("{}", encoding="utf-8")
        self.answers = []
        self.where = Preview("", "", project="DEMO", project_id="p1", timeline="Assembly",
                             timeline_id="t1", finished=True)
        self.app = self.make()

    def make(self, ask=None, preview=None):
        def answer(config, messages):
            found = self.answers.pop(0)
            if isinstance(found, Exception):
                raise found
            return reply(found)

        def fake_preview(config, index, source, request):
            return run_preview(config, index, source, request, child=CHILD)

        app = Assistant(
            self.config, lambda config, saved: Jobs(config, saved, ask or answer,
                                                    preview or fake_preview),
            place=lambda config, index: self.where, check=lambda config: None)
        self.addCleanup(app.close)
        return app

    def wait(self, number, app=None, until=lambda shown: not shown["busy"]):
        for _ in range(1000):
            shown = (app or self.app).show(USER, number)
            if until(shown):
                return shown
            time.sleep(0.01)
        self.fail(f"still {shown['status']}")

    def ready(self, script=SCRIPT, text=REQUEST):
        self.answers.append(script)
        shown = self.wait(self.app.create(USER, {"text": text}))
        self.assertEqual(shown["status"], "ready", shown)
        return shown

    def refuses(self, action, *args, status=409):
        with self.assertRaises(Refusal) as caught:
            action(*args)
        self.assertEqual(caught.exception.status, status)
        return str(caught.exception)


class FlowTest(Case):
    def send(self, shown, **values):
        self.app.send(USER, shown["id"], {"preview": shown["preview_id"], **values})
        return self.app.show(USER, shown["id"])

    def test_from_request_to_td(self):
        shown = self.ready()
        change = shown["preview"]["changes"][0]
        self.assertEqual(change["sentence"],
                         'Renames video track 2 to "Drone", in the timeline "Assembly".')
        self.assertIn("SetTrackName", change["call"])
        self.assertNotIn("SetTrackName", change["sentence"])
        self.assertEqual(shown["preview"]["said"], ["Track 1 is off"])
        self.assertEqual(shown["code"], SCRIPT)
        sent = self.send(shown, matches="yes", comment=" thanks ")
        self.assertEqual((sent["status"], sent["sent"]["matches"], sent["sent"]["comment"]),
                         ("sent", "yes", "thanks"))
        row = self.app.store.get(shown["id"])
        self.assertEqual(self.app.store.script(row["sent_script"]), SCRIPT)
        self.assertEqual(self.app.listing(USER)[0]["flag"], "")
        self.refuses(self.send, shown)

    def test_the_question_must_be_answered(self):
        shown = self.ready()
        self.refuses(lambda: self.send(shown), status=400)
        self.refuses(lambda: self.send(shown, matches="maybe"), status=400)
        self.assertEqual(self.app.show(USER, shown["id"])["status"], "ready")

    def test_no_and_not_sure_are_flagged(self):
        for matches in ("no", "unsure"):
            self.send(self.ready(), matches=matches)
            self.assertEqual(self.app.listing(USER)[0]["flag"], PAGE["en"]["flags"][matches])

    def test_another_project_or_timeline_needs_a_new_preview(self):
        shown = self.ready()
        for name in ("project_id", "timeline_id"):
            with self.subTest(name), mock.patch.object(self.where, name, "other"):
                self.assertIn("Preview again", self.refuses(
                    lambda: self.send(shown, matches="yes")))
        self.where.finished, self.where.failed = False, "no_resolve"
        self.assertIn("Resolve does not answer", self.refuses(
            lambda: self.send(shown, matches="yes")))
        self.assertEqual(self.app.show(USER, shown["id"])["status"], "ready")

    def test_an_older_preview_cannot_be_sent(self):
        shown = self.ready()
        self.app.preview_again(USER, shown["id"], {})
        again = self.wait(shown["id"])
        self.assertNotEqual(again["preview_id"], shown["preview_id"])
        self.refuses(lambda: self.send(shown, matches="yes"))
        self.assertEqual(self.send(again, matches="yes")["status"], "sent")

    def test_refused_script(self):
        self.answers = [BAD] * 3
        shown = self.wait(self.app.create(USER, {"text": REQUEST}))
        self.assertEqual((shown["status"], shown["code"], shown["preview"]), ("refused", "", None))
        self.assertTrue(shown["reasons"])
        self.assertFalse(shown["can_send"])
        self.app.send(USER, shown["id"], {"without_script": True, "comment": "please help"})
        sent = self.app.show(USER, shown["id"])
        self.assertEqual((sent["status"], sent["code"]), ("sent", ""))
        self.assertEqual(self.app.listing(USER)[0]["flag"], "without a script")

    def test_a_script_is_not_sent_without_preview(self):
        self.app = self.make(preview=lambda *args: Preview("", "", failed="no_resolve"))
        self.answers = [SCRIPT]
        shown = self.wait(self.app.create(USER, {"text": REQUEST}))
        self.assertEqual((shown["status"], shown["can_preview"]), ("no_preview", True))
        self.assertIn("Resolve does not answer", shown["error"])
        self.refuses(lambda: self.send(shown, matches="yes"))
        self.app.send(USER, shown["id"], {"without_script": True})
        self.assertIsNone(self.app.store.get(shown["id"])["sent_script"])
        self.assertEqual(self.app.show(USER, shown["id"])["code"], "")

    def test_a_ready_script_cannot_be_dropped_silently(self):
        shown = self.ready()
        self.refuses(self.app.send, USER, shown["id"], {"without_script": True})

    def test_no_open_project(self):
        self.app = self.make(preview=lambda *args: Preview("", "", finished=True))
        self.answers = [SCRIPT]
        shown = self.wait(self.app.create(USER, {"text": REQUEST}))
        self.assertEqual(shown["error"], "No project is open in Resolve.")

    def test_incomplete_preview_keeps_its_warning(self):
        shown = self.ready(SCRIPT + 'name = timeline.GetTrackName("video", 2)\nprint(name)\n')
        self.assertIn("INCOMPLETE", shown["preview"]["warning"])
        self.assertTrue(shown["preview"]["reasons"])
        self.assertIn("INCOMPLETE", self.send(shown, matches="yes")["preview"]["warning"])
        with self.app.store._open() as database:
            self.assertEqual(database.execute("SELECT incomplete FROM previews").fetchone()[0], 1)

    def test_clip_question(self):
        number = self.app.create(USER, {"text": "Color every clip"})
        self.assertEqual(self.app.show(USER, number)["status"], "question")
        self.refuses(self.app.answer, USER, number, {"clip": "both"}, status=400)
        self.answers = [SCRIPT]
        self.app.answer(USER, number, {"clip": "timeline"})
        self.assertEqual(self.wait(number)["status"], "ready")
        self.refuses(self.app.answer, USER, number, {"clip": "bin"})

    def test_always_refused_before_the_model(self):
        """self.answers is empty: a call to the model would fail."""
        for text, words in (("Export an EDL of the timeline", "never export"),
                            ("Start the render", "never prepare or start a render")):
            shown = self.app.show(USER, self.app.create(USER, {"text": text}))
            self.assertEqual((shown["status"], shown["busy"]), ("not_possible", False))
            self.assertIn(words, shown["error"])
            self.assertTrue(shown["can_change"] and shown["can_try_anyway"])
        self.app.send(USER, shown["id"], {"without_script": True})
        self.assertEqual(self.app.show(USER, shown["id"])["status"], "sent")
        self.refuses(self.app.try_anyway, USER, shown["id"], {})

    def test_several_tasks_before_the_model(self):
        number = self.app.create(USER, {
            "text": "Rename video track 2 to Drone and export an EDL"})
        shown = self.app.show(USER, number)
        self.assertEqual(shown["status"], "several")
        self.assertFalse(shown["can_send"] or shown["can_send_without"])
        self.assertEqual([part["text"] for part in shown["parts"]],
                         ["Rename video track 2 to Drone", "Export an EDL"])
        self.assertEqual([bool(part["refused"]) for part in shown["parts"]], [False, True])
        self.ready(text=shown["parts"][0]["text"])
        self.assertEqual(self.app.show(USER, number)["parts"], shown["parts"])  # still there
        self.answers = [SCRIPT]
        self.wait(self.app.create(USER, {"text": REQUEST, "replaces": number}))
        self.assertEqual(self.app.show(USER, number)["status"], "replaced")

    def test_try_anyway(self):
        number = self.app.create(USER, {"text": "Lock audio track 1 and rename the timeline"})
        self.refuses(self.app.try_anyway, OTHER, number, {}, status=404)
        self.answers = [SCRIPT]
        self.app.try_anyway(USER, number, {})
        shown = self.wait(number)
        self.assertEqual((shown["status"], shown["error"]), ("ready", ""))
        self.refuses(self.app.try_anyway, USER, number, {})
        number = self.app.create(USER, {"text": "Color every clip, then export an EDL"})
        self.app.try_anyway(USER, number, {})
        self.assertEqual(self.app.show(USER, number)["status"], "question")

    def test_change_my_request(self):
        shown = self.ready()
        self.answers = [SCRIPT]
        number = self.app.create(USER, {"text": "Another text", "replaces": shown["id"]})
        self.wait(number)
        old = self.app.show(USER, shown["id"])
        self.assertEqual((old["status"], old["can_send"]), ("replaced", False))
        self.send(self.app.show(USER, number), matches="yes")
        self.answers = [SCRIPT]
        self.wait(self.app.create(USER, {"text": "Once more", "replaces": number}))
        self.assertEqual(self.app.show(USER, number)["status"], "sent")

    def test_model_problem(self):
        self.answers = [ModelError("model_unreachable", "address")]
        shown = self.wait(self.app.create(USER, {"text": REQUEST}))
        self.assertEqual(shown["status"], "error")
        self.assertIn("Ollama does not answer", shown["error"])
        self.assertTrue(shown["can_send_without"])

    def test_text_limits(self):
        for text in ("", "  ", "x" * 2001, None, 5):
            self.refuses(self.app.create, USER, {"text": text}, status=400)

    def test_requests_are_private(self):
        shown = self.ready()
        self.assertEqual(self.app.listing(OTHER), [])
        for action in (self.app.show, lambda user, n: self.app.send(user, n, {}),
                       lambda user, n: self.app.cancel(user, n, {}),
                       lambda user, n: self.app.preview_again(user, n, {}),
                       lambda user, n: self.app.answer(user, n, {}),
                       lambda user, n: self.app.create(user, {"text": "x", "replaces": n})):
            self.refuses(action, OTHER, shown["id"], status=404)

    def test_problems(self):
        self.assertEqual(self.app.problems(USER), [])
        self.where = Preview("", "", failed="no_resolve")
        self.app.check = mock.Mock(side_effect=ModelError("model_missing", "m"))
        ollama_text, resolve_text = self.app.problems(USER)
        self.assertIn("not installed in Ollama", ollama_text)
        self.assertIn("Resolve does not answer", resolve_text)

    def test_a_preview_that_works_ends_the_problem(self):
        """The page had asked Resolve again, and could wait 15 seconds for a wrong answer."""
        self.where = Preview("", "", timed_out=True)
        self.assertIn("did not answer in time", self.app.problems(USER)[0])
        self.ready()
        self.app.place = mock.Mock(side_effect=AssertionError("asked again"))
        self.assertEqual(self.app.problems(USER), [])

    def test_a_preview_without_an_answer_shows_the_problem(self):
        app = self.make(preview=lambda *_: Preview("", "", timed_out=True))
        self.answers.append(SCRIPT)
        shown = self.wait(app.create(USER, {"text": REQUEST}), app)
        self.assertIn("did not answer in time", shown["error"])
        self.assertIn("did not answer in time", app.problems(USER)[0])

    def test_an_old_answer_is_not_used(self):
        self.ready()
        self.where = Preview("", "", failed="no_resolve")
        with mock.patch.object(jobs_module, "FRESH", 0):
            self.assertIn("Resolve does not answer", self.app.problems(USER)[0])

    def test_resolve_is_not_asked_during_the_work(self):
        started, go = threading.Event(), threading.Event()

        def ask(config, messages):
            started.set()
            go.wait(10)
            return reply(SCRIPT)
        app = self.make(ask=ask)
        app.place = mock.Mock(side_effect=AssertionError("asked"))
        number = app.create(USER, {"text": REQUEST})
        started.wait(10)
        self.assertEqual(app.problems(USER), [])
        go.set()
        self.wait(number, app)

    def test_a_late_check_does_not_hide_a_newer_answer(self):
        def place(config, index):  # a preview works while this check waits
            self.app.jobs._heard(Preview("", "", project_id="p1"))
            return Preview("", "", timed_out=True)
        self.app.place = place
        self.assertEqual(self.app.problems(USER), [])

    def test_the_model_is_unloaded_before_each_preview(self):
        order, make = [], self.app.jobs.preview

        def preview(*values):
            order.append("preview")
            return make(*values)
        self.app.jobs.preview = preview
        with mock.patch.object(jobs_module, "make_room",
                               lambda config: order.append("unload") or 9):  # low: it goes on
            shown = self.ready()
            self.app.preview_again(USER, shown["id"], {})
            self.assertEqual(self.wait(shown["id"])["status"], "ready")
        self.assertEqual(order, ["unload", "preview"] * 2)


class CancelTest(Case):
    def test_while_the_model_works(self):
        with silent_server() as url:
            config = Config(**{**vars(self.config), "ollama_url": url})
            app = self.make(ask=lambda _, messages: ollama.chat(config, messages))
            number = app.create(USER, {"text": REQUEST})
            waiting = app.create(USER, {"text": REQUEST})
            self.wait(number, app, lambda shown: app.store.get(number)["attempt"] == 1)
            app.cancel(USER, waiting, {})
            self.assertEqual(app.show(USER, waiting)["status"], "cancelled")
            started = time.monotonic()
            app.cancel(USER, number, {})
            shown = self.wait(number, app)
            self.assertLess(time.monotonic() - started, 3)
        self.assertEqual((shown["status"], shown["error"]), ("cancelled", "You cancelled."))
        self.assertTrue(shown["can_change"])

    def test_during_the_preview(self):
        self.answers = [START + "while True:\n    time.sleep(0.1)\n"]
        number = self.app.create(USER, {"text": REQUEST})
        self.wait(number, until=lambda shown: shown["status"] == "previewing")
        time.sleep(0.3)
        self.app.cancel(USER, number, {})
        self.assertEqual(self.wait(number)["status"], "no_preview")  # the script is kept

    def test_an_earlier_preview_is_kept(self):
        shown = self.ready()
        with self.app.jobs.lock:  # the work cannot start
            self.app.preview_again(USER, shown["id"], {})
            self.assertTrue(self.app.store.move(shown["id"], ["queued"], store.resting(
                self.app.store.get(shown["id"]), "cancelled")))
        self.assertEqual(self.app.show(USER, shown["id"])["preview_id"], shown["preview_id"])

    def test_token(self):
        token = Token()
        token.cancel()
        with token.active(), self.assertRaises(Cancelled):
            with ollama.stoppable(lambda: None):
                self.fail("must not start")

    def test_restart(self):
        for status, script in (("writing", ""), ("previewing", SCRIPT)):
            number = self.app.store.create(USER, REQUEST, None, status)
            if script:
                self.app.store.move(number, [status], status,
                                    script_id=self.app.store.add_script(number, script))
        app = self.make()
        self.assertEqual([item["status"] for item in app.listing(USER)],
                         ["no_preview", "interrupted"])
        self.assertIn("was stopped", app.show(USER, 1)["error"])


class silent_server:
    """Accepts a question and never answers, like a model that is still writing."""

    def __enter__(self):
        self.end = threading.Event()
        end = self.end

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                end.wait(20)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        return f"http://127.0.0.1:{self.server.server_port}"

    def __exit__(self, *error):
        self.end.set()
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()


class PlaceTest(unittest.TestCase):
    def test_no_script_runs(self):
        config = mock.Mock(resolve_docs_path=None, resolve_app_path=None)
        place = read_place(config, INDEX, child=CHILD)
        self.assertEqual((place.project_id, place.timeline_id, place.finished, place.sent_changes),
                         ("p1", "t1", True, 0))
        self.assertTrue(place.usable)


class SentenceTest(unittest.TestCase):
    def sentences(self, code, language="en"):
        preview, _ = play(code)
        return [change["sentence"] for change in view(preview, INDEX, language)["changes"]]

    def test_examples(self):
        cases = (
            ("if not DRY_RUN:\n    item.SetClipEnabled(False)\n",
             'Disables the timeline clip "Interview".',
             "Désactive le clip de timeline « Interview »."),
            ("if not DRY_RUN:\n    item.SetClipEnabled(True)\n",
             'Enables the timeline clip "Interview".', "Active le clip de timeline « Interview »."),
            ('if not DRY_RUN:\n    timeline.DeleteTrack("video", 1)\n',
             'Deletes video track 1 in the timeline "Assembly".',
             "Supprime la piste vidéo 1 dans la timeline « Assembly »."),
            ('for clip in bin.GetClipList():\n    if clip and not DRY_RUN:\n'
             '        clip.AddFlag("Red")\n',
             "Adds a Red flag on 3 bin clips.", "Ajoute un flag Red sur 3 clips de bin."),
            ("clips = bin.GetClipList()\nif clips and not DRY_RUN:\n    pool.DeleteClips(clips)\n",
             "Deletes 3 bin clips from the Media Pool.",
             "Supprime 3 clips de bin dans le Media Pool."),
        )
        for code, *expected in cases:
            for language, wanted in zip(("en", "fr"), expected):
                with self.subTest(wanted):
                    self.assertEqual(self.sentences(code, language), [wanted])

    def group(self, owner, name, *args):
        return [{"owner": owner, "name": name, "args": list(args),
                 "object": {"type": owner, "new": False, "name": "A"}}]

    def test_nothing_is_hidden(self):
        clips = {"list": [{"object": {"type": "TimelineItem", "new": False, "name": "Shot"}}]}
        group = self.group("Timeline", "DeleteClips", clips, {"value": True})
        text = sentence(group, ["timelineItems", "rippleDelete"], "en")
        self.assertIn("rippleDelete = yes", text)
        unknown = self.group("Timeline", "SetTrackName", {"value": "video"}, {"value": 1},
                             {"unknown": "x"})
        self.assertIn("an unknown value", sentence(unknown, [], "en"))

    def test_what_is_not_clear_is_said(self):
        for group in (
                self.group("Timeline", "Invented"),
                self.group("Timeline", "DeleteTrack"),  # values missing
                self.group("TimelineItem", "SetClipEnabled", {"value": 0}),
                self.group("TimelineItem", "SetClipEnabled", {"unknown": "x"})):
            text = sentence(group, [], "en")
            self.assertIn("no plain sentence", text)
            self.assertIn(group[0]["name"], text)

    def test_both_languages_use_the_same_values(self):
        pairs = {**SENTENCES}
        for name, (_, on, off) in SWITCHES.items():
            pairs[name + " on"], pairs[name + " off"] = on, off
        for name, (french, english) in pairs.items():
            with self.subTest(name):
                fields = [sorted((field, kind) for _, field, kind, _ in
                                 string.Formatter().parse(text) if field)
                          for text in (french, english)]
                self.assertEqual(*fields)
                self.assertNotRegex(french, r"\bde \{\d")
        self.assertEqual(NOUNS["fr"].keys(), NOUNS["en"].keys())
        self.assertEqual(WORDS["fr"].keys(), WORDS["en"].keys())

    def test_sentences_fit_the_documentation(self):
        index = local_index()
        if index is None:
            self.skipTest("no local index")
        for key in [*SENTENCES, *SWITCHES]:
            owner, _, name = key.rpartition(".")
            self.assertIn(name, CHANGES)
            functions = [f for f in index["functions"]
                         if f["name"] == name and owner in ("", f["object"])]
            self.assertTrue(functions, key)
            text = " ".join(SWITCHES[name][1] if key in SWITCHES else SENTENCES[key])
            needed = max([int(field) + (kind == "track") for _, field, kind, _ in
                          string.Formatter().parse(text) if field and field.isdigit()] or [-1])
            for function in functions:
                self.assertLess(needed, len(function["signatures"][0]["args"]), key)


class HttpTest(Case):
    def setUp(self):
        super().setUp()
        self.server = create_server(self.config, assistant=lambda config: self.app)
        thread = threading.Thread(target=self.server.serve_forever)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        quiet = mock.patch.object(server.BaseHTTPRequestHandler, "log_message")
        quiet.start()
        self.addCleanup(quiet.stop)

    def ask(self, method, path, values=None, **headers):
        """Return (status, headers, text)."""
        names = {"Host": "Host", "Origin": "Origin", "Cookie": "Cookie", "Type": "Content-Type"}
        sent = {"Content-Type": "application/json",
                **{names[name]: value for name, value in headers.items()}}
        body = None if values is None else (
            values if isinstance(values, bytes) else json.dumps(values).encode("utf-8"))
        with closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)) as link:
            link.request(method, path, body, sent)
            answer = link.getresponse()
            return answer.status, answer.headers, answer.read().decode("utf-8")

    def test_whole_flow(self):
        self.answers = [SCRIPT]
        status, _, text = self.ask("POST", "/api/requests", {"text": REQUEST})
        self.assertEqual(status, 200)
        number = json.loads(text)["id"]
        shown = self.wait(number)
        status, _, text = self.ask("POST", f"/api/requests/{number}/send",
                                   {"matches": "unsure", "preview": shown["preview_id"]})
        self.assertEqual((status, json.loads(text)["status"]), (200, "sent"))
        listed = json.loads(self.ask("GET", "/api/requests")[2])["requests"]
        self.assertEqual(listed[0]["flag"], "not sure it matches")

    def test_try_anyway_by_http(self):
        number = json.loads(self.ask("POST", "/api/requests", {"text": "Export every clip"})[2])["id"]
        status, _, text = self.ask("POST", f"/api/requests/{number}/anyway", {})
        self.assertEqual((status, json.loads(text)["status"]), (200, "question"))

    def test_page_in_both_languages(self):
        for language in ("fr", "en"):
            _, headers, page = self.ask("GET", f"/?lang={language}")
            self.assertIn(f'<html lang="{language}">', page)
            self.assertIn(PAGE[language]["notice"], page)
            _, _, page = self.ask("GET", "/", Cookie=headers["Set-Cookie"].split(";")[0])
            self.assertIn(f'<html lang="{language}">', page)

    def test_only_this_computer(self):
        port = self.server.server_port
        for host in ("example.com", f"example.com:{port}", "192.0.2.1", "", "127.0.0.1.example.com"):
            with self.subTest(host):
                self.assertEqual(self.ask("GET", "/api/requests", Host=host)[0], 403)
        self.assertEqual(self.ask("GET", "/api/requests", Host=f"localhost:{port}")[0], 200)
        for host in ("0.0.0.0", "192.0.2.1"):
            with self.subTest(host), self.assertRaises(ConfigError):
                local_address(host)

    def test_other_websites_are_refused(self):
        values = {"text": REQUEST}
        for headers, wanted in (({"Origin": "http://example.com"}, 403), ({"Origin": "null"}, 403),
                                ({"Type": "text/plain"}, 415)):
            self.assertEqual(self.ask("POST", "/api/requests", values, **headers)[0], wanted)
        self.assertEqual(self.app.listing(USER), [])

    def test_bad_requests(self):
        for body in (b"{", b"[]", b"\xff"):
            self.assertEqual(self.ask("POST", "/api/requests", body)[0], 400)
        for path in ("/api/requests/99", "/api/requests/99/send"):
            self.assertEqual(self.ask("GET" if path.endswith("99") else "POST", path)[0], 404)

    def test_nothing_runs_a_script(self):
        """Only a test on a copy exists, and it is the station module that runs it."""
        shown = self.ready()
        for action in ("run", "execute", "approve"):
            self.assertEqual(self.ask("POST", f"/api/requests/{shown['id']}/{action}", {})[0], 404)
        for place in ("inbox", "library"):
            for action in ("run", "execute"):
                self.assertEqual(self.ask("POST", f"/api/{place}/1/{action}", {})[0], 404)
        for module in (server, assistant_module, jobs_module, td, named_values):
            tree = ast.parse(inspect.getsource(module))
            called = {getattr(node.func, "id", getattr(node.func, "attr", ""))
                      for node in ast.walk(tree) if isinstance(node, ast.Call)}
            self.assertFalse(called & {"exec", "eval", "compile_script", "Popen", "scriptapp"})


class IdentityAndTextTest(unittest.TestCase):
    config = mock.Mock(language="fr")

    def test_language(self):
        for cookie, query, wanted in (("", "", "fr"), (f"{COOKIE}=en", "", "en"),
                                      (f"{COOKIE}=en", "lang=fr", "fr"), (f"{COOKIE}=xx", "", "fr"),
                                      ("bad;;=\x01", "lang=<b>", "fr")):
            self.assertEqual(
                current_user(self.config, {"Cookie": cookie}, query).language, wanted)

    def test_same_text_in_both_languages(self):
        def shape(value):
            if isinstance(value, dict):
                return {key: shape(item) for key, item in value.items()}
            return sorted(re.findall(r"\{\w+\}", value))
        self.assertEqual(shape(PAGE["fr"]), shape(PAGE["en"]))

    def test_the_page_uses_known_text(self):
        script = "\n".join(path.read_text(encoding="utf-8")
                           for path in sorted(server.WEB_DIR.glob("*.js")))
        used = set(re.findall(r"\bT\.(\w+)", script)) - {
            "max_text", "max_code", "max_name", "max_description", "station", "demo"}
        self.assertEqual(used - PAGE["en"].keys(), set())
        self.assertNotRegex(script, r"innerHTML|outerHTML|insertAdjacentHTML|document\.write")

    def test_the_page_behaviour(self):
        """No browser here: this only checks that the reviewed lines are still in the pages."""
        web = {path.name: path.read_text(encoding="utf-8") for path in server.WEB_DIR.glob("*.js")}
        self.assertIn('location.href = BASE + (role === "td" ? "/inbox" : "/");', web["common.js"])
        self.assertNotIn("location.reload", web["common.js"])
        for name in ("app.js", "review.js"):
            self.assertIn("alertBeside(control, error.message)", web[name])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_page_script_is_valid(self):
        for path in sorted(server.WEB_DIR.glob("*.js")):
            result = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
