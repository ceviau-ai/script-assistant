"""The model is replaced by fixed answers here: no test needs Ollama."""

import contextlib
import io
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from script_assistant import __main__ as command_line
from script_assistant import ollama
from script_assistant.api_index import build_index, load_index
from script_assistant.checker import check_script
from script_assistant.clip_question import clip_places
from script_assistant.config import Config, ConfigError, load_config
from script_assistant.meaning_search import find_functions
from script_assistant.ollama import ModelError, Reply
from script_assistant.style_limits import STYLE_LIMITS
from script_assistant.writer import (
    ACCEPTED, EXAMPLE_PATH, MAX_ATTEMPTS, QUESTION, REFUSED, always_refused, choose_functions,
    find_script, make_prompt, write_script,
)
from tests.test_checker import PYI, README

GOOD = (Path(__file__).parent / "scripts" / "good" / "add_marker.py").read_text(encoding="utf-8")
BAD = GOOD.replace("AddMarker", "PlaceMarker")
REQUEST = "Add a marker to the current timeline"


def answer(script, complete=True):
    return Reply(f"```python\n{script}```", complete)


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = build_index(README, PYI, "1.0")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.config = Config(
            host="127.0.0.1", port=1, language="en", data_dir=self.folder,
            notes_dir=self.folder, resolve_docs_path=None, resolve_app_path=None,
            ollama_url="http://127.0.0.1:1", ollama_model="test-model",
            ollama_search_model="",
        )


class LoopTest(Case):
    def write(self, *replies, request=REQUEST, clip=None):
        self.sent = []
        replies = iter(replies)

        def ask(config, messages):
            self.sent.append(messages)
            return next(replies)

        return write_script(self.config, self.index, request, clip, ask)

    def test_accepted_at_once(self):
        result = self.write(answer(GOOD))
        self.assertEqual((result.status, result.script), (ACCEPTED, GOOD))
        self.assertEqual(len(result.attempts), 1)

    def test_refusals_are_sent_back(self):
        result = self.write(answer(BAD), answer(GOOD))
        self.assertEqual((result.status, result.script), (ACCEPTED, GOOD))
        self.assertEqual(len(result.attempts), 2)
        self.assertEqual(self.sent[1][:2], self.sent[0])
        self.assertIn(BAD, self.sent[1][2]["content"])
        for refusal in check_script(BAD, self.index):
            self.assertIn(refusal.reason["en"], self.sent[1][3]["content"])
            self.assertIn(refusal.fix["en"], self.sent[1][3]["content"])

    def test_three_attempts_at_most_and_no_script(self):
        result = self.write(*[answer(BAD)] * (MAX_ATTEMPTS + 1))
        self.assertEqual((result.status, result.script), (REFUSED, ""))
        self.assertEqual((len(result.attempts), len(self.sent)), (3, 3))

    def test_answers_without_one_whole_script(self):
        for reply in (Reply("I cannot do this.", True), Reply("", True),
                      Reply(answer(GOOD).text * 2, True), answer(GOOD, complete=False)):
            with self.subTest(reply):
                self.assertEqual(self.write(*[reply] * 3).status, REFUSED)

    def test_question_comes_before_the_model(self):
        request = "Rename every clip"
        self.assertEqual(self.write(request=request).status, QUESTION)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.write(answer(GOOD), request=request, clip="bin").status, ACCEPTED)
        self.assertIn("MediaPoolItem", self.sent[0][1]["content"].split("\n\n")[-2])

    def test_find_script(self):
        self.assertEqual(find_script("Here:\n```py\na = 1\n```\nDone"), "a = 1\n")
        for text in ("a = 1", "```python\na = 1", "```\n\n```"):
            self.assertEqual(find_script(text), "", text)


class PromptTest(Case):
    def prompt(self, request=REQUEST, places=frozenset()):
        return "\n".join(m["content"] for m in make_prompt(
            self.config, self.index, request, places)[0])

    def choose(self, request, places=frozenset()):
        found, _ = find_functions(self.config, self.index, request)
        return choose_functions(self.index, request, found, places)

    def test_contents(self):
        (self.folder / "markers.md").write_text("# Marker note\nUse frames.", encoding="utf-8")
        (self.folder / "audio.md").write_text("# Loudness\nOther topic.", encoding="utf-8")
        (self.folder / "TEMPLATE.md").write_text("# Marker template", encoding="utf-8")
        prompt = self.prompt()
        self.assertIn("AddMarker(frameId: int", prompt)
        self.assertIn(EXAMPLE_PATH.read_text(encoding="utf-8"), prompt)
        for limit, _ in STYLE_LIMITS:
            self.assertIn(limit, prompt)
        self.assertIn("Marker note", prompt)
        self.assertNotIn("Loudness", prompt)
        self.assertNotIn("template", prompt)

    def test_only_usable_current_functions(self):
        for request in ("SetSetting on the timeline", "get items in track of the timeline",
                        "append to timeline from the bin", "export the timeline", "start rendering",
                        "import a render preset"):
            for function in self.choose(request):
                self.assertEqual(function["status"], "current")
                self.assertFalse(always_refused(function, self.index["types"]))
        prompt = self.prompt("append to timeline")
        self.assertIn("AppendToTimeline(clipInfos", prompt)
        self.assertNotIn("AppendToTimeline([clips])", prompt)

    def test_objects_can_be_reached(self):
        names = {(f["object"], f["name"]) for f in self.choose(
            "set the clip color", {"timeline"})}
        self.assertLessEqual({("Timeline", "GetItemListInTrack"), ("Project", "GetCurrentTimeline"),
                              ("Resolve", "GetCurrentProject")}, names)


