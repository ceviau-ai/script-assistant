"""What a shared server needs: a model that does not stay in memory, and a safe backup."""

import contextlib
import io
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from script_assistant import __main__ as command_line
from script_assistant import backup as backup_module
from script_assistant import jobs as jobs_module
from script_assistant import memory, ollama
from script_assistant.backup import UNFINISHED, BackupError, backup
from script_assistant.config import PROJECT_ROOT
from script_assistant.ollama import ModelError
from script_assistant.store import DATABASE_NAME
from tests import test_assistant
from tests.test_assistant import REQUEST, SCRIPT, USER
from tests.test_postflow import PostflowCase
from tests.test_roles import person

GB = 10 ** 9


class ModelMemoryTest(PostflowCase):
    SETTINGS = {"station": "none"}  # there, no preview unloads the model

    def setUp(self):
        self.events, self.loaded = [], []
        for target, name, value in (
                (jobs_module, "unload", lambda config: self.events.append("unload")),
                (memory, "total_memory", lambda: 8 * GB),
                (memory, "loaded_models", lambda config: self.loaded),
                (memory, "model_sizes", lambda config: {"m:latest": 2.5 * GB, "big:70b": 40 * GB}),
                (memory, "SETTLE", 0), (memory.room_for_model, "__defaults__", (0,))):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        super().setUp()

    def make(self, ask=None, preview=None):
        def answer(config, messages):
            self.events.append("model")
            found = self.answers.pop(0)
            if isinstance(found, Exception):
                raise found
            return test_assistant.reply(found)
        return super().make(ask or answer, preview)

    def finished(self, answers):
        user = person("robin")
        self.answers = list(answers)
        number = self.app.create(user, {"text": REQUEST})
        for _ in range(1000):
            if not self.app.show(user, number)["busy"] and not self.app.jobs.busy:
                return self.app.show(user, number)
            time.sleep(0.01)
        self.fail("still busy")

    def test_unloaded_after_each_script(self):
        self.finished([SCRIPT])
        self.assertEqual(self.events, ["model", "unload"])
        self.events.clear()
        self.finished(["x = 1\n"] * 3)  # refused: the model stays for its three attempts
        self.assertEqual(self.events, ["model"] * 3 + ["unload"])
        self.events.clear()
        self.finished([ModelError("model_slow")])
        self.assertEqual(self.events, ["model", "unload"])

    def test_not_started_without_memory(self):
        self.free = 40  # 3.2 GB free, and 3.75 are needed
        shown = self.finished([SCRIPT])
        self.assertEqual(shown["status"], "error")
        self.assertEqual(shown["error"], "Not enough free memory to start the model. Try again in "
                                         "a few minutes (3.2 GB < 3.8 GB)")
        self.assertNotIn("model", self.events)
        self.loaded = ["m:latest"]  # already in memory: it takes no more
        self.assertEqual(self.finished([SCRIPT])["status"], "no_preview")

    def test_when_it_is_not_known(self):
        self.free = None
        self.assertEqual(self.finished([SCRIPT])["status"], "no_preview")


class AloneTest(test_assistant.Case):
    def test_nothing_changes(self):
        """The model stays ready for the next request, and no memory is asked before it starts."""
        with mock.patch.object(jobs_module, "unload") as unload, \
                mock.patch.object(jobs_module, "room_for_model") as room:
            self.answers = ["x = 1\n"] * 3
            self.wait(self.app.create(USER, {"text": REQUEST}))
        unload.assert_not_called()
        room.assert_not_called()


class SizesTest(unittest.TestCase):
    def test_answers_of_ollama(self):
        for answer, wanted in (({"models": [{"name": "m:latest", "size": 5}]}, {"m:latest": 5}),
                               ({"models": []}, {}), ({"models": [{"name": "m"}]}, None), ([], None)):
            with mock.patch.object(ollama, "_send", return_value=answer):
                if wanted is None:
                    self.assertRaises(ModelError, ollama.model_sizes, None)
                else:
                    self.assertEqual(ollama.model_sizes(None), wanted)


class BackupTest(test_assistant.Case):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name)
        self.ready()

    def test_a_good_copy_while_the_tool_works(self):
        data = self.config.data_dir
        for name in ("postflow_secret", DATABASE_NAME + "-journal"):
            (data / name).write_text("not for a backup")
        before = (data / DATABASE_NAME).read_bytes()
        (data / (DATABASE_NAME + "-journal")).unlink()
        place, rows = backup(self.config, self.target)
        self.assertEqual((rows["requests"], rows["scripts"], rows["previews"]), (1, 1, 1))
        self.assertEqual(sorted(path.name for path in place.iterdir()),
                         ["api_index.json", DATABASE_NAME])
        self.assertEqual((data / DATABASE_NAME).read_bytes(), before)
        with closing(sqlite3.connect(place / DATABASE_NAME)) as copy:
            self.assertEqual(copy.execute("SELECT text FROM requests").fetchone()[0], REQUEST)
        self.ready()  # and the tool still works

    def test_an_older_database_is_not_changed(self):
        path = self.config.data_dir / DATABASE_NAME
        with closing(sqlite3.connect(path)) as database:
            database.execute("PRAGMA user_version = 3")
        place, _ = backup(self.config, self.target)
        for found in (path, place / DATABASE_NAME):
            with closing(sqlite3.connect(found)) as database:
                self.assertEqual(database.execute("PRAGMA user_version").fetchone()[0], 3)

    def test_refused(self):
        for target, why in ((self.target / "missing", "does not exist"),
                            (PROJECT_ROOT / "docs", "outside"), (self.config.data_dir, "outside")):
            with self.subTest(target), self.assertRaisesRegex(BackupError, why):
                backup(self.config, target)
        link = self.target / "link"
        link.symlink_to(self.config.data_dir)
        self.assertRaises(BackupError, backup, self.config, link)
        self.assertEqual([path.name for path in self.target.iterdir()], ["link"])

    def test_an_incomplete_copy_is_seen(self):
        real, calls = backup_module._counts, []

        def counts(database):
            calls.append(1)
            found = real(database)
            return {**found, "requests": 0} if len(calls) == 2 else found  # an empty copy
        with mock.patch.object(backup_module, "_counts", counts), \
                self.assertRaisesRegex(BackupError, "not complete"):
            backup(self.config, self.target)
        self.assertTrue(next(self.target.iterdir()).name.endswith(UNFINISHED))

    def test_a_damaged_database(self):
        path = self.config.data_dir / DATABASE_NAME
        path.write_bytes(b"not a database" * 100)
        with self.assertRaisesRegex(BackupError, "not complete"):
            backup(self.config, self.target)

    def test_command(self):
        for target, code in ((self.target, 0), (self.target / "missing", 1)):
            out, result = io.StringIO(), 0
            with mock.patch("sys.argv", ["x", "backup", str(target)]), \
                    mock.patch.object(command_line, "load_config", return_value=self.config), \
                    contextlib.redirect_stdout(out):
                try:
                    command_line.main()
                except SystemExit as error:
                    result = 1
                    self.assertIn("BACKUP FAILED", str(error))
            self.assertEqual(result, code)
            self.assertEqual("1 requests" in out.getvalue(), code == 0)


if __name__ == "__main__":
    unittest.main()
