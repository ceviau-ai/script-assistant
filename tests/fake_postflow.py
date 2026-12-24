"""A small fake postflow: it has the login, and does what docs/POSTFLOW.md asks of postflow.

It has its own copy of the signature, written from the document, so that a mistake in
script_assistant/postflow.py cannot hide here. All names are made up.
"""

import hashlib
import hmac
import json
import secrets
import threading
import time
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, urlsplit

SECRET = bytes(range(32))
PEOPLE = {  # login: (id, name, role, language)
    "robin": (11, "Robin Maple", "assistant", "en"),
    "jules": (12, "Jules Hazel", "assistant", "fr"),
    "sasha": (13, "Sasha Birch", "lead", "en"),
    "camille": (14, "Camille Cedar", "coordinator", "en"),
    "noa": (15, "Noa Willow", "td", "en"),
    "simone": (16, "Simone Laurel", "td", "en"),
    "alex": (17, "Alex Aspen", "boss", "en"),
    "charlie": (18, "Charlie Linden", "reception", "en"),
    "dominique": (19, "Dominique Élm", "freelance", "fr"),
}
KEPT = ("Content-Type", "Content-Length", "Content-Security-Policy", "X-Content-Type-Options",
        "Referrer-Policy", "Cache-Control", "Location")


def headers_for(who, method, path, body=b"", local=1, moment=None, nonce=None, secret=SECRET):
    """What postflow adds, for one request."""
    number, name, role, language = PEOPLE[who]
    values = [str(number), quote(name, safe=""), role, language, str(local),
              str(int(time.time() if moment is None else moment)), nonce or secrets.token_hex(16)]
    lines = ["v1", method, path, hashlib.sha256(body).hexdigest(), *values]
    names = ("User", "Name", "Role", "Lang", "Local", "Time", "Nonce")
    return {**{f"X-Postflow-{key}": value for key, value in zip(names, values)},
            "X-Postflow-Signature": hmac.new(secret, "\n".join(lines).encode("utf-8"),
                                             hashlib.sha256).hexdigest()}


class FakePostflow:
    """A web server in front of the tool. The cookie "session" is the login of the person."""

    def __init__(self, port, base=""):
        fake = self
        self.local, self.base, self.seen = 1, base, []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.forward(b"")

            def do_POST(self):
                self.forward(self.rfile.read(int(self.headers.get("Content-Length", 0))))

            def forward(self, body):
                who = self.headers.get("Cookie", "").replace("session=", "")
                if who not in PEOPLE or not self.path.startswith(fake.base):
                    return self.answer(401, {}, b'{"error": "err_session"}')
                if self.command == "POST":
                    origin = self.headers.get("Origin")
                    if origin and urlsplit(origin).netloc != self.headers.get("Host"):
                        return self.answer(403, {}, b'{"error": "err_origin"}')
                # Nothing that the browser sent goes on, except the type of the body.
                sent = {"Host": f"127.0.0.1:{port}", "Content-Length": str(len(body)),
                        **headers_for(who, self.command, self.path, body, fake.local)}
                if self.headers.get("Content-Type"):
                    sent["Content-Type"] = self.headers["Content-Type"]
                fake.seen.append(sent)
                link = HTTPConnection("127.0.0.1", port, timeout=20)
                try:
                    link.request(self.command, self.path, body, sent)
                    found = link.getresponse()
                    self.answer(found.status, {name: found.headers[name] for name in KEPT
                                               if found.headers[name]}, found.read())
                finally:
                    link.close()

            def answer(self, status, headers, body):
                self.send_response(status)
                for name, value in {**headers, "Content-Length": str(len(body))}.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def ask(self, who, method, path, values=None, **headers):
        """What a browser does. Return (status, headers, text)."""
        body = b"" if values is None else json.dumps(values).encode("utf-8")
        link = HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            link.request(method, self.base + path, body, {
                "Cookie": f"session={who}", "Content-Type": "application/json", **headers})
            answer = link.getresponse()
            return answer.status, answer.headers, answer.read().decode("utf-8")
        finally:
            link.close()
