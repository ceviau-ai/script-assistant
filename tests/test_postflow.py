"""Postflow mode: the signed requests, with a fake postflow."""

import contextlib
import io
import json
import os
import re
import stat
import tempfile
import time
import unittest
from contextlib import closing
from dataclasses import replace
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock

from script_assistant import postflow
from script_assistant.config import PROJECT_ROOT, ConfigError
from script_assistant.identity import ASSISTANT, ROLE_COOKIE, TD, signed_user
from script_assistant.postflow import WINDOW, BadSignature, Gate, make_secret, read_secret, sign
from script_assistant.server import SIGNED_PAGES, SIGNED_SCRIPTS, WEB_DIR, create_server
from tests import test_td
from tests.fake_postflow import PEOPLE, SECRET, FakePostflow, headers_for
from tests.test_td import serve

DOCUMENT = PROJECT_ROOT / "docs" / "POSTFLOW.md"


class PostflowCase(test_td.TdCase):
    """The tool in postflow mode, behind the fake postflow."""
    SETTINGS = {}

    def make(self, ask=None, preview=None):
        secret = self.config.data_dir / "postflow_secret"
        if not secret.exists():
            secret.write_text(SECRET.hex() + "\n", encoding="ascii")
            secret.chmod(0o600)
        self.config = replace(self.config, login="postflow", postflow_secret_path=secret,
                              base_address="/script", **self.SETTINGS)
        return super().make(ask, preview)

    def setUp(self):
        super().setUp()
        quiet = contextlib.redirect_stderr(io.StringIO())
        self.errors = quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        serve(self)
        self.web = FakePostflow(self.server.server_port, "/script")
        self.addCleanup(self.web.close)

    def direct(self, method, path, body=b"", headers=None):
        """Without postflow: what another program on the server could send."""
        with closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)) as link:
            link.request(method, path, body, headers or {})
            answer = link.getresponse()
            return answer.status, answer.headers, answer.read().decode("utf-8")


