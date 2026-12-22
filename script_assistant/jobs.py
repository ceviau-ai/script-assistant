"""Write, check and preview in the background, one request at a time.

One at a time because an 8 GB Mac cannot do more. Every result goes to the store, so the
page can be closed or reloaded during the work. Nothing here runs a script for real.
"""

import json
import sys
import traceback
from queue import Queue
from threading import Lock, Thread

from .api_index import index_state, load_index
from .cancel import Cancelled, Token
from .ollama import ModelError, chat
from .preview import run_preview
from .store import (
    CANCELLED, ERROR, NO_PREVIEW, PREVIEWING, QUESTION, QUEUED, READY, REFUSED, WRITING, resting,
)
from .writer import ACCEPTED, write_script

STOP = None


class Jobs:
    """ask and preview are only changed by the tests."""

    def __init__(self, config, store, ask=chat, preview=run_preview):
        self.config, self.store = config, store
        self.ask, self.preview = ask, preview
        self.queue = Queue()
        self.lock = Lock()
        self.current, self.token = None, None
        self.closing = False
        self.thread = Thread(target=self._work, daemon=True)
        self.thread.start()

    def add(self, number):
        """The request must already be QUEUED."""
        self.queue.put(number)

    def cancel(self, number):
        with self.lock:
            if self.current == number:
                self.token.cancel()
                return
            row = self.store.get(number)
            if row:
                self.store.move(number, [QUEUED], resting(row, CANCELLED), error="cancelled",
                                error_detail="")

    def cancelling(self, number):
        with self.lock:
            return self.current == number and self.token.cancelled

    def close(self):
        """Stop the work. Requests that still wait are marked at the next start."""
        self.closing = True
        self.queue.put(STOP)
        with self.lock:
            if self.token:
                self.token.cancel()
        self.thread.join(timeout=5)

    def _work(self):
        while True:
            number = self.queue.get()
            if number is STOP or self.closing:
                return
            with self.lock:
                row = self.store.get(number)
                stage = PREVIEWING if row["script_id"] else WRITING
                if not self.store.move(number, [QUEUED], stage, error="", error_detail="",
                                       attempt=0):
                    continue  # cancelled while it was waiting
                self.current, self.token = number, Token()
            try:
                with self.token.active():
                    self._run(row)
            except Cancelled:
                self._rest(number, CANCELLED, "cancelled")
            except ModelError as error:
                self._rest(number, ERROR, error.key, error.detail)
            except Exception as error:  # the page must not wait forever
                traceback.print_exc(file=sys.stderr)
                self._rest(number, ERROR, "unexpected", f"{type(error).__name__}: {error}")
            finally:
                with self.lock:
                    self.current, self.token = None, None

    def _rest(self, number, status, error, detail=""):
        row = self.store.get(number)
        self.store.move(number, [WRITING, PREVIEWING], resting(row, status), error=error,
                        error_detail=detail)

    def _run(self, row):
        number = row["id"]
        index = load_index(self.config)
        if index_state(self.config, index) == "missing":
            self._rest(number, ERROR, "index_missing")
            return
        script_id = row["script_id"]
        if not script_id:
            script_id = self._write(row, index)
        if script_id:
            self._preview(row, script_id, index)

    def _write(self, row, index):
        """Return the number of the accepted script, or None."""
        number, token = row["id"], self.token

        def progress(attempt):
            token.check()
            self.store.move(number, [WRITING], WRITING, attempt=attempt)

        result = write_script(self.config, index, row["text"], row["clip"], self.ask, progress)
        token.check()
        if result.status == QUESTION:
            self.store.move(number, [WRITING], QUESTION)
            return None
        words_only = int(not result.by_meaning)
        if result.status != ACCEPTED:
            problems = [{"line": problem.line, "reason": problem.reason}
                        for problem in result.attempts[-1].problems]
            self.store.move(number, [WRITING], REFUSED, words_only=words_only,
                            problems=json.dumps(problems))
            return None
        script_id = self.store.add_script(number, result.script)
        self.store.move(number, [WRITING], PREVIEWING, script_id=script_id,
                        words_only=words_only)
        return script_id

    def _preview(self, row, script_id, index):
        source = self.store.script(script_id)
        preview = self.preview(self.config, index, source, row["text"])
        self.token.check()
        if preview.usable:
            self.store.move(row["id"], [PREVIEWING], READY,
                            preview_id=self.store.add_preview(script_id, preview))
            return
        # An older preview is not kept: the page would show it as if it were the answer.
        error = preview.failed or ("checker_changed" if preview.refusals else
                                   "timed_out" if preview.timed_out else "no_project")
        self.store.move(row["id"], [PREVIEWING], NO_PREVIEW, preview_id=None, error=error,
                        error_detail=preview.detail)
