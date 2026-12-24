"""Write, check and preview in the background, one request at a time.

One at a time because an 8 GB Mac cannot do more. Every result goes to the store, so the
page can be closed or reloaded during the work. A script only runs for real in a test run, on a
copy of the timeline (testrun.py), or in a real run that a person has confirmed (realrun.py).
"""

import json
import sys
import time
import traceback
from queue import Queue
from threading import Lock, Thread

from .api_index import index_state, load_index
from .cancel import Cancelled, Token
from .config import LOCAL
from .memory import make_room, room_for_model
from .ollama import ModelError, chat, unload
from .station import (
    Preview, RealRun, TestRun, closed, delete_copy, finish_real_run, finish_run, prepare, real_run,
    run_preview, test_run, undo_run,
)
from .store import (
    CANCELLED, DELETE, DELETED, DONE, ERROR, FAILED, FINISH, GONE, INTERRUPTED, NO_PREVIEW,
    PREPARE, PREVIEWING, QUESTION, QUEUED, READY, REFUSED, RUN, RUNNING, THERE, UNDO, UNDONE,
    WAITING, WRITING, now, resting,
)
from .writer import ACCEPTED, write_script

STOP = None
SAVE_EVERY = 1  # seconds, during a script that makes many changes
CLOSE_WAIT = 5  # seconds
FRESH = 5  # seconds during which the answer of Resolve to a job is still true
TEST_WAIT = 150  # seconds, so that a test can go back to the original timeline


