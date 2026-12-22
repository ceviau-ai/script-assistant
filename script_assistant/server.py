"""Local web server."""

from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from .api_docs import DocsError
from .api_index import create_index, index_state, load_index
from .i18n import TEXT

WEB_DIR = Path(__file__).resolve().parent / "web"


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
    return [
        ("resolve_docs", docs_state, str(docs or "")),
        ("api_index", *index_status(config, text)),
        ("notes", "ok" if config.notes_dir.is_dir() else "missing", str(config.notes_dir)),
        ("model", "configured" if config.ollama_model else "unset", config.ollama_model),
    ]


def render_status(config, lang, error=""):
    text = TEXT[lang]
    rows = "\n".join(
        f"<tr><td>{escape(text[item])}</td><td>{escape(text[state])}</td>"
        f"<td>{escape(value)}</td></tr>"
        for item, state, value in config_status(config, text)
    )
    labels = {key: escape(value) for key, value in text.items()}
    page = Template((WEB_DIR / "status.html").read_text(encoding="utf-8"))
    message = f'<p role="alert">{escape(error)}</p>' if error else ""
    return page.substitute(labels, lang=lang, rows=rows, message=message)


def create_server(config):
    index_lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            if url.path != "/":
                self.send_error(404)
                return
            self.send_page(render_status(config, self.language(url)))

        def do_POST(self):
            url = urlsplit(self.path)
            if url.path != "/index":
                self.send_error(404)
                return
            # Refuse forms sent by other websites open in the same browser.
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).netloc != self.headers.get("Host"):
                self.send_error(403)
                return
            lang = self.language(url)
            try:
                with index_lock:
                    create_index(config)
            except DocsError as error:
                self.send_page(render_status(config, lang, str(error)), 500)
                return
            self.send_response(303)
            self.send_header("Location", f"/?lang={lang}")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def language(self, url):
            lang = parse_qs(url.query).get("lang", [config.language])[0]
            return lang if lang in TEXT else config.language

        def send_page(self, page, status=200):
            body = page.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer((config.host, config.port), Handler)
