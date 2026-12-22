"""Local web server."""

from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, urlsplit

from .i18n import TEXT

WEB_DIR = Path(__file__).resolve().parent / "web"


def config_status(config):
    """Return (item, state, value) for each thing the later steps depend on."""
    docs = config.resolve_docs_path
    if docs is None:
        docs_state = "unset"
    else:
        docs_state = "ok" if docs.is_file() else "missing"
    return [
        ("resolve_docs", docs_state, str(docs or "")),
        ("notes", "ok" if config.notes_dir.is_dir() else "missing", str(config.notes_dir)),
        ("model", "configured" if config.ollama_model else "unset", config.ollama_model),
    ]


def render_status(config, lang):
    text = TEXT[lang]
    rows = "\n".join(
        f"<tr><td>{escape(text[item])}</td><td>{escape(text[state])}</td>"
        f"<td>{escape(value)}</td></tr>"
        for item, state, value in config_status(config)
    )
    labels = {key: escape(value) for key, value in text.items()}
    page = Template((WEB_DIR / "status.html").read_text(encoding="utf-8"))
    return page.substitute(labels, lang=lang, rows=rows)


def create_server(config):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            if url.path != "/":
                self.send_error(404)
                return
            lang = parse_qs(url.query).get("lang", [config.language])[0]
            if lang not in TEXT:
                lang = config.language
            body = render_status(config, lang).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer((config.host, config.port), Handler)
