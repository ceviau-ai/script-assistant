"""A test run: run a script for real, on a copy of the timeline.

    1. check the script, and refuse what a copy does not protect
    2. make a new preview, which must be complete
    3. read everything, duplicate the timeline, run the script on the copy
    4. always go back to the original timeline, read everything again, and compare

Steps 3 and 4 are separate processes (testrun_child.py), so step 4 also runs when the script
stopped, was cancelled or took too long. The project is never saved.
"""

import json
import subprocess
import sys
import tempfile
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from threading import Lock, Thread

from .cancel import Cancelled, shielded, stoppable
from .checker import check_script
from .preview import CHILD as PREVIEW_CHILD
from .preview import TIME_LIMIT, Preview, module_paths, now, run_preview
from .testrun_compare import (
    compare_calls, compare_copy, compare_rest, higher_usage, linked_clips, reads_changed, same_clips,
    timeline_ids,
)
from .testrun_rules import CANDIDATES, refused_in_code, refused_in_preview

CHILD = (sys.executable, "-m", "script_assistant.testrun_child")
# Seconds for each phase. Reading a large project takes time, and changes nothing.
LIMITS = {"previewing": TIME_LIMIT, "reading": 600, "copying": 600, "running": 120,
          "returning": 120, "comparing": 600, "deleting": 600}
GRACE = 10  # seconds for a change that has started to end by itself, before the process is killed


@dataclass
class TestRun:
    """Everything that is known about one test. It is saved as it is after each phase."""
    __test__ = False  # not a test of this project

    request: str
    at: str
    refusals: list = field(default_factory=list)  # of the checker: [{"line", "reason"}]
    blocked: list = field(default_factory=list)  # functions refused in a test run
    preview: dict = None  # the new preview, as the values of a Preview
    failed: str = ""  # a key of testrun_text.FAILED
    detail: str = ""
    phase: str = ""
    project: str = None
    project_id: str = None
    timeline: str = None
    timeline_id: str = None
    place: dict = field(default_factory=dict)
    times: dict = field(default_factory=dict)  # when each phase started, and "copied"
    copy_name: str = ""
    copy_id: str = None
    duplicating: bool = False  # the order to duplicate was sent: there may be a copy
    before: dict = None
    # The copy, open and closed, before the script and after it. See read_copy().
    copy_before: dict = None
    copy_closed: dict = None
    copy_open: dict = None  # None if the script was stopped
    copy_after: dict = None  # closed
    changes: list = field(default_factory=list)  # with "state": sent, done, refused or error
    said: list = field(default_factory=list)
    stop: dict = None
    crash: dict = None
    exit: dict = None
    moved: bool = False  # someone opened another timeline or project during the script
    timed_out: str = ""  # the phase that took too long
    cancelled: bool = False
    finished: bool = False  # the script reached its end
    back: bool = None  # is the original timeline open again? None: it was never left
    playhead: dict = None  # of the original, once it is open again: see put_playhead()
    result: dict = None  # the comparison, or None if it could not be made
    deletion: dict = None  # what was checked after the copy was deleted: "usage" and "playhead"

    @property
    def ran(self):
        return self.copy_closed is not None

    @property
    def has_copy(self):
        """There is a copy in the project, or there may be one."""
        return self.duplicating and (self.copy_id is not None or self.result is None)


def copy_name(timeline, time=None):
    return f"{timeline} TEST {(time or datetime.now()).strftime('%Y-%m-%d %H.%M.%S')}"


