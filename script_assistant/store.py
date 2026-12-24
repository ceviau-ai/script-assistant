"""Requests, scripts, previews, TD decisions and the library, saved in SQLite.

A request moves from one status to another with move(), which only succeeds from an
expected status. So two clicks, or a click and the background work, cannot both win.

Code is never changed in place. Every edit adds a script, and every approval adds a version.
"""

import json
import sqlite3
from contextlib import contextmanager

from .preview import now

DATABASE_NAME = "requests.sqlite3"
VERSION = 4

QUESTION = "question"  # waits for the answer to the "clip" question
SEVERAL = "several"  # several tasks in one request: they must be sent one at a time
NOT_POSSIBLE = "not_possible"  # an export or a render, which the checker always refuses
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
WITHOUT_SCRIPT = (NOT_POSSIBLE, REFUSED, NO_PREVIEW, ERROR, CANCELLED, INTERRUPTED)
MATCHES = ("yes", "no", "unsure")

# A preview asked from the TD inbox or the library. It never changes the request.
DONE, FAILED = "done", "failed"
RUN_BUSY = (QUEUED, PREVIEWING)

# A test run. INTERRUPTED: the program stopped, and the copy may still be open in Resolve.
RUNNING = "running"
TEST_BUSY = (QUEUED, RUNNING)
RUN, FINISH, DELETE = "run", "finish", "delete"  # what is done, or was done last
THERE, KEPT, DELETED, GONE = "there", "kept", "deleted", "gone"  # the copy

# A real run. It uses the same statuses, and WAITING: its preview must be confirmed.
WAITING = "waiting"
PREPARE, UNDO = "prepare", "undo"  # and RUN, FINISH
UNDONE = "undone"  # or GONE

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

# What version 2 adds, for the TD inbox and the library. Nothing of version 1 is changed.
LIBRARY_SCHEMA = """
CREATE TABLE items (                     -- the scripts of the library
    id INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES requests,
    author TEXT NOT NULL,                -- who made the request
    version_id INTEGER REFERENCES versions, -- the current one
    withdrawn TEXT,                      -- when, or NULL
    withdrawn_by TEXT NOT NULL DEFAULT '',
    withdrawn_run INTEGER NOT NULL DEFAULT 0 -- only a later preview can bring it back
);
CREATE TABLE versions (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items,
    number INTEGER NOT NULL,
    script_id INTEGER NOT NULL REFERENCES scripts,
    preview_id INTEGER NOT NULL REFERENCES previews, -- the one that was approved
    name TEXT NOT NULL,
    description_fr TEXT NOT NULL,
    description_en TEXT NOT NULL,
    edited_by TEXT NOT NULL DEFAULT '',
    approved TEXT NOT NULL,
    approver_id TEXT NOT NULL,
    approver TEXT NOT NULL,
    resolve_version TEXT NOT NULL DEFAULT '',
    UNIQUE (item_id, number)
);
CREATE TABLE drafts (                    -- code changed by a TD, not approved yet
    id INTEGER PRIMARY KEY,
    request_id INTEGER REFERENCES requests, -- either a request or a script of the library
    item_id INTEGER REFERENCES items,
    script_id INTEGER NOT NULL REFERENCES scripts,
    editor_id TEXT NOT NULL,
    editor TEXT NOT NULL,
    created TEXT NOT NULL,
    closed TEXT NOT NULL DEFAULT ''      -- '', discarded or approved
);
CREATE TABLE decisions (
    request_id INTEGER PRIMARY KEY REFERENCES requests, -- only one decision for each
    approved INTEGER NOT NULL,
    decided TEXT NOT NULL,
    td_id TEXT NOT NULL,
    td TEXT NOT NULL,
    comment TEXT NOT NULL,
    version_id INTEGER REFERENCES versions
);
CREATE TABLE opened (                    -- which TD has seen the code of which script
    script_id INTEGER NOT NULL REFERENCES scripts,
    user_id TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (script_id, user_id)
);
CREATE TABLE runs (                      -- previews asked from the TD inbox or the library
    id INTEGER PRIMARY KEY,
    script_id INTEGER NOT NULL REFERENCES scripts,
    user_id TEXT NOT NULL,
    user_name TEXT NOT NULL,
    by_td INTEGER NOT NULL,              -- only these count for an approval
    text TEXT NOT NULL,
    status TEXT NOT NULL,
    updated TEXT NOT NULL,
    error TEXT NOT NULL DEFAULT '',
    error_detail TEXT NOT NULL DEFAULT '',
    preview_id INTEGER REFERENCES previews
);
CREATE INDEX runs_of_script ON runs (script_id, id);
"""