class Jobs:
    """Everything after store is only changed by the tests."""

    def __init__(self, config, store, ask=chat, preview=run_preview, test=test_run,
                 finish=finish_run, delete=delete_copy, prepare=prepare, real=real_run,
                 finish_real=finish_real_run, undo=undo_run):
        self.config, self.store = config, store
        self.ask, self.preview = ask, preview
        self.test, self.finish, self.delete = test, finish, delete
        self.prepare, self.real, self.finish_real, self.undo = prepare, real, finish_real, undo
        if config.station != LOCAL:  # whatever a page asks
            self.preview = self.test = self.finish = self.delete = closed
            self.prepare = self.real = self.finish_real = self.undo = closed
        self.unpreviewed = {}  # the requests to write only, and why
        self.queue = Queue()
        self.lock = Lock()
        self.current, self.token = None, None  # current: a request, or ("run", number)
        self.closing = False
        self.answer, self.answer_time = None, None  # of Resolve, to the last job
        self.thread = Thread(target=self._work, daemon=True)
        self.thread.start()

    def add(self, number, no_preview=""):
        """The request must already be QUEUED. no_preview: why its author cannot have one here."""
        if no_preview:
            self.unpreviewed[number] = no_preview
        else:
            self.unpreviewed.pop(number, None)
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

    def add_run(self, number):
        """A preview for the TD inbox or the library. It must already be QUEUED."""
        self.queue.put(("run", number))

    def cancel_run(self, number):
        with self.lock:
            if self.current == ("run", number):
                self.token.cancel()
            else:
                self.store.move_run(number, [QUEUED], CANCELLED, error="cancelled")

    def add_test(self, number):
        """A test run, its way back, or the deletion of its copy. It must already be QUEUED."""
        self.queue.put(("test", number))

    def cancel_test(self, number):
        """The work then goes back to the original timeline by itself."""
        with self.lock:
            if self.current == ("test", number):
                self.token.cancel()
            else:
                self.store.move_test(number, [QUEUED], FAILED, error="cancelled")

    def add_real(self, number):
        """A step of a real run: its preview, the run, the comparison or the undo."""
        self.queue.put(("real", number))

    def cancel_real(self, number):
        """During the run, it stops between two subclips. What was added is then compared."""
        with self.lock:
            if self.current == ("real", number):
                self.token.cancel()
            else:
                self.store.move_real(number, [QUEUED], FAILED, error="cancelled")

    def _heard(self, preview):
        """Keep what Resolve just answered, so that the page does not have to ask it again."""
        self.answer, self.answer_time = preview, time.monotonic()

    def last_answer(self, since=None):
        """The answer of Resolve to the last job, as a Preview, or None if it is too old."""
        if self.answer is None:
            return None
        oldest = time.monotonic() - FRESH if since is None else since
        return self.answer if self.answer_time >= oldest else None

    @property
    def testing(self):
        return isinstance(self.current, tuple) and self.current[0] in ("test", "real")

    @property
    def busy(self):
        return self.current is not None or not self.queue.empty()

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
        self.thread.join(timeout=TEST_WAIT if self.testing else CLOSE_WAIT)

    def _work(self):
        while True:
            number = self.queue.get()
            if number is STOP or self.closing:
                return
            if isinstance(number, tuple):
                {"test": self._work_test, "real": self._work_real,
                 "run": self._work_run}[number[0]](number)
                continue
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
                if self.config.postflow and stage == WRITING:
                    self._free_model()
                with self.lock:
                    self.current, self.token = None, None

    def _free_model(self):
        """The server also does other work: the model does not stay in its memory."""
        try:
            unload(self.config)
        except ModelError as error:  # Ollama also unloads it by itself, after a few minutes
            print(f"The model is still in memory: {error}", file=sys.stderr, flush=True)

    def _work_run(self, key):
        number = key[1]
        with self.lock:
            if not self.store.move_run(number, [QUEUED], PREVIEWING):
                return  # cancelled while it was waiting
            self.current, self.token = key, Token()

        def stop(status, error, detail=""):
            self.store.move_run(number, [PREVIEWING], status, error=error, error_detail=detail)

        try:
            with self.token.active():
                index = load_index(self.config)
                if index_state(self.config, index) == "missing":
                    stop(FAILED, "index_missing")
                    return
                row = self.store.run(number)
                preview = self._ask_resolve(index, self.store.script(row["script_id"]),
                                            row["text"])
            if preview.usable:
                self.store.move_run(number, [PREVIEWING], DONE,
                                    preview_id=self.store.add_preview(row["script_id"], preview))
            else:
                stop(FAILED, problem(preview), preview.detail)
        except Cancelled:
            stop(CANCELLED, "cancelled")
        except Exception as error:  # the page must not wait forever
            traceback.print_exc(file=sys.stderr)
            stop(FAILED, "unexpected", f"{type(error).__name__}: {error}")
        finally:
            with self.lock:
                self.current, self.token = None, None

    # --- Test runs -----------------------------------------------------------------------

    def _work_test(self, key):
        number = key[1]
        with self.lock:
            row = self.store.test(number)
            if not self.store.move_test(number, [QUEUED], RUNNING, error="", error_detail="",
                                        phase="", done=0, total=0, question=""):
                return  # cancelled while it was waiting
            self.current, self.token = key, Token()
        run = load_test(row)
        try:
            index = load_index(self.config)
            if self.config.postflow and row["action"] == RUN \
                    and not self.store.is_approved(row["script_id"]):  # withdrawn while it waited
                self.store.move_test(number, [RUNNING], FAILED, error="not_approved")
            elif index_state(self.config, index) == "missing":
                self.store.move_test(number, [RUNNING], FAILED if row["action"] == RUN else DONE,
                                     error="index_missing")
            elif row["action"] == DELETE:
                self._delete_copy(row, run, index)
            else:
                if row["action"] == RUN and not self._room(row):
                    return
                saver = Saver(self.store, number)
                if row["action"] == FINISH:
                    self.finish(self.config, index, run, saver)
                else:
                    with self.token.active():
                        run = self.test(self.config, index, self.store.script(row["script_id"]),
                                        row["text"], saver)
                        if run.project_id:
                            self._heard(Preview("", "", project_id=run.project_id))
                saver.save(run)
                stuck = run.duplicating and run.result is None
                self.store.move_test(number, [RUNNING], INTERRUPTED if stuck else DONE,
                                     **({} if stuck else {"before": ""}))
        except Exception as error:  # the page must not wait forever
            traceback.print_exc(file=sys.stderr)
            copied = self.store.test(number)["copy"]
            self.store.move_test(
                number, [RUNNING], DONE if row["action"] == DELETE else
                INTERRUPTED if copied else FAILED,
                error="unexpected", error_detail=f"{type(error).__name__}: {error}")
        finally:
            with self.lock:
                self.current, self.token = None, None

    def _room(self, row):
        """Unload the model. Return False if the test must not start now: nothing was changed."""
        number = row["id"]
        self.store.move_test(number, [RUNNING], RUNNING, phase="freeing")
        try:
            with self.token.active():
                low = make_room(self.config)
                self.token.check()
        except Cancelled:
            self.store.move_test(number, [RUNNING], FAILED, error="cancelled")
            return False
        if low is None or (row["question"] and json.loads(row["question"]).get("low_memory")):
            return True
        self.store.move_test(number, [RUNNING], FAILED, error="low_memory", error_detail=str(low))
        return False

    def _delete_copy(self, row, run, index):
        """The person has confirmed. If the copy was edited since the test, ask again."""
        question = json.loads(row["question"]) if row["question"] else {}
        answer = self.delete(self.config, index, run, question.get("accepted"))
        values = {"question": ""}
        if answer["status"] == "edited":
            values["question"] = json.dumps({**answer, "accepted": None})
        elif answer["status"] == "failed":
            values.update(error=answer["code"], error_detail=answer["detail"])
        else:
            values.update(copy=DELETED if answer["status"] == "deleted" else GONE,
                          copy_time=now(), copy_by=question.get("by", ""))
            if answer["status"] == "deleted":
                run.deletion = {"usage": answer["usage"], "playhead": answer["playhead"]}
                values["data"] = json.dumps({**vars(run), "before": None}, default=str)
            if not answer.get("others_kept", True):
                values["error"] = "others_missing"
        self.store.move_test(row["id"], [RUNNING], DONE, **values)

    # --- Real runs -----------------------------------------------------------------------

    def _work_real(self, key):
        number = key[1]
        with self.lock:
            row = self.store.real(number)
            if not self.store.move_real(number, [QUEUED], RUNNING, error="", error_detail="",
                                        phase="", done=0, total=0, question=""):
                return  # cancelled while it was waiting
            self.current, self.token = key, Token()
        action = row["action"]

        def stop(status, error="", detail=""):
            self.store.move_real(number, [RUNNING], status, error=error, error_detail=detail)
        try:
            index = load_index(self.config)
            if index_state(self.config, index) == "missing":
                stop(FAILED if action in (PREPARE, RUN) else DONE if action == UNDO
                     else INTERRUPTED, "index_missing")
            elif action in (PREPARE, RUN) and not self.store.is_current(row):
                stop(FAILED, "old_version")
            elif action == PREPARE:
                self._prepare(row, index)
            elif action == UNDO:
                self._undo(row, load_real(row), index)
            else:
                run, saver = load_real(row), RealSaver(self.store, number)
                if action == FINISH:
                    self.finish_real(self.config, index, run, saver)
                else:
                    with self.token.active():
                        self.real(self.config, index, self.store.script(row["script_id"]), run,
                                  saver)
                    self._heard(Preview("", "", project_id=run.project_id))
                saver.save(run)
                stuck = run.changed and run.result is None
                self.store.move_real(number, [RUNNING], INTERRUPTED if stuck else DONE,
                                     **({} if stuck else {"before": ""}))
        except Cancelled:
            stop(FAILED, "cancelled")
        except Exception as error:  # the page must not wait forever
            traceback.print_exc(file=sys.stderr)
            changed = self.store.real(number)["changed"]
            stop(DONE if action == UNDO else INTERRUPTED if changed else FAILED,
                 "unexpected", f"{type(error).__name__}: {error}")
        finally:
            with self.lock:
                self.current, self.token = None, None

    def _prepare(self, row, index):
        """The new preview that the person must confirm."""
        number, saver = row["id"], RealSaver(self.store, row["id"])
        self.store.move_real(number, [RUNNING], RUNNING, phase="freeing")
        with self.token.active():
            low = make_room(self.config)
            self.token.check()
            run = self.prepare(self.config, index, self.store.script(row["script_id"]),
                               row["text"], saver)
        if run.cancelled:
            raise Cancelled
        if run.project_id:
            self._heard(Preview(**run.preview))
        saver.save(run)
        self.store.move_real(number, [RUNNING], WAITING if run.ready else DONE,
                             low_memory="" if low is None else str(low))

    def _undo(self, row, run, index):
        """The person has confirmed. If something was edited since the run, ask again."""
        number = row["id"]
        question = json.loads(row["question"]) if row["question"] else {}

        def progress(run, done, total):
            self.store.move_real(number, [RUNNING], RUNNING, phase=run.phase, done=done,
                                 total=total)
        answer = self.undo(self.config, index, run, question.get("accepted"), progress)
        status, values = answer["status"], {}
        if status in ("used", "edited"):
            values["question"] = json.dumps(answer)
        elif status == "failed":
            values.update(error=answer["code"], error_detail=answer["detail"])
        elif status == "undone" and answer["undone"]["left"]:
            values.update(error="undo_left", error_detail=str(len(answer["undone"]["left"])))
        else:
            values.update(undone=UNDONE if status == "undone" else GONE, undone_time=now(),
                          undone_by=question.get("by", ""))
            run.undone = answer.get("undone")
            values["data"] = json.dumps({**vars(run), "before": None}, default=str)
        self.store.move_real(number, [RUNNING], DONE, **values)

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
        why = self.unpreviewed.pop(number, "")
        if script_id and why:
            self.store.move(number, [PREVIEWING], NO_PREVIEW, error=why)
        elif script_id:
            self._preview(row, script_id, index)

    def _write(self, row, index):
        """Return the number of the accepted script, or None."""
        number, token = row["id"], self.token
        if self.config.postflow:
            room_for_model(self.config)

        def progress(attempt):
            token.check()
            self.store.move(number, [WRITING], WRITING, attempt=attempt)

        result = write_script(self.config, index, row["text"], row["clip"], self.ask, progress,
                              self.store.examples())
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

    def _ask_resolve(self, index, source, request):
        """Make a preview, without the model in memory: Resolve could not answer in time."""
        make_room(self.config)  # low memory does not stop it: a preview changes nothing
        preview = self.preview(self.config, index, source, request)
        self.token.check()
        if not preview.refusals:
            self._heard(preview)
        return preview

    def _preview(self, row, script_id, index):
        source = self.store.script(script_id)
        preview = self._ask_resolve(index, source, row["text"])
        if preview.usable:
            self.store.move(row["id"], [PREVIEWING], READY,
                            preview_id=self.store.add_preview(script_id, preview))
            return
        # An older preview is not kept: the page would show it as if it were the answer.
        self.store.move(row["id"], [PREVIEWING], NO_PREVIEW, preview_id=None,
                        error=problem(preview), error_detail=preview.detail)