def test_run(config, index, source, request, progress=lambda run, done, total: None,
             throwaway=False, only_project=None, child=CHILD, preview_child=PREVIEW_CHILD,
             limits=LIMITS):
    """Run the script on a copy. progress is called with the TestRun when something changes.

    A cancel never raises here: the run says what was done, once Resolve is back on the original.
    """
    progress = _safe(progress)
    run = TestRun(request, now())
    text = source.decode("utf-8", "replace") if isinstance(source, bytes) else source
    text = text.lstrip("\ufeff")
    run.refusals = [{"line": refusal.line, "reason": refusal.reason}
                    for refusal in check_script(text, index)]
    if run.refusals:
        run.failed = "refused"
        return run
    run.blocked = refused_in_code(text, index, throwaway)
    if run.blocked:
        run.failed = "blocked"
        return run
    try:
        run.phase = "previewing"
        progress(run, 0, 0)
        preview = run_preview(config, index, text, request, limits["previewing"],
                              only_project=only_project, child=preview_child)
    except Cancelled:
        run.cancelled = True
        return run
    run.preview = json.loads(json.dumps(vars(preview), default=str))
    for name in ("project", "project_id", "timeline", "timeline_id", "place"):
        setattr(run, name, getattr(preview, name))
    if preview.incomplete or not preview.usable or preview.sent_changes:
        run.failed = "preview"
        return run
    if preview.timeline_id is None:
        run.failed = "no_timeline"
        return run
    run.blocked = refused_in_preview(preview.changes, preview.timeline_id, throwaway)
    if run.blocked:
        run.failed = "blocked"
        return run

    run.copy_name = copy_name(preview.timeline)
    common = {"index": index, "throwaway": throwaway, "only_project": only_project,
              "project_id": run.project_id, "timeline_id": run.timeline_id,
              "copy_name": run.copy_name, **module_paths(config)}
    try:
        outcome = run_child({"kind": "run", "source": text, **common}, child, limits,
                            lambda event: add_event(run, event, progress), "reading")
        if outcome.timed_out:
            run.timed_out = run.phase
        elif not (run.finished or run.stop or run.failed or run.cancelled):
            run.failed, run.detail = "ended", outcome.errors
    except Cancelled:
        run.cancelled = True
    except Exception as error:  # whatever happened, go back to the original below
        run.failed, run.detail = "unexpected", f"{type(error).__name__}: {error}"
    if run.stop and run.stop["code"] == "cancelled":
        run.cancelled, run.stop = not run.timed_out, None
    if run.duplicating:
        finish_run(config, index, run, progress, child, limits, common)
    return run


def _safe(progress):
    """Showing or saving the progress must never prevent the way back to the original."""
    def show(run, done, total):
        try:
            progress(run, done, total)
        except Exception:
            traceback.print_exc(file=sys.stderr)
    return show


def finish_run(config, index, run, progress=lambda run, done, total: None, child=CHILD,
               limits=LIMITS, common=None):
    """Go back to the original timeline and compare. Also used after a stop of the program."""
    progress = _safe(progress)
    common = common or {"index": index, "copy_name": run.copy_name, "project_id": run.project_id,
                        "timeline_id": run.timeline_id, **module_paths(config)}
    run.phase, run.back = "returning", False
    after = {}

    def receive(event):
        kind = event["kind"]
        if kind == "back":
            run.back, run.playhead = event["ok"], event.get("playhead")
        elif kind == "copy":
            run.copy_id = event["id"]
        elif kind == "copy_after":
            run.copy_after = event["snapshot"]
        elif kind == "after":
            after["rest"] = event["snapshot"]
        elif kind == "end":
            after["ended"] = True
        elif kind == "failed":
            after["failed"] = event["code"]
        elif kind == "phase":
            run.phase = event["phase"]
        progress(run, event.get("done", 0), event.get("total", 0))

    with shielded():  # a cancel must not leave the copy open
        progress(run, 0, 0)
        run_child({"kind": "finish", **common, "copy_id": run.copy_id,
                   "known": sorted(timeline_ids(run.before)), "playhead": run.place["playhead"]},
                  child, limits, receive, "returning")
    if after.get("ended") and "rest" in after:
        run.result = compare(run, after["rest"])
        # The large snapshots are not needed any more. The copy's own is kept: it shows whether
        # someone edited the copy before it is deleted.
        run.before = None
        for name in ("copy_before", "copy_closed", "copy_open"):
            snapshot = getattr(run, name)
            setattr(run, name, snapshot and {**snapshot, "values": {}})
    elif after.get("failed"):
        run.detail = after["failed"]