# What version 3 adds. It is also the log: who tested what, when, where, and the result.
TEST_SCHEMA = """
CREATE TABLE test_runs (
    id INTEGER PRIMARY KEY,
    script_id INTEGER NOT NULL REFERENCES scripts,
    user_id TEXT NOT NULL,
    user_name TEXT NOT NULL,
    text TEXT NOT NULL,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    status TEXT NOT NULL,
    action TEXT NOT NULL,                -- run, finish or delete
    phase TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT '',
    error_detail TEXT NOT NULL DEFAULT '',
    project TEXT,
    project_id TEXT,
    timeline TEXT,
    copy_name TEXT NOT NULL DEFAULT '',
    copy TEXT NOT NULL DEFAULT '',       -- '', there, kept, deleted or gone
    copy_time TEXT NOT NULL DEFAULT '',  -- when it was kept or deleted
    copy_by TEXT NOT NULL DEFAULT '',
    question TEXT NOT NULL DEFAULT '',   -- the copy was edited since the test: what changed
    data TEXT NOT NULL DEFAULT '',       -- a TestRun, without its first snapshot
    before TEXT NOT NULL DEFAULT ''      -- that snapshot, only until the comparison is made
);
CREATE INDEX test_runs_of_script ON test_runs (script_id, id);
"""

# What version 4 adds. It is also the log of what was really added to a project, and undone.
REAL_SCHEMA = """
CREATE TABLE real_runs (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items,
    version_id INTEGER NOT NULL REFERENCES versions,
    script_id INTEGER NOT NULL REFERENCES scripts,
    user_id TEXT NOT NULL,
    user_name TEXT NOT NULL,
    text TEXT NOT NULL,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    confirmed TEXT NOT NULL DEFAULT '',  -- when, or '' if it never was
    status TEXT NOT NULL,
    action TEXT NOT NULL,                -- prepare, run, finish or undo
    phase TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT '',
    error_detail TEXT NOT NULL DEFAULT '',
    low_memory TEXT NOT NULL DEFAULT '', -- percent of free memory, if it was low
    project TEXT,
    project_id TEXT,
    timeline TEXT,
    bin_name TEXT NOT NULL DEFAULT '',
    changed INTEGER NOT NULL DEFAULT 0,  -- something was sent to Resolve
    added INTEGER NOT NULL DEFAULT 0,    -- how many subclips were made
    undone TEXT NOT NULL DEFAULT '',     -- '', undone or gone
    undone_time TEXT NOT NULL DEFAULT '',
    undone_by TEXT NOT NULL DEFAULT '',
    question TEXT NOT NULL DEFAULT '',   -- why the undo stopped: used or edited since
    data TEXT NOT NULL DEFAULT '',       -- a RealRun, without its first snapshot
    before TEXT NOT NULL DEFAULT ''      -- that snapshot, only until the comparison is made
);
CREATE INDEX real_runs_of_item ON real_runs (item_id, id);
"""


class StoreError(Exception):
    pass


def resting(row, status):
    """Where a request goes when its work stops early: what was already done is kept."""
    if row["preview_id"]:
        return READY
    return NO_PREVIEW if row["script_id"] else status


def item_text(row):
    """The words that a script of the library is found by."""
    return ". ".join(part for part in (row["name"], row["description_fr"], row["description_en"])
                     if part)


