"""Local web server. It only answers this computer.

Pages:  /  the assistant page      /inbox  the TD inbox      /library  the approved scripts
        /status  the configuration
Data:   /api/...  JSON, only for these pages. Who can do what is checked in td.py, assistant.py,
        approved.py..., by the functions that do the work, and never by the page.
"""

import json
import re
import socket
import sys
import traceback
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from pathlib import Path
from string import Template
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from .api_docs import DocsError
from .api_index import create_index, index_state, load_index
from .assistant import Assistant
from .config import DEMO, LOCAL, ConfigError
from .i18n import TEXT
from .identity import (
    ASSISTANT, TD, current_user, remember_language, remember_role, require_td, signed_user,
)
from .page_text import PAGE
from .postflow import BadSignature, Gate, read_secret
from .refusal import MAX_TEXT, Refusal
from .station import why_not
from .td import MAX_CODE, MAX_DESCRIPTION, MAX_NAME

WEB_DIR = Path(__file__).resolve().parent / "web"
FILES = {"/common.js": "text/javascript", "/app.js": "text/javascript",
         "/review.js": "text/javascript", "/inbox.js": "text/javascript",
         "/library.js": "text/javascript", "/real.js": "text/javascript", "/tests.js": "text/javascript", "/style.css": "text/css"}
PAGES = {  # and their scripts
    "/": ("common.js", "tests.js", "app.js"),
    "/inbox": ("common.js", "tests.js", "review.js", "inbox.js"),
    "/library": ("common.js", "tests.js", "real.js", "review.js", "library.js"),
}
SIGNED_PAGES = {**PAGES, "/": ("common.js", "tests.js", "real.js", "approved.js", "app.js"),
                "/status": ()}  # with postflow: each page has one script, made of these files
SIGNED_SCRIPTS = {path: f"/postflow{'/requests' if path == '/' else path}.js" for path in SIGNED_PAGES}
SIGNED_FILES = {"/postflow.css": "text/css"}
MAX_BODY = 64 * 1024  # bytes
# The page loads nothing from elsewhere, and no other page can show it in a frame.
SECURITY = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                               "connect-src 'self'; form-action 'self'; base-uri 'none'; "
                               "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Cache-Control": "no-store",
}


def index_status(config, text):
    index = load_index(config)
    state = index_state(config, index)
    if index is None:
        return "index_missing", ""
    version = index["resolve_version"] or text["unknown"]
    value = f"{len(index['functions'])} {text['functions']}, {text['version']} {version}"
    return state, " ".join([value + "."] + index["warnings"])


def config_status(config, text):
    """Return (item, state, value) for each thing the later steps depend on."""
    docs = config.resolve_docs_path
    if docs is None:
        docs_state = "unset"
    else:
        docs_state = "ok" if docs.is_file() else "missing"
    # Working alone at the computer of Resolve, there is nothing to say about it.
    station = [("station", "configured", config.station)] \
        if config.postflow or config.station != LOCAL else []
    return [
        *station, ("resolve_docs", docs_state, str(docs or "")),
        ("api_index", *index_status(config, text)),
        ("notes", "ok" if config.notes_dir.is_dir() else "missing", str(config.notes_dir)),
        ("model", "configured" if config.ollama_model else "unset", config.ollama_model),
    ]


def render_status(config, user, error=""):
    base, lang = config.base_address, user.language
    text = TEXT[lang]
    rows = "\n".join(
        f"<tr><td>{escape(text[item])}</td><td>{escape(text[state])}</td>"
        f"<td>{escape(value)}</td></tr>"
        for item, state, value in config_status(config, text)
    )
    labels = {key: escape(value) for key, value in text.items()}
    if user.signed:
        return render_signed(config, user, "/status", (
            f'<div class="sa_content"><h2>{escape(PAGE[lang]["settings"])}</h2>'
            f'<p>{labels["intro"]}</p><table>\n<thead><tr><th>{labels["setting"]}</th>'
            f'<th>{labels["state"]}</th><th>{labels["detail"]}</th></tr></thead>\n'
            f'<tbody>\n{rows}\n</tbody></table><p id="sa_alert" role="alert"></p>'
            f'<p><button type="button" id="sa_build" data-base="{base}" '
            f'data-lost="{escape(PAGE[lang]["lost"])}">{labels["build"]}</button></p></div>'))
    page = Template((WEB_DIR / "status.html").read_text(encoding="utf-8"))
    message = f'<p role="alert">{escape(error)}</p>' if error else ""
    return page.substitute(labels, lang=lang, rows=rows, message=message, base=base)