def compare(run, rest):
    """Everything that the report needs, from the snapshots."""
    entry = run.copy_after and run.copy_after["values"].get(
        f"timeline|{run.copy_id}|GetMediaPoolItem")
    result = {"rest": compare_rest(run.before, rest, run.copy_id, entry, run.playhead),
              "copy": None,
              "names": {**rest["names"], **run.before["names"]}}
    used = {change["id"] for change in result["rest"]["changes"] + result["rest"]["usage"]}
    used |= {result["names"][number]["timeline"] for number in used
             if "timeline" in result["names"].get(number, {})}
    result["names"] = {number: name for number, name in result["names"].items() if number in used}
    first, last = same_state(run)
    if not (first and last):
        return result
    pairs = same_clips(run.before, run.timeline_id, first, run.copy_id) or {}
    copy = compare_copy(first, last, run.copy_id)
    done = [change for change in run.changes if change["state"] == "done"]
    unsure = [change for change in run.changes if change["state"] in ("sent", "error")]
    seen = reads_changed(copy)
    possible = frozenset().union(*(
        CANDIDATES[change["owner"], change["name"]].effects for change in done + unsure))
    calls = compare_calls(run.preview["changes"], done, pairs, run.timeline_id, run.copy_id)
    unseen = sorted({change["number"] for change in done
                     if not CANDIDATES[change["owner"], change["name"]].effects & seen})
    result.update(
        copy=copy, open=first["open"], calls=calls, linked=linked_clips(first, last),
        unexplained=sorted(seen - possible), unseen=unseen,
        matches=not (calls["missing"] or calls["extra"] or calls["other_order"] or unsure
                     or seen - possible))
    return result


def same_state(run):
    """The two readings of the copy to compare: both open if possible, or both closed."""
    if run.copy_before and run.copy_open and run.copy_before["open"] and run.copy_open["open"]:
        return run.copy_before, run.copy_open
    for first in (run.copy_closed, run.copy_before):  # it stays open if going back failed
        if first and run.copy_after and first["open"] is not None \
                and first["open"] == run.copy_after["open"]:
            return first, run.copy_after
    return None, None


def delete_copy(config, index, run, accepted=None, child=CHILD, limits=LIMITS):
    """Delete the copy of this test. Return {"status": ...}.

    deleted, gone (someone already deleted it), edited (with a digest: ask again, then pass it as
    accepted), or failed (with a code). deleted also has "usage", the clips whose usage count did
    not go back, and "playhead". Each is None if it could not be checked.
    """
    answer = {"status": "failed", "code": "ended", "detail": ""}

    def receive(event):
        kind = event["kind"]
        if kind in ("deleted", "gone", "edited"):
            answer.update(status=kind, **{key: value for key, value in event.items()
                                          if key != "kind"})
        elif kind == "usage":
            answer["usage"] = higher_usage(usage, event["usage"])
        elif kind == "playhead":
            answer["playhead"] = event["playhead"]
        elif kind in ("failed", "stop") and answer["status"] != "deleted":
            answer.update(status="failed", code=event["code"], detail=event.get("detail", ""))

    known = {run.timeline_id} | (timeline_ids(run.before) if run.before else set())
    usage = {change["id"]: change["old"] for change in run.result["rest"]["usage"]} \
        if run.result else {}
    with shielded():  # a deletion is not cancelled halfway
        outcome = run_child({
            "kind": "delete", "index": index, "project_id": run.project_id,
            "timeline_id": run.timeline_id, "copy_id": run.copy_id, "known": sorted(known),
            "copy_after": run.copy_after, "accepted": accepted, "usage": usage,
            **module_paths(config),
        }, child, limits, receive, "deleting")
    if answer["status"] == "failed" and answer["code"] == "ended":
        answer["code"] = "timed_out" if outcome.timed_out else "ended"
        answer["detail"] = outcome.errors
    if answer["status"] == "deleted":
        answer.update(code="", usage=answer.get("usage") if run.result else None,
                      playhead=answer.get("playhead"))
    if answer["status"] == "edited":
        after = answer.pop("snapshot")
        answer["changes"] = compare_copy(run.copy_after, after, run.copy_id) \
            if run.copy_after and run.copy_after["open"] == after["open"] else None
        answer["names"] = {**after["names"], **(run.copy_after or {"names": {}})["names"]}
    return answer