class RulesGivenToTheModelTest(Case):
    """The model and the checker must agree."""

    def indexes(self):
        yield self.index
        try:
            installed = load_index(load_config())
        except ConfigError:
            installed = None
        if installed:
            yield installed

    def test_example_passes(self):
        installed = list(self.indexes())[1:]
        if not installed:
            self.skipTest("no API index on this machine")
        source = EXAMPLE_PATH.read_text(encoding="utf-8")
        self.assertEqual(check_script(source, installed[0]), [])

    def test_every_limit_is_enforced(self):
        for index in self.indexes():
            for limit, script in STYLE_LIMITS:
                with self.subTest(limit):
                    self.assertTrue(check_script(script, index))


class ClipTest(unittest.TestCase):
    def test_places(self):
        for request, expected in (
            ("Rename the current timeline", set()),
            ("Rename every clip", None),
            ("Renomme chaque clip du projet", None),
            ("Mute the clips on track 2", {"timeline"}),
            ("Colore les clips de la piste vidéo 1", {"timeline"}),
            ("Color the timeline clips", {"timeline"}),
            ("Dans le bin courant, renomme les clips", {"bin"}),
            ("Renomme les clips du chutier", {"bin"}),
            ("Append the clips in the current bin to the timeline", {"bin"}),
            ("Ajoute les clips à la timeline", None),
            ("Add the clips to the timeline", None),
            ("Mets les clips du bin sur la timeline", {"bin"}),
            ("Name the timeline clips like the clips in the bin", {"bin", "timeline"}),
            ("Open the bin, open the timeline, then flag every clip", None),
        ):
            with self.subTest(request):
                self.assertEqual(clip_places(request), expected)


class OllamaTest(Case):
    def serve(self, status, body):
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append((self.path, json.loads(
                    self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.config = Config(**{**self.config.__dict__,
                                "ollama_url": f"http://127.0.0.1:{server.server_port}"})
        return received

    def error(self):
        with self.assertRaises(ModelError) as caught:
            ollama.chat(self.config, [])
        return caught.exception.key

    def test_answer(self):
        for reason, complete in (("stop", True), ("length", False)):
            received = self.serve(200, json.dumps(
                {"message": {"content": "hi"}, "done_reason": reason}).encode())
            self.assertEqual(ollama.chat(self.config, []), Reply("hi", complete))
            path, body = received[0]
            self.assertEqual((path, body["model"]), ("/api/chat", "test-model"))

    def test_errors(self):
        self.assertEqual(self.error(), "model_unreachable")
        for status, body, key in ((404, b"{}", "model_missing"), (500, b"{}", "model_failed"),
                                  (200, b"nonsense", "model_failed"), (200, b"[]", "model_failed")):
            with self.subTest(status=status, body=body):
                self.serve(status, body)
                self.assertEqual(self.error(), key)


class UnloadTest(Case):
    """Ollama keeps a model for minutes, or for ever: only an explicit order frees the memory."""

    def unload(self, loaded, stays=False, **config):
        self.config = Config(**{**self.config.__dict__, **config})
        loaded, sent = list(loaded), []

        def send(config, method, path, values, timeout):
            if path == "/api/ps":
                return {"models": [{"name": name} for name in loaded]}
            sent.append((path, values["model"], values["keep_alive"]))
            if not stays:
                loaded.remove(values["model"])
            return {}
        with mock.patch.object(ollama, "_send", send):
            ollama.unload(self.config, wait=0.3)
        return sent, loaded

    def test_only_the_models_of_the_tool(self):
        sent, left = self.unload(["writer:4b", "search:latest", "other:7b"],
                                 ollama_model="writer:4b", ollama_search_model="search")
        self.assertEqual(sent, [("/api/generate", "search:latest", 0),
                                ("/api/generate", "writer:4b", 0)])
        self.assertEqual(left, ["other:7b"])

    def test_nothing_to_unload(self):
        self.assertEqual(self.unload([], ollama_model="writer:4b")[0], [])  # and loads nothing

    def test_a_model_that_stays(self):
        with self.assertRaises(ModelError):
            self.unload(["writer:4b"], stays=True, ollama_model="writer:4b")


class CommandTest(Case):
    def run_write(self, *replies, request=REQUEST):
        """Return (standard output, error output, exit code)."""
        out, err, code = io.StringIO(), io.StringIO(), 0
        with mock.patch.object(command_line, "load_index", return_value=self.index), \
                mock.patch.object(command_line, "index_state", return_value="current"), \
                mock.patch.object(command_line, "write_script", self.with_fake(replies)), \
                mock.patch("sys.stdin", io.StringIO()), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                command_line.run_write(self.config, request)
            except SystemExit as stop:
                code = stop.code
        return out.getvalue(), err.getvalue(), code

    def with_fake(self, replies):
        left = iter(replies)
        return lambda config, index, request, clip=None: write_script(
            config, index, request, clip, lambda *_: next(left))

    def test_accepted(self):
        out, err, code = self.run_write(answer(GOOD))
        self.assertEqual((out.strip(), code), (GOOD.strip(), 0))
        self.assertIn("ACCEPTED", err)

    def test_refused_script_is_never_shown(self):
        out, err, code = self.run_write(*[answer(BAD)] * 3)
        self.assertEqual((out, code), ("", 1))
        self.assertIn("FAILED", err)
        self.assertNotIn("import sys", err)

    def test_question(self):
        out, err, code = self.run_write(request="Rename every clip")
        self.assertEqual((out, code), ("", 2))
        self.assertIn("timeline", err)


if __name__ == "__main__":
    unittest.main()
