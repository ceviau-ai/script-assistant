import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from script_assistant.config import Config
from script_assistant.i18n import TEXT
from script_assistant.server import config_status, create_server


class ServerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def config(self, **changes):
        values = dict(
            host="127.0.0.1", port=0, language="fr", data_dir=self.folder,
            notes_dir=self.folder, resolve_docs_path=None,
            ollama_url="http://127.0.0.1:1", ollama_model="",
        )
        return Config(**{**values, **changes})

    def start(self, config):
        server = create_server(config)  # port 0: the system picks a free port
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}"

    def get(self, url):
        with urlopen(url) as response:
            return response.read().decode("utf-8")

    def test_languages(self):
        url = self.start(self.config())
        self.assertIn('<html lang="fr">', self.get(url + "/"))
        self.assertIn('<html lang="en">', self.get(url + "/?lang=en"))
        self.assertIn('<html lang="fr">', self.get(url + "/?lang=xx"))

    def test_unknown_page(self):
        with self.assertRaises(HTTPError) as caught:
            urlopen(self.start(self.config()) + "/nope")
        self.assertEqual(caught.exception.code, 404)
        caught.exception.close()

    def test_values_are_escaped(self):
        page = self.get(self.start(self.config(ollama_model="<b>x</b>")))
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", page)

    def test_status(self):
        docs = self.folder / "docs.md"
        self.assertEqual(config_status(self.config())[0][1], "unset")
        self.assertEqual(config_status(self.config(resolve_docs_path=docs))[0][1], "missing")
        docs.write_text("x", encoding="utf-8")
        self.assertEqual(config_status(self.config(resolve_docs_path=docs))[0][1], "ok")

    def test_same_text_in_both_languages(self):
        self.assertEqual(TEXT["fr"].keys(), TEXT["en"].keys())


if __name__ == "__main__":
    unittest.main()