class Store:
    def __init__(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / DATABASE_NAME
        with self._open() as database:
            version = database.execute("PRAGMA user_version").fetchone()[0]
            if version not in range(VERSION + 1):
                raise StoreError(f"{self.path.name} was made by another version of this tool.")
            if version not in (0, VERSION):
                self._backup(database, version)
            if version != VERSION:
                database.executescript(
                    f"BEGIN IMMEDIATE; "
                    f"{' '.join((SCHEMA, LIBRARY_SCHEMA, TEST_SCHEMA, REAL_SCHEMA)[version:])} "
                    f"PRAGMA user_version = {VERSION}; COMMIT;")

    def _backup(self, database, version):
        """A complete copy beside the database, before it changes. It never replaces a file."""
        number = 0
        while True:
            path = self.path.with_name(
                f"requests-v{version}-backup{f'-{number}' if number else ''}.sqlite3")
            try:
                path.touch(exist_ok=False)
                break
            except FileExistsError:
                number += 1
        copy = sqlite3.connect(path)
        try:
            database.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise StoreError(f"The backup {path.name} is damaged. Nothing was changed.")
        finally:
            copy.close()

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
            database.execute("UPDATE runs SET status = ?, error = 'interrupted' "
                             "WHERE status IN (?, ?)", (FAILED, *RUN_BUSY))
            # Only a test that had started to copy the timeline has something to put back.
            database.execute(
                "UPDATE test_runs SET status = CASE WHEN action = 'delete' THEN ? "
                "WHEN copy != '' THEN ? ELSE ? END, error = 'interrupted' "
                "WHERE status IN (?, ?)", (DONE, INTERRUPTED, FAILED, *TEST_BUSY))
            # Only a real run that had started to add something has something to compare.
            database.execute(
                "UPDATE real_runs SET status = CASE WHEN action = 'undo' THEN ? "
                "WHEN changed THEN ? ELSE ? END, error = 'interrupted' "
                "WHERE status IN (?, ?)", (DONE, INTERRUPTED, FAILED, *TEST_BUSY))

    def create(self, user, text, clip, status, replaces=None, error=""):
        time = now()
        with self._open() as database:
            return database.execute(
                "INSERT INTO requests (user_id, user_name, created, updated, text, clip, status, "
                "replaces, error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user.id, user.name, time, time, text, clip, status, replaces, error)).lastrowid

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

    # --- Small helpers of the TD inbox and the library ---------------------------------

    def _one(self, query, *values):
        with self._open() as database:
            return database.execute(query, values).fetchone()

    def _all(self, query, *values):
        with self._open() as database:
            return database.execute(query, values).fetchall()

    # --- Previews asked by a TD, or from the library -------------------------------------

    def add_run(self, script_id, user, by_td, text):
        with self._open() as database:
            return database.execute(
                "INSERT INTO runs (script_id, user_id, user_name, by_td, text, status, updated) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (script_id, user.id, user.name, int(by_td), text, QUEUED, now())).lastrowid

    def run(self, number):
        return self._one("SELECT * FROM runs WHERE id = ?", number)

    def move_run(self, number, expected, status, **values):
        values = {"status": status, "updated": now(), **values}
        names = ", ".join(f"{name} = ?" for name in values)
        marks = ", ".join("?" * len(expected))
        with self._open() as database:
            return database.execute(
                f"UPDATE runs SET {names} WHERE id = ? AND status IN ({marks})",
                (*values.values(), number, *expected)).rowcount == 1

    def last_run(self, script_id, user_id=None, with_preview=False, after=0):
        """The last preview of a script: by this user, or by any TD."""
        who, values = ("user_id = ?", [user_id]) if user_id else ("by_td = 1", [])
        return self._one(
            f"SELECT * FROM runs WHERE script_id = ? AND id > ? AND {who}"
            f"{' AND preview_id IS NOT NULL' if with_preview else ''} ORDER BY id DESC LIMIT 1",
            script_id, after, *values)

    # --- Test runs -----------------------------------------------------------------------

    def add_test(self, script_id, user, text):
        with self._open() as database:
            return database.execute(
                "INSERT INTO test_runs (script_id, user_id, user_name, text, created, updated, "
                "status, action) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (script_id, user.id, user.name, text, now(), now(), QUEUED, RUN)).lastrowid

    def test(self, number):
        return self._one("SELECT * FROM test_runs WHERE id = ?", number)

    def tests(self, script_ids, user_id=None, limit=20):
        """The tests of these scripts, newest first: of one user, or of everyone."""
        marks = ", ".join("?" * len(script_ids))
        return self._all(
            f"SELECT * FROM test_runs WHERE script_id IN ({marks}) AND (? IS NULL OR user_id = ?) "
            "ORDER BY id DESC LIMIT ?", *script_ids, user_id, user_id, limit)

    def test_is_busy(self):
        """Is a test run or a real run using Resolve, or about to?"""
        return self._one(
            "SELECT 1 FROM test_runs WHERE status IN (?, ?) "
            "UNION ALL SELECT 1 FROM real_runs WHERE status IN (?, ?)",
            *TEST_BUSY, *TEST_BUSY) is not None

    def move_test(self, number, expected, status, **values):
        values = {"status": status, "updated": now(), **values}
        names = ", ".join(f"{name} = ?" for name in values)
        marks = ", ".join("?" * len(expected))
        with self._open() as database:
            return database.execute(
                f"UPDATE test_runs SET {names} WHERE id = ? AND status IN ({marks})",
                (*values.values(), number, *expected)).rowcount == 1

    # --- Real runs -----------------------------------------------------------------------

    def add_real(self, item, user):
        """item is a row of item(): the current approved version."""
        with self._open() as database:
            return database.execute(
                "INSERT INTO real_runs (item_id, version_id, script_id, user_id, user_name, text, "
                "created, updated, status, action) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (item["id"], item["version_id"], item["script_id"], user.id, user.name,
                 item["name"], now(), now(), QUEUED, PREPARE)).lastrowid

    def real(self, number):
        return self._one("SELECT * FROM real_runs WHERE id = ?", number)

    def reals(self, item_id, user_id=None, limit=10):
        """The real runs of a script of the library, newest first: of one user, or of everyone."""
        return self._all("SELECT * FROM real_runs WHERE item_id = ? AND (? IS NULL OR user_id = ?) "
                         "ORDER BY id DESC LIMIT ?", item_id, user_id, user_id, limit)

    def move_real(self, number, expected, status, **values):
        values = {"status": status, "updated": now(), **values}
        names = ", ".join(f"{name} = ?" for name in values)
        marks = ", ".join("?" * len(expected))
        with self._open() as database:
            return database.execute(
                f"UPDATE real_runs SET {names} WHERE id = ? AND status IN ({marks})",
                (*values.values(), number, *expected)).rowcount == 1

    def is_approved(self, script_id):
        """Is this the current version of a script of the library that is not withdrawn?"""
        return self._one(self.ITEM + "WHERE script_id = ? AND withdrawn IS NULL",
                         script_id) is not None

    def is_current(self, row):
        """Is the script of this real run still the approved version, and not withdrawn?"""
        item = self.item(row["item_id"])
        return item is not None and not item["withdrawn"] \
            and item["version_id"] == row["version_id"]

    # --- TD inbox ------------------------------------------------------------------------

    def open_code(self, script_id, user_id):
        with self._open() as database:
            database.execute("INSERT OR IGNORE INTO opened VALUES (?, ?, ?)",
                             (script_id, user_id, now()))

    def has_opened(self, script_id, user_id):
        return self._one("SELECT 1 FROM opened WHERE script_id = ? AND user_id = ?",
                         script_id, user_id) is not None

    def inbox(self, decided, limit=-1):
        """Requests sent to the TD, newest first."""
        return self._all(
            "SELECT requests.*, decisions.approved AS approved FROM requests "
            "LEFT JOIN decisions ON decisions.request_id = requests.id "
            f"WHERE status = ? AND decided IS {'NOT ' if decided else ''}NULL "
            "ORDER BY sent DESC, id DESC LIMIT ?", SENT, limit)

    def decision(self, request_id):
        return self._one("SELECT * FROM decisions WHERE request_id = ?", request_id)

    def reject(self, request_id, user, comment):
        """Return False if the request already has a decision."""
        with self._open() as database:
            return database.execute(
                "INSERT OR IGNORE INTO decisions VALUES (?, 0, ?, ?, ?, ?, NULL)",
                (request_id, now(), user.id, user.name, comment)).rowcount == 1

    def draft(self, request_id=None, item_id=None, closed=""):
        """The last edit of a request or of a script of the library, or None."""
        return self._one(
            "SELECT * FROM drafts WHERE request_id IS ? AND item_id IS ? AND closed = ? "
            "ORDER BY id DESC LIMIT 1", request_id, item_id, closed)

    def add_draft(self, user, source, origin, request_id=None, item_id=None):
        """origin is the request that the code comes from. Its editor has seen the code."""
        time = now()
        with self._open() as database:
            script_id = database.execute(
                "INSERT INTO scripts (request_id, created, source) VALUES (?, ?, ?)",
                (origin, time, source)).lastrowid
            database.execute(
                "INSERT INTO drafts (request_id, item_id, script_id, editor_id, editor, created) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (request_id, item_id, script_id, user.id, user.name, time))
            database.execute("INSERT INTO opened VALUES (?, ?, ?)", (script_id, user.id, time))
        return script_id

    def discard_drafts(self, request_id=None, item_id=None):
        """The edits stay in the database, but are not proposed any more."""
        with self._open() as database:
            database.execute(
                "UPDATE drafts SET closed = 'discarded' "
                "WHERE request_id IS ? AND item_id IS ? AND closed = ''", (request_id, item_id))

    # --- Library -------------------------------------------------------------------------

    def approve(self, user, values, request_id=None, item_id=None, comment=""):
        """Add a version to the library: a new script for a request, or a script it has.

        values are columns of versions. Everything is saved, or nothing.
        """
        time = now()
        with self._open() as database:
            if item_id is None:
                item_id = database.execute(
                    "INSERT INTO items (request_id, author) "
                    "SELECT id, user_name FROM requests WHERE id = ?", (request_id,)).lastrowid
            number = database.execute("SELECT COALESCE(MAX(number), 0) + 1 FROM versions "
                                      "WHERE item_id = ?", (item_id,)).fetchone()[0]
            values = {**values, "item_id": item_id, "number": number, "approved": time,
                      "approver_id": user.id, "approver": user.name}
            version_id = database.execute(
                f"INSERT INTO versions ({', '.join(values)}) "
                f"VALUES ({', '.join('?' * len(values))})", tuple(values.values())).lastrowid
            database.execute("UPDATE items SET version_id = ?, withdrawn = NULL, "
                             "withdrawn_by = '' WHERE id = ?", (version_id, item_id))
            database.execute("UPDATE drafts SET closed = 'approved' "
                             "WHERE request_id IS ? AND item_id IS ? AND closed = ''",
                             (request_id, None if request_id else item_id))
            if request_id is not None:  # fails if the request already has a decision
                database.execute("INSERT INTO decisions VALUES (?, 1, ?, ?, ?, ?, ?)",
                                 (request_id, time, user.id, user.name, comment, version_id))
        return item_id

    def withdraw(self, item_id, user):
        with self._open() as database:
            return database.execute(
                "UPDATE items SET withdrawn = ?, withdrawn_by = ?, "
                "withdrawn_run = (SELECT COALESCE(MAX(id), 0) FROM runs) "
                "WHERE id = ? AND withdrawn IS NULL", (now(), user.name, item_id)).rowcount == 1

    ITEM = ("SELECT items.id AS id, items.request_id AS request_id, author, withdrawn, "
            "withdrawn_by, withdrawn_run, versions.id AS version_id, number, script_id, "
            "preview_id, name, description_fr, description_en, edited_by, approved, approver, "
            "resolve_version, source FROM items JOIN versions ON versions.id = items.version_id "
            "JOIN scripts ON scripts.id = script_id ")

    def items(self, withdrawn=False):
        """The current version of each script of the library, newest first."""
        return self._all(self.ITEM + ("" if withdrawn else "WHERE withdrawn IS NULL ")
                         + "ORDER BY approved DESC, items.id DESC")

    def examples(self):
        """What the model can be given as an example. Withdrawn scripts never are."""
        return [{"text": item_text(row), "source": row["source"]} for row in self.items()]

    def item(self, number):
        return self._one(self.ITEM + "WHERE items.id = ?", number)

    def versions(self, item_id):
        return self._all("SELECT * FROM versions WHERE item_id = ? ORDER BY number DESC", item_id)

    def version(self, number):
        return self._one("SELECT * FROM versions WHERE id = ?", number)