def problem(preview):
    """Why a preview is not usable: a key of the interface text."""
    return preview.failed or ("checker_changed" if preview.refusals else
                              "timed_out" if preview.timed_out else "no_project")


def load_test(row):
    """The saved TestRun, or None if it had not started."""
    if not row["data"]:
        return None
    run = TestRun(**json.loads(row["data"]))
    if row["before"]:
        run.before = json.loads(row["before"])
    return run


def load_real(row):
    """The saved RealRun, or None if there is none yet."""
    if not row["data"]:
        return None
    run = RealRun(**json.loads(row["data"]))
    if row["before"]:
        run.before = json.loads(row["before"])
    return run


class RealSaver:
    """Saves a real run as it advances, so that what it added can always be found again."""

    def __init__(self, store, number):
        self.store, self.number = store, number
        self.state, self.time, self.has_before = None, 0, False

    def __call__(self, run, done, total):
        self.store.move_real(self.number, [RUNNING], RUNNING, phase=run.phase, done=done,
                             total=total)
        moment, state = time.monotonic(), (run.phase, run.changed, run.bin_id)
        # The first change is saved at once: from here, there is something to undo.
        if state != self.state or moment - self.time >= SAVE_EVERY:
            self.state, self.time = state, moment
            self.save(run)

    def save(self, run):
        values = {name: getattr(run, name) for name in ("project", "project_id", "timeline")}
        if run.before is not None and not self.has_before:
            values["before"], self.has_before = json.dumps(run.before), True
        data = {**vars(run), "before": None}
        self.store.move_real(self.number, [RUNNING], RUNNING, changed=int(run.changed),
                             added=len(run.clips), bin_name=run.bin_name,
                             data=json.dumps(data, default=str), **values)


class Saver:
    """Saves a test run as it advances, so that a stop of the program loses nothing important."""

    def __init__(self, store, number):
        self.store, self.number = store, number
        self.phase, self.time, self.has_before, self.copying = None, 0, False, False

    def __call__(self, run, done, total):
        values = {"phase": run.phase, "done": done, "total": total}
        self.store.move_test(self.number, [RUNNING], RUNNING, **values)
        moment = time.monotonic()
        # The order to copy the timeline is saved at once: from here, there is something to undo.
        if (run.phase, run.duplicating) != (self.phase, self.copying) \
                or moment - self.time >= SAVE_EVERY:
            self.phase, self.copying, self.time = run.phase, run.duplicating, moment
            self.save(run)

    def save(self, run):
        values = {name: getattr(run, name)
                  for name in ("project", "project_id", "timeline", "copy_name")}
        if run.duplicating:
            values["copy"] = THERE if run.has_copy else ""
        if run.before is not None and not self.has_before:
            values["before"], self.has_before = json.dumps(run.before), True
        data = {**vars(run), "before": None}
        self.store.move_test(self.number, [RUNNING], RUNNING, data=json.dumps(data, default=str),
                             **values)
