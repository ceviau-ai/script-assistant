import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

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
            notes_dir=self.folder, resolve_docs_path=None, resolve_app_path=None,
            ollama_url="http://127.0.0.1:1", ollama_model="", ollama_search_model="",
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
        self.assertIn('<html lang="fr">', self.get(url + "/status"))
        self.assertIn('<html lang="en">', self.get(url + "/status?lang=en"))
        self.assertIn('<html lang="fr">', self.get(url + "/status?lang=xx"))

    def test_unknown_page(self):
        with self.assertRaises(HTTPError) as caught:
            urlopen(self.start(self.config()) + "/nope")
        self.assertEqual(caught.exception.code, 404)
        caught.exception.close()

    def test_values_are_escaped(self):
        page = self.get(self.start(self.config(ollama_model="<b>x</b>")) + "/status")
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", page)

    def test_status(self):
        docs = self.folder / "docs.md"
        self.assertEqual(self.docs_state(None), "unset")
        self.assertEqual(self.docs_state(docs), "missing")
        docs.write_text("x", encoding="utf-8")
        self.assertEqual(self.docs_state(docs), "ok")

    def docs_state(self, docs):
        return config_status(self.config(resolve_docs_path=docs), TEXT["en"])[0][1]

    def post(self, url, **headers):
        return urlopen(Request(url, data=b"", headers=headers))

    def test_index_button(self):
        docs = self.folder / "docs.md"
        docs.write_text("Widget\n  Spin(speed) --> Bool # Spins.\n", encoding="utf-8")
        url = self.start(self.config(resolve_docs_path=docs))
        self.assertIn(TEXT["en"]["index_missing"], self.get(url + "/status?lang=en"))
        with self.post(url + "/index?lang=en", Origin=url) as response:
            page = response.read().decode("utf-8")  # follows the redirect
        self.assertIn(TEXT["en"]["current"], page)
        self.assertIn("1 functions", page)

    def test_index_error_is_shown(self):
        with self.assertRaises(HTTPError) as caught:
            self.post(self.start(self.config()) + "/index")
        self.assertEqual(caught.exception.code, 500)
        self.assertIn("resolve_docs_path", caught.exception.read().decode("utf-8"))
        caught.exception.close()

    def test_other_websites_cannot_start_indexing(self):
        with self.assertRaises(HTTPError) as caught:
            self.post(self.start(self.config()) + "/index", Origin="http://example.com")
        self.assertEqual(caught.exception.code, 403)
        caught.exception.close()

    def test_same_text_in_both_languages(self):
        self.assertEqual(TEXT["fr"].keys(), TEXT["en"].keys())


if __name__ == "__main__":
    unittest.main()