def render_links(user, base):
    """Only what this person can open. The server checks it again when they do."""
    text = PAGE[user.language]
    return "\n    ".join(f'<a href="{base}{path}">{escape(text[label])}</a>' for path, label, shown in (
        ("/", "nav_requests", user.asks), ("/inbox", "nav_inbox", user.reviews),
        ("/library", "nav_library", user.edits_library),
        ("/status", "settings", user.edits_library)) if shown)


def render_user(user):
    """The name, and the switch between the two roles, for development only."""
    text = PAGE[user.language]
    options = "".join(f'<option value="{role}"{" selected" if role == user.role else ""}>'
                      f'{escape(text["roles"][role])}</option>' for role in (ASSISTANT, TD))
    return (f'<label class="user" title="{escape(text["role_note"])}">{escape(user.name)} · '
            f'{escape(text["role"])} <select id="role">{options}</select></label>')


def page_labels(config, user):
    """Every word and limit that the scripts of a page use."""
    text, why = PAGE[user.language], why_not(config, user)
    return escape(json.dumps({
        **text, "station": text["errors"][why] if why else "", "demo": config.station == DEMO,
        "max_text": MAX_TEXT, "max_code": MAX_CODE, "max_name": MAX_NAME,
        "max_description": MAX_DESCRIPTION}, ensure_ascii=False))


def render_page(config, user, path):
    base, text = config.base_address, PAGE[user.language]
    if user.signed:
        return render_signed(config, user, path, (
            '<div id="sa_problems" role="status"></div>\n<div class="sa_columns">'
            '<aside><div id="sa_list"></div>'
            + ('<div id="sa_approved"></div>' if path == "/" else "")
            + '</aside>\n<div class="sa_content"><div id="sa_alert" role="alert"></div>'
              '<div id="sa_main"></div></div></div>'))
    page = Template((WEB_DIR / "page.html").read_text(encoding="utf-8"))
    return page.substitute(
        lang=user.language, notice=escape(text["notice"]), role=user.role, base=base, here=base + path,
        user=render_user(user), links=render_links(user, base), labels=page_labels(config, user),
        scripts="\n".join(f'<script src="{base}/{name}" defer></script>' for name in PAGES[path]))


def render_signed(config, user, path, content):
    """With postflow: only what goes in its page, below its header and beside its menu.

    Every class and id starts with sa_, because that page has its own.
    """
    base, text, demo = config.base_address, PAGE[user.language], config.station == DEMO
    link = f'<a href="{base}/status">{escape(text["settings"])}</a>' \
        if user.edits_library and not demo and path != "/status" else ""
    return Template((WEB_DIR / "postflow.html").read_text(encoding="utf-8")).substitute(
        lang=user.language, role=user.role, base=base, link=link, content=content,
        notice=escape(text["errors"]["station_demo"] if demo else text["notice"]),
        labels=page_labels(config, user), script=SIGNED_SCRIPTS[path])


def page_script(path):
    """With postflow: the files of a page as one module, so that no name reaches the rest of the page."""
    return "\n".join((WEB_DIR / name).read_text(encoding="utf-8")
                     for name in ("postflow.js", *SIGNED_PAGES[path]))


def local_address(host):
    """The address to listen on. Raises ConfigError if other computers could reach it."""
    try:
        address = socket.gethostbyname(host)
    except OSError as error:
        raise ConfigError(f"host {host!r} is not a known address: {error}") from None
    if not ip_address(address).is_loopback:
        raise ConfigError(f"host is {host!r}, which other computers could reach. There is no "
                          "login yet: use 127.0.0.1.")
    return address


class Server(ThreadingHTTPServer):
    assistant = None

    def server_close(self):
        super().server_close()
        if self.assistant:
            self.assistant.close()


