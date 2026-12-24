"""A safe copy of data/, also while the tool works: python3 -m script_assistant backup FOLDER

A new folder each time, never written over. Its name ends with _NOT_FINISHED until everything is
checked. The database is copied by SQLite itself: a plain copy of the file could be damaged.
It is only read: nothing in data/ is changed, not even to a newer version.
"""

import os
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime

from .config import PROJECT_ROOT
from .store import DATABASE_NAME

UNFINISHED = "_NOT_FINISHED"


class BackupError(Exception):
    """The message is shown in the Terminal."""


def _counts(database):
    """How many rows each table has. Nothing is ever deleted from them."""
    names = [row[0] for row in database.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    return {name: database.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            for name in names}


def _inside(path, folder):
    return path == folder or folder in path.parents


def backup(config, target):
    """Return (the new folder, the rows of each table). Raises BackupError."""
    source, target = config.data_dir / DATABASE_NAME, target.expanduser()
    if not target.is_dir():  # a disk that is not connected must not become a folder
        raise BackupError(f"This folder does not exist: {target}")
    for folder in (PROJECT_ROOT, config.data_dir):
        if _inside(target.resolve(), folder.resolve()):
            raise BackupError("Choose a folder outside this tool, on another disk if possible.")
    if not source.is_file():
        raise BackupError(f"There is no database: {source}")
    place = target / datetime.now().strftime("script-assistant_%Y-%m-%d_%H%M%S")
    working = place.with_name(place.name + UNFINISHED)
    try:
        if place.exists():
            raise FileExistsError(f"{place.name} already exists")
        working.mkdir()
        rows = _copy_database(source, working / DATABASE_NAME)
        for path in sorted(config.data_dir.iterdir()):
            if path.is_file() and not path.is_symlink() and not _left_out(path, config):
                shutil.copy2(path, working / path.name)
                if path.stat().st_size != (working / path.name).stat().st_size:
                    raise BackupError(f"{path.name} changed during the copy. Try again.")
        working.rename(place)
    except (OSError, sqlite3.Error) as error:
        raise BackupError(f"{error}. What was copied is not complete: {working.name}") from None
    return place, rows


def _left_out(path, config):
    """The secret is never copied. The database and its working files are copied by SQLite."""
    return path.name.startswith(DATABASE_NAME) or "secret" in path.name \
        or path.resolve() == config.postflow_secret_path


def _copy_database(source, target):
    address = source.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(address, uri=True, timeout=10)) as live:
        before = _counts(live)
        with closing(sqlite3.connect(target)) as copy:
            live.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("The copy of the database is damaged.")
            copied = _counts(copy)
        after = _counts(live)
    os.chmod(target, 0o600)
    # People can work during the copy. An empty copy also passes the integrity check: count.
    if copied.keys() != before.keys() or any(
            not before[name] <= copied[name] <= after[name] for name in copied):
        raise BackupError("The copy of the database is not complete.")
    return copied
