"""Requests, scripts and previews, saved in SQLite.

A request moves from one status to another with move(), which only succeeds from an
expected status. So two clicks, or a click and the background work, cannot both win.
"""

import json
import sqlite3
from contextlib import contextmanager

from .preview import now

DATABASE_NAME = "requests.sqlite3"
VERSION = 1

QUESTION = "question"  # waits for the answer to the "clip" question
QUEUED = "queued"
WRITING = "writing"
PREVIEWING = "previewing"
REFUSED = "refused"  # the checker refused every attempt
READY = "ready"  # there is a preview to compare with the request
NO_PREVIEW = "no_preview"  # there is a script, but its preview could not run
ERROR = "error"  # no script, because of a problem with the tool or the model
CANCELLED = "cancelled"
INTERRUPTED = "interrupted"  # the program stopped during the work
REPLACED = "replaced"  # the text was changed, in a new request
SENT = "sent"

BUSY = (QUEUED, WRITING, PREVIEWING)
WITHOUT_SCRIPT = (REFUSED, NO_PREVIEW, ERROR, CANCELLED, INTERRUPTED)
MATCHES = ("yes", "no", "unsure")

SCHEMA = """
CREATE TABLE requests (
    id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL,
    user_name TEXT NOT NULL,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    text TEXT NOT NULL,
    clip TEXT,                          -- what "clip" means: bin, timeline or NULL
    replaces INTEGER REFERENCES requests,
    status TEXT NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 0,
    words_only INTEGER NOT NULL DEFAULT 0,
    problems TEXT NOT NULL DEFAULT '[]', -- why the checker refused the last attempt
    error TEXT NOT NULL DEFAULT '',      -- a key of the interface text
    error_detail TEXT NOT NULL DEFAULT '',
    script_id INTEGER REFERENCES scripts,
    preview_id INTEGER REFERENCES previews,
    sent TEXT,
    sent_script INTEGER REFERENCES scripts, -- NULL if it was sent without a script
    matches TEXT,                       -- does the preview match the request: yes, no, unsure
    comment TEXT NOT NULL DEFAULT ''
);
CREATE INDEX requests_of_user ON requests (user_id, id);
CREATE TABLE scripts (
    id INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES requests,
    created TEXT NOT NULL,
    source TEXT NOT NULL
);
CREATE TABLE previews (
    id INTEGER PRIMARY KEY,
    script_id INTEGER NOT NULL REFERENCES scripts,
    created TEXT NOT NULL,
    project_id TEXT,
    timeline_id TEXT,
    incomplete INTEGER NOT NULL,         -- it must not be approved as it is
    data TEXT NOT NULL
);
"""


class StoreError(Exception):
    pass


def resting(row, status):
    """Where a request goes when its work stops early: what was already done is kept."""
    if row["preview_id"]:
        return READY
    return NO_PREVIEW if row["script_id"] else status


class Store:
    def __init__(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / DATABASE_NAME
        with self._open() as database:
            version = database.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                database.executescript(f"BEGIN; {SCHEMA} PRAGMA user_version = {VERSION}; COMMIT;")
            elif version != VERSION:
                raise StoreError(f"{self.path.name} was made by another version of this tool.")

    @contextmanager
    def _open(self):
        database = sqlite3.connect(self.path, timeout=10)
        try:
            database.row_factory = sqlite3.Row
            database.execute("PRAGMA foreign_keys = ON")
            with database:
                yield database
        finally:
            database.close()

    def recover(self):
        """After a stop of the program, no work is running any more."""
        with self._open() as database:
            marks = ", ".join("?" * len(BUSY))
            for row in database.execute(
                    f"SELECT * FROM requests WHERE status IN ({marks})", BUSY).fetchall():
                database.execute(
                    "UPDATE requests SET status = ?, error = 'interrupted', error_detail = '' "
                    "WHERE id = ?", (resting(row, INTERRUPTED), row["id"]))

    def create(self, user, text, clip, status, replaces=None):
        time = now()
        with self._open() as database:
            return database.execute(
                "INSERT INTO requests (user_id, user_name, created, updated, text, clip, status, "
                "replaces) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (user.id, user.name, time, time, text, clip, status, replaces)).lastrowid

    def get(self, number, user_id=None):
        """One request, or None. With user_id, only if it belongs to that user."""
        with self._open() as database:
            row = database.execute("SELECT * FROM requests WHERE id = ?", (number,)).fetchone()
        return row if row and user_id in (None, row["user_id"]) else None

    def list(self, user_id, limit=200):
        with self._open() as database:
            return database.execute(
                "SELECT * FROM requests WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (user_id, limit)).fetchall()

    def move(self, number, expected, status, **values):
        """Change the status, if it is one of those expected. Return True if it was changed."""
        values = {"status": status, "updated": now(), **values}
        names = ", ".join(f"{name} = ?" for name in values)
        marks = ", ".join("?" * len(expected))
        with self._open() as database:
            return database.execute(
                f"UPDATE requests SET {names} WHERE id = ? AND status IN ({marks})",
                (*values.values(), number, *expected)).rowcount == 1

    def add_script(self, request_id, source):
        with self._open() as database:
            return database.execute(
                "INSERT INTO scripts (request_id, created, source) VALUES (?, ?, ?)",
                (request_id, now(), source)).lastrowid

    def script(self, number):
        with self._open() as database:
            row = database.execute("SELECT source FROM scripts WHERE id = ?", (number,)).fetchone()
        return row["source"] if row else ""

    def add_preview(self, script_id, preview):
        with self._open() as database:
            return database.execute(
                "INSERT INTO previews (script_id, created, project_id, timeline_id, incomplete, "
                "data) VALUES (?, ?, ?, ?, ?, ?)",
                (script_id, now(), preview.project_id, preview.timeline_id,
                 int(preview.incomplete), json.dumps(vars(preview), default=str))).lastrowid

    def preview(self, number):
        """The saved values of a Preview, or None."""
        with self._open() as database:
            row = database.execute("SELECT data FROM previews WHERE id = ?", (number,)).fetchone()
        return json.loads(row["data"]) if row else None