def create_server(config, assistant=Assistant):
    index_lock = Lock()
    base = config.base_address  # below, a path never has it
    gate = Gate(read_secret(config.postflow_secret_path)) if config.postflow else None

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.answer(self.get)

        def do_POST(self):
            self.answer(self.post)

        def answer(self, action):
            """Refuse what does not come from this page, then answer."""
            url = urlsplit(self.path)
            if gate:
                if not self.signed():
                    return
            else:
                self.user = current_user(config, self.headers, url.query)
            if not self.own_host():
                self.send_error(403)
                return
            if not self.user.asks and not self.user.reviews:
                self.refuse(PAGE[self.user.language]["not_for_you"], 403)
                return
            if url.path == base:  # without it, the next address would be a wrong one
                self.redirect("/")
                return
            if not url.path.startswith(base + "/"):
                self.send_error(404)
                return
            try:
                action(url._replace(path=url.path[len(base):]))
            except Refusal as refusal:
                self.send_json({"error": str(refusal)}, refusal.status)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the page was closed
            except Exception:
                traceback.print_exc(file=sys.stderr)
                self.send_json({"error": PAGE[self.user.language]["errors"]["unexpected"]}, 500)

        def signed(self):
            """Postflow mode: read the body and check the signature, before anything else."""
            text = PAGE[config.language]
            length = self.headers.get("Content-Length", "0")
            if self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[0-9]{1,18}", length):
                self.refuse(text["bad_request"], 400)
                return False
            if int(length) > MAX_BODY:
                self.refuse(text["bad_request"], 413)
                return False
            self.body = self.rfile.read(int(length))
            try:
                self.user = signed_user(gate.check(self.command, self.path, self.body, self.headers))
            except BadSignature as reason:
                print(f"Refused, not signed by postflow: {reason}", file=sys.stderr, flush=True)
                self.refuse(text["not_signed"], 401)
                return False
            return True

        def refuse(self, message, status):
            """An answer without a known user."""
            self.close_connection = True
            self.send_json({"error": message}, status)

        def own_host(self):
            """Another website could use a name that leads to this computer."""
            try:
                name = urlsplit(f"//{self.headers.get('Host', '')}").hostname
                return name == "localhost" or ip_address(name or "").is_loopback
            except ValueError:
                return False

        def get(self, url):
            home = "/" if self.user.asks else "/inbox"
            files = SIGNED_FILES if gate else FILES
            if (url.path == "/" and not self.user.asks
                    or url.path == "/inbox" and not self.user.reviews
                    or url.path in ("/library", "/status") and not self.user.edits_library):
                self.redirect(home)
            elif url.path in PAGES:
                self.send_body(render_page(config, self.user, url.path))
            elif url.path == "/status":
                self.send_body(render_status(config, self.user))
            elif gate and url.path in SIGNED_SCRIPTS.values():
                page = next(page for page, name in SIGNED_SCRIPTS.items() if name == url.path)
                self.send_body(page_script(page), kind="text/javascript")
            elif url.path in files:
                self.send_body((WEB_DIR / url.path[1:]).read_text(encoding="utf-8"),
                               kind=files[url.path])
            elif url.path == "/api/requests":
                self.send_json({"requests": server.assistant.listing(self.user)})
            elif url.path == "/api/problems":
                self.send_json({"problems": server.assistant.problems(self.user)})
            elif re.fullmatch(r"/api/requests/\d{1,15}", url.path):
                number = int(url.path.rsplit("/", 1)[1])
                self.send_json(server.assistant.show(self.user, number))
            elif url.path == "/api/inbox":
                self.send_json(server.assistant.inbox.listing(self.user))
            elif url.path == "/api/library":
                asked = parse_qs(url.query)
                self.send_json(server.assistant.library.listing(
                    self.user, asked.get("q", [""])[0], asked.get("withdrawn") == ["1"]))
            elif url.path == "/api/approved" and gate:
                asked = parse_qs(url.query)
                self.send_json(server.assistant.approved.listing(
                    self.user, asked.get("q", [""])[0]))
            elif re.fullmatch(r"/api/(inbox|library)/\d{1,15}", url.path) or (
                    gate and re.fullmatch(r"/api/approved/\d{1,15}", url.path)):
                _, _, place, number = url.path.split("/")
                self.send_json(getattr(server.assistant, place).show(self.user, int(number)))
            else:
                self.send_error(404)

        def post(self, url):
            # Refuse what other websites open in the same browser could send.
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).netloc != self.headers.get("Host"):
                self.send_error(403)
            elif url.path == "/index":
                self.build_index()
            elif url.path.startswith("/api/"):
                self.post_api(url.path)
            else:
                self.send_error(404)

        def post_api(self, path):
            if self.headers.get_content_type() != "application/json":
                self.send_error(415)  # a form of another website cannot send this type
                return
            values = self.read_json()
            assistant = server.assistant
            if path == "/api/role" and not gate:
                self.change_role(values)
                return
            match = re.fullmatch(r"/api/(inbox|library)/(\d{1,15})/(\w+)", path)
            if match:
                self.post_td(getattr(assistant, match[1]), match[1], int(match[2]), match[3],
                             values)
                return
            match = re.fullmatch(r"/api/approved/(\d{1,15})/(try|run|cancel)", path)
            if match and gate:
                desk = assistant.approved
                {"try": desk.try_out, "run": desk.run, "cancel": desk.cancel}[match[2]](
                    self.user, int(match[1]), values)
                self.send_json(desk.show(self.user, int(match[1])))
                return
            match = re.fullmatch(r"/api/tests/(\d{1,15})/(cancel|keep|delete|recover)", path)
            if match:
                getattr(assistant.trials, match[2])(self.user, int(match[1]), values)
                self.send_json({})
                return
            match = re.fullmatch(r"/api/real/(\d{1,15})/(confirm|cancel|recover|undo)", path)
            if match:
                getattr(assistant.reals, match[2])(self.user, int(match[1]), values)
                self.send_json({})
                return
            if path == "/api/requests":
                number = assistant.create(self.user, values)
            else:
                match = re.fullmatch(r"/api/requests/(\d{1,15})/(answer|anyway|cancel|preview|send|test)",
                                     path)
                if not match:
                    self.send_error(404)
                    return
                number = int(match[1])
                action = {"answer": assistant.answer, "anyway": assistant.try_anyway,
                          "cancel": assistant.cancel,
                          "preview": assistant.preview_again, "send": assistant.send,
                          "test": assistant.test}[match[2]]
                action(self.user, number, values)
            self.send_json(assistant.show(self.user, number))

        def post_td(self, desk, place, number, name, values):
            shared = {"open": desk.open, "edit": desk.edit, "discard": desk.discard,
                      "preview": desk.preview, "approve": desk.approve, "cancel": desk.cancel,
                      "test": desk.test}
            own = {"reject": desk.reject} if place == "inbox" else {
                "withdraw": desk.withdraw, "code": desk.code, "try": desk.try_out,
                "run": desk.run}
            action = {**shared, **own}.get(name)
            if not action:
                self.send_error(404)
                return
            answer = action(self.user, number, values)
            self.send_json(answer or desk.show(self.user, number))

        def change_role(self, values):
            """Development only: the main web UI's login will replace this."""
            if values.get("role") not in (ASSISTANT, TD):
                raise Refusal(PAGE[self.user.language]["bad_request"], 400)
            self.send_json({}, cookie=remember_role(values["role"]))

        def redirect(self, path):
            self.send_response(303)
            self.send_header("Location", base + path)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def read_json(self):
            refusal = Refusal(PAGE[self.user.language]["bad_request"], 400)
            try:
                if gate:
                    body = self.body
                else:
                    length = int(self.headers.get("Content-Length", 0))
                    if not 0 <= length <= MAX_BODY:
                        raise refusal
                    body = self.rfile.read(length)
                values = json.loads(body or b"{}")
            except ValueError:
                raise refusal from None
            if not isinstance(values, dict):
                raise refusal
            return values

        def build_index(self):
            if gate:
                require_td(self.user)
            try:
                with index_lock:
                    create_index(config)
            except DocsError as error:
                if gate:
                    raise Refusal(str(error), 500) from None
                self.send_body(render_status(config, self.user, str(error)), 500)
                return
            if gate:
                self.send_json({})
            else:
                self.redirect(f"/status?lang={self.user.language}")

        def send_json(self, values, status=200, cookie=None):
            self.send_body(json.dumps(values, ensure_ascii=False), status, "application/json",
                           cookie)

        def send_body(self, text, status=200, kind="text/html", cookie=None):
            body = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            for name, value in SECURITY.items():
                self.send_header(name, value)
            if kind == "text/html" and not gate:
                cookie = remember_language(self.user.language)
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(body)

        def log_request(self, code="-", size="-"):
            """The page asks for news every second: only problems are worth a line."""
            if isinstance(code, int) and code >= 400:
                super().log_request(code, size)

    server = Server((local_address(config.host), config.port), Handler)
    try:
        # Only now: a second copy of the program must not touch the requests of the first.
        server.assistant = assistant(config)
    except Exception:
        server.server_close()
        raise
    return server