class SignatureTest(PostflowCase):
    PATH = "/script/api/problems"

    def refused(self, headers, why, method="GET", path=PATH, body=b""):
        status, _, text = self.direct(method, path, body, headers)
        self.assertEqual((status, json.loads(text)["error"]),
                         (401, "This address can only be opened from postflow."))
        self.assertIn(why, self.errors.getvalue().splitlines()[-1])
        self.assertNotIn(SECRET.hex(), self.errors.getvalue())
        self.assertNotRegex(self.errors.getvalue(), r"[0-9a-f]{64}")  # nor a signature

    def test_a_signed_request_works_once(self):
        headers = headers_for("robin", "GET", self.PATH)
        self.assertEqual(self.direct("GET", self.PATH, headers=headers)[0], 200)
        self.refused(headers, "sent twice")

    def test_without_postflow_nothing_opens(self):
        for path in ("/", "/inbox", "/library", "/status", "/style.css", "/api/requests",
                     "/nothing"):
            with self.subTest(path):
                self.refused({}, "missing", path=path)
        self.refused({"Cookie": f"{ROLE_COOKIE}=td"}, "missing")
        for path in ("/api/role", "/index", "/api/requests"):
            self.refused({}, "missing", "POST", path, b"{}")

    def test_wrong_signature(self):
        good = headers_for("robin", "GET", self.PATH)
        self.refused({**good, "X-Postflow-Signature": "0" * 64}, "wrong signature")
        self.refused(headers_for("robin", "GET", self.PATH, secret=b"x" * 32), "wrong signature")
        # Each value is signed: changing one is enough.
        for name, value in (("User", "15"), ("Name", "Noa%20Willow"), ("Role", "boss"),
                            ("Lang", "fr"), ("Local", "0"), ("Nonce", "0" * 32),
                            ("Time", str(int(time.time()) - 1))):
            with self.subTest(name):
                self.refused({**good, f"X-Postflow-{name}": value}, "wrong signature")
        self.refused(headers_for("robin", "GET", self.PATH), "wrong signature",
                     path="/script/api/inbox")
        self.refused(headers_for("robin", "GET", self.PATH), "wrong signature",
                     path=self.PATH + "?a=1")
        path, body = "/script/api/requests", b'{"text": "one"}'
        self.refused(headers_for("robin", "POST", path, body), "wrong signature", "POST", path,
                     b'{"text": "two"}')
        self.refused(headers_for("robin", "GET", path), "wrong signature", "POST", path)

    def test_wrong_forms(self):
        good = headers_for("robin", "GET", self.PATH)
        for name, value in (("User", "0"), ("User", "-1"), ("User", "١"), ("Role", "owner"),
                            ("Role", "TD"), ("Lang", "de"), ("Local", "yes"), ("Time", "now"),
                            ("Nonce", "short"), ("Signature", "x")):
            with self.subTest(name=name, value=value):
                self.refused({**good, f"X-Postflow-{name}": value.encode("utf-8")}, "right form")
        for name in good:
            with self.subTest(missing=name):
                self.refused({key: value for key, value in good.items() if key != name}, "missing")
        self.refused({**good, "X-Postflow-Admin": "1"}, "unknown")

    def test_a_header_sent_twice(self):
        good = headers_for("robin", "GET", self.PATH)
        with closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)) as link:
            link.putrequest("GET", self.PATH)
            for name, value in [("X-Postflow-Role", "td"), *good.items()]:
                link.putheader(name, value)
            link.endheaders()
            self.assertEqual(link.getresponse().status, 401)

    def test_old_request(self):
        now = int(time.time())
        for moment in (now - WINDOW - 5, now + WINDOW + 5):
            self.refused(headers_for("robin", "GET", self.PATH, moment=moment), "too old")

    def test_nonces_are_forgotten_only_when_too_old(self):
        moment = [1000.0]
        gate = Gate(SECRET, clock=lambda: moment[0])
        def check(headers):
            message = mock.MagicMock(wraps=headers)
            message.keys.side_effect = headers.keys
            message.__getitem__.side_effect = headers.__getitem__
            return gate.check("GET", "/", b"", message)
        first = headers_for("robin", "GET", "/", moment=1000)
        check(first)
        for later in (1001, 1000 + WINDOW, 1001 + WINDOW, 5000):
            moment[0] = later
            with self.subTest(later), self.assertRaises(BadSignature):
                check(first)
        check(headers_for("robin", "GET", "/", moment=5000))
        self.assertEqual(len(gate.used), 1)  # the memory does not grow
        # Signed before this program started: it could already have been used.
        moment[0] = 5001
        gate = Gate(SECRET, clock=lambda: moment[0])
        with self.assertRaises(BadSignature):
            check(headers_for("robin", "GET", "/", moment=5000))

    def test_too_large_or_strange_bodies(self):
        for headers, wanted in (({"Content-Length": "99999999"}, 413),
                                ({"Content-Length": "-1"}, 400),
                                ({"Transfer-Encoding": "chunked"}, 400)):
            with self.subTest(headers), closing(
                    HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)) as link:
                link.putrequest("POST", "/api/requests")
                for name, value in headers.items():
                    link.putheader(name, value)
                link.endheaders()
                self.assertEqual(link.getresponse().status, wanted)