def add_event(run, event, progress):
    """Add what the process says to the run."""
    kind = event["kind"]
    if kind == "phase":
        run.phase = event["phase"]
        run.times.setdefault(run.phase, time.time())
    elif kind == "before":
        run.before = event["snapshot"]
    elif kind == "duplicating":
        run.duplicating = True
    elif kind == "copy":
        run.copy_id = event["id"]
        run.times["copied"] = time.time()
    elif kind in ("copy_before", "copy_closed", "copy_open"):
        setattr(run, kind, event["snapshot"])
    elif kind == "change":
        run.changes.append(event)
    elif kind == "result":
        run.changes[event["number"]].update(state=event["state"], text=event.get("text", ""))
    elif kind == "says":
        run.said.append(event["text"])
    elif kind in ("stop", "crash", "exit"):
        setattr(run, kind, event)
    elif kind == "moved":
        run.moved = True
    elif kind == "failed":
        run.failed, run.detail = event["code"], event.get("detail", "")
    elif kind == "end":
        run.finished = True
    if kind not in ("start", "says"):
        done = len(run.changes) if run.phase == "running" else event.get("done", 0)
        total = len(run.preview["changes"]) if run.phase == "running" else event.get("total", 0)
        progress(run, done, total)


# --- The process ----------------------------------------------------------------------


@dataclass
class Outcome:
    timed_out: bool = False
    errors: str = ""


class _Watch:
    """Ends a process: it asks first, so that a change that has started can end by itself."""

    def __init__(self, process, limits, phase):
        self.process, self.limits = process, limits
        self.lock = Lock()
        self.timed_out = self.asked = self.over = False
        self.start(phase)
        self.thread = Thread(target=self._look, daemon=True)
        self.thread.start()

    def start(self, phase):
        with self.lock:
            if not self.asked:
                self.deadline = time.monotonic() + self.limits[phase]

    def ask(self):
        """Also called by a cancel, from another thread."""
        with self.lock:
            if not self.asked:
                self.asked = True
                self.deadline = time.monotonic() + self.limits.get("grace", GRACE)
                self.process.terminate()

    def _look(self):
        while not self.over:
            if time.monotonic() > self.deadline:
                if self.asked:
                    self.process.kill()
                    return
                self.timed_out = True
                self.ask()
            time.sleep(0.05)


def run_child(job, child, limits, receive, phase):
    """Run one job in its own process, and give each of its events to receive()."""
    outcome = Outcome()
    with tempfile.TemporaryFile() as errors:
        # Its own session: Ctrl+C in the Terminal must not kill it in the middle of a change.
        process = subprocess.Popen(
            child, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
            cwd=Path(__file__).resolve().parent.parent, start_new_session=True)
        watch = _Watch(process, limits, phase)
        ended = False
        try:
            with stoppable(watch.ask):
                try:
                    process.stdin.write(json.dumps(job).encode("utf-8"))
                    process.stdin.close()
                except BrokenPipeError:
                    pass
                for line in process.stdout:
                    try:
                        event = json.loads(line)
                    except ValueError:  # cut when the process was killed
                        continue
                    if event["kind"] == "phase":
                        watch.start(event["phase"])
                    ended = ended or event["kind"] in ("end", "failed")
                    receive(event)
        finally:
            watch.over = True
            process.kill()
            process.wait()
            process.stdout.close()
            try:
                process.stdin.close()
            except OSError:  # the process was already gone
                pass
            errors.seek(0)
            outcome.timed_out = watch.timed_out and not ended
            outcome.errors = errors.read().decode("utf-8", "replace").strip()[-500:]
    return outcome