class ThroughPostflowTest(PostflowCase):
    def test_who_it_is(self):
        self.answers = ["x = 1\n"] * 3
        status, _, text = self.web.ask("jules", "POST", "/api/requests",
                                       {"text": "Renommer la piste vidéo 2"})
        self.assertEqual(status, 200, text)
        row = self.app.store.get(json.loads(text)["id"])
        self.assertEqual((row["user_id"], row["user_name"], row["text"]),
                         ("postflow-12", "Jules Hazel", "Renommer la piste vidéo 2"))
        self.assertIn('class="sa_tool" lang="fr"', self.web.ask("jules", "GET", "/")[2])

    def test_the_browser_cannot_choose(self):
        """Its headers, cookies and addresses change nothing."""
        forged = headers_for("noa", "GET", "/script/api/inbox")
        self.assertEqual(self.web.ask("robin", "GET", "/api/inbox", **forged)[0], 403)
        status, headers, page = self.web.ask("robin", "GET", "/?lang=fr", **{
            "X-Postflow-Role": "td", "X-Postflow-Lang": "fr", "X-Postflow-Admin": "1"})
        self.assertEqual(status, 200)
        self.assertIn('class="sa_tool" lang="en"', page)
        self.assertIsNone(headers["Set-Cookie"])
        sent = self.web.seen[-1]
        self.assertEqual((sent["X-Postflow-Role"], sent["X-Postflow-User"]), ("assistant", "11"))
        self.assertNotIn("Cookie", sent)
        cookie = f"{ROLE_COOKIE}=td; script_assistant_language=fr"
        path = "/script/"
        page = self.direct("GET", path, headers={
            **headers_for("robin", "GET", path), "Cookie": cookie})
        self.assertIn('class="sa_tool" lang="en"', page[2])
        self.assertIsNone(page[1]["Set-Cookie"])

    def test_the_role_switch_does_not_exist(self):
        self.assertEqual(self.web.ask("robin", "POST", "/api/role", {"role": "td"})[0], 404)

    def test_every_address_starts_the_same(self):
        for who, path in (("robin", "/"), ("noa", "/inbox"), ("noa", "/library"),
                          ("noa", "/status")):
            status, _, page = self.web.ask(who, "GET", path)
            self.assertEqual(status, 200)
            found = re.findall(r'(?:href|src|action)="([^"]*)"', page)
            self.assertGreaterEqual(len(found), 2)
            for address in found:
                with self.subTest(page=path, address=address):
                    self.assertTrue(address.startswith("/script/"))
                    if "?" not in address:
                        self.assertIn(self.web.ask(who, "GET", address[len("/script"):])[0],
                                      (200, 303))
        for path in ("/script", "/scripts/", "/", "/api/problems", "/other"):
            status, headers, _ = self.direct("GET", path, headers=headers_for("robin", "GET", path))
            self.assertEqual((status, headers["Location"]),
                             (303, "/script/") if path == "/script" else (404, None), path)

    def test_the_pages_write_no_other_address(self):
        """call() adds the start: a fetch or a link that does not use it would leave the tool."""
        for path in WEB_DIR.glob("*.js"):
            if path.name == "postflow.js":  # its addresses are those of postflow
                continue
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("fetch("), 1 if path.name == "common.js" else 0)
            for line in re.findall(r"location\.href = .*|href: .*", text):
                self.assertRegex(line, r"BASE|link\.href", path.name)

    def test_only_the_content_of_the_page(self):
        """Postflow has the header, the menu, the language and the colours: nothing of it is here."""
        for who, path in (("robin", "/"), ("jules", "/"), ("noa", "/inbox"), ("noa", "/library"),
                          ("noa", "/status")):
            page = self.web.ask(who, "GET", path)[2]
            with self.subTest(who=who, path=path):
                for part in ("<html", "<head", "<body", "<main", "<nav", "<form", "<iframe", "data-theme",
                             "data-lang=", "style.css", "Back to postflow"):
                    self.assertNotIn(part, page.replace("&quot;", '"').split("data-labels")[0]
                                     + page.split("data-base")[1])
                names = re.findall(r'(?:class|id)="([^"]*)"', page)
                self.assertGreater(len(names), 3)
                for name in " ".join(names).split():  # nothing can clash with postflow
                    self.assertRegex(name, "^sa_")
                self.assertEqual(page.count("<script"), 1)

    def test_one_script_for_each_page(self):
        """A module: its names stay inside it. It has the same files as the tool alone."""
        for path, name in SIGNED_SCRIPTS.items():
            status, headers, text = self.web.ask("alex", "GET", name)
            self.assertEqual((status, headers["Content-Type"]), (200, "text/javascript; charset=utf-8"))
            self.assertIn(f'<script type="module" src="/script{name}"></script>',
                          self.web.ask("alex", "GET", path)[2])
            for file in ("postflow.js", *SIGNED_PAGES[path]):
                self.assertIn((WEB_DIR / file).read_text(encoding="utf-8"), text)
        for name in ("/app.js", "/style.css", "/postflow.js", "/postflow.html"):
            self.assertEqual(self.web.ask("alex", "GET", name)[0], 404, name)

    def test_the_styles_stay_in_this_part(self):
        text = re.sub(r"/\*.*?\*/|@keyframes.*?\n", "", (WEB_DIR / "postflow.css").read_text(
            encoding="utf-8"), flags=re.S)
        rules = [rule.strip() for rule in re.findall(r"([^{}]+)\{", text)]
        self.assertGreater(len(rules), 60)
        for rule in rules:
            for one in re.sub(r"\([^()]*\)", "", rule).split(","):
                if not rule.startswith("@"):
                    self.assertRegex(one.strip(), r"^[.#]sa_", rule)
        self.assertNotRegex(text, r"#(?!sa_|fff;)[0-9a-f]{3,6}\b")  # the colours are those of postflow

    def test_the_configuration_link(self):
        """It is not in the menu of postflow."""
        link = 'href="/script/status"'
        for who, path, there in (("noa", "/inbox", 1), ("noa", "/library", 1), ("alex", "/", 1),
                                 ("robin", "/", 0), ("noa", "/status", 0)):
            self.assertEqual(self.web.ask(who, "GET", path)[2].count(link), there, (who, path))

    def test_the_index_button_answers_in_json(self):
        status, _, text = self.web.ask("noa", "POST", "/index", {})
        self.assertEqual(status, 500)
        self.assertIn("resolve_docs_path", json.loads(text)["error"])

    def test_other_websites(self):
        self.assertEqual(self.web.ask("robin", "POST", "/api/requests", {"text": "x"},
                                      Origin="http://example.com")[0], 403)
        self.assertEqual(self.app.store.list("postflow-11"), [])

    def test_roles_and_names(self):
        for who, (number, name, role, language) in PEOPLE.items():
            user = signed_user({"User": str(number), "Name": name, "Role": role, "Lang": language,
                        "Local": "1"})
            self.assertEqual((user.id, user.name, user.language),
                             (f"postflow-{number}", name, language))
            self.assertEqual(user.role, TD if role in ("td", "boss") else ASSISTANT)


class SecretTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "new" / "postflow_secret"

    def test_made_once_for_this_account_only(self):
        make_secret(self.path)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        first = read_secret(self.path)
        self.assertEqual(len(first), 32)
        with self.assertRaisesRegex(ConfigError, "already exists"):
            make_secret(self.path)
        self.assertEqual(read_secret(self.path), first)

    def test_refused(self):
        with self.assertRaisesRegex(ConfigError, "cannot be read"):
            read_secret(self.path)
        make_secret(self.path)
        for mode in (0o644, 0o640, 0o602):
            self.path.chmod(mode)
            with self.subTest(mode), self.assertRaisesRegex(ConfigError, "Another account"):
                read_secret(self.path)
        self.path.chmod(0o600)
        for text in ("", "abc", "0" * 63, "0" * 65, "G" * 64, "0" * 64 + "\n\n"):
            self.path.write_text(text, encoding="ascii")
            with self.subTest(text), self.assertRaisesRegex(ConfigError, "64 hexadecimal"):
                read_secret(self.path)

    def test_the_server_does_not_start_without_it(self):
        config = mock.Mock(postflow=True, postflow_secret_path=self.path)
        with self.assertRaises(ConfigError):
            create_server(config)


class DocumentTest(unittest.TestCase):
    """The example of docs/POSTFLOW.md is what the other program is written from."""

    def test_the_example(self):
        text = DOCUMENT.read_text(encoding="utf-8")
        example = text[text.index("## Complete example"):]
        blocks = re.findall(r"```(\w+)\n(.*?)\n```", example, re.S)
        found = {name: [block for kind, block in blocks if kind == name]
                 for name in ("text", "http", "json")}
        secret, lines = bytes.fromhex(found["text"][0]), found["text"][1]
        first, *headers = found["http"][0].split("\n\n")[0].splitlines()
        body = found["http"][0].split("\n\n")[1].encode("utf-8")
        method, path, _ = first.split(" ")
        values = {name.replace("X-Postflow-", ""): value for name, value in (
            line.split(": ", 1) for line in headers) if name.startswith("X-Postflow-")}
        self.assertEqual(len(lines.splitlines()), 11)
        self.assertEqual(sign(secret, method, path, body, values), values["Signature"])
        import hashlib
        import hmac
        self.assertEqual(hmac.new(secret, lines.encode("utf-8"), hashlib.sha256).hexdigest(),
                         values["Signature"])
        self.assertIn(f"Content-Length: {len(body)}", headers)
        moment = int(values["Time"])
        message = mock.MagicMock()
        full = {f"X-Postflow-{name}": value for name, value in values.items()}
        message.keys.side_effect = full.keys
        message.__getitem__.side_effect = full.__getitem__
        self.assertEqual(Gate(secret, clock=lambda: moment).check(method, path, body, message)["Name"],
                         "Robin Maple")

    def test_every_header_is_explained(self):
        text = DOCUMENT.read_text(encoding="utf-8")
        for name in postflow.HEADERS:
            self.assertIn(f"`{name}`", text)
        self.assertIn(f"{WINDOW} seconds", text)


if __name__ == "__main__":
    unittest.main()
