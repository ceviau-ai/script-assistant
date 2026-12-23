"""A real run: an approved script adds things to the open project. See realrun_rules.py.

    1. prepare(): a new preview, which must be complete, and only use the "adds only" list
    2. the person reads it and confirms
    3. real_run(): the preview is made again. If anything is different, nothing is run
    4. read everything, run the script, and stop at the first call that was not confirmed
    5. always open the earlier bin again, read everything again, and compare

undo_run() removes what one run added. The project is never saved.
"""

import json
import sys
from dataclasses import dataclass, field

from .cancel import Cancelled, shielded
from .checker import check_script
from .preview import CHILD as PREVIEW_CHILD
from .preview import Preview, module_paths, now, run_preview
from .realrun_compare import (
    check_made, compare_added, compare_undone, find_unsure, own_values,
)
from .realrun_rules import (
    adds_something, call_of, digest, refused_in_code, refused_in_preview,
)
from .testrun import _safe, run_child

CHILD = (sys.executable, "-m", "script_assistant.realrun_child")
# Seconds for each phase. Reading a large project takes time, and changes nothing.
LIMITS = {"reading": 600, "running": 600, "returning": 120, "comparing": 600, "checking": 600,
          "undoing": 300}


@dataclass
class RealRun:
    """Everything that is known about one real run. It is saved as it is after each phase."""
    request: str
    at: str
    refusals: list = field(default_factory=list)  # of the checker: [{"line", "reason"}]
    blocked: list = field(default_factory=list)  # functions refused in a real run
    preview: dict = None  # what the person confirms, as the values of a Preview
    digest: str = ""  # of that preview
    failed: str = ""  # a key of realrun_text.FAILED
    detail: str = ""
    phase: str = ""
    project: str = None
    project_id: str = None
    timeline: str = None
    timeline_id: str = None
    before: dict = None
    known: list = field(default_factory=list)  # the bins and clips that were there before
    folder: str = None  # the bin that was open
    changes: list = field(default_factory=list)  # with "state": sent, done, refused or error
    bin_id: str = None  # the new bin
    clips: list = field(default_factory=list)  # the new subclips, as Resolve describes them
    said: list = field(default_factory=list)
    stop: dict = None
    crash: dict = None
    exit: dict = None
    timed_out: str = ""  # the phase that took too long
    cancelled: bool = False
    finished: bool = False  # the script reached its end
    back: bool = None  # is the earlier bin open again?
    result: dict = None  # the comparison, or None if it could not be made
    values: dict = None  # of the bin and the subclips after the run: did someone edit them since?
    undone: dict = None  # what was checked after an Undo

    @property
    def ready(self):
        """The preview can be confirmed."""
        return bool(self.digest) and not self.failed

    @property
    def changed(self):
        """Something was sent to Resolve, so there may be something to undo."""
        return bool(self.changes)

    @property
    def bin_name(self):
        first = ((self.preview or {}).get("changes") or [{"name": ""}])[0]
        return first["args"][1].get("value") or "" if first["name"] == "AddSubFolder" else ""

    @property
    def can_undo(self):
        return self.result is not None and self.bin_id is not None and self.undone is None


def _text(source):
    text = source.decode("utf-8", "replace") if isinstance(source, bytes) else source
    return text.lstrip("\ufeff")


def _look(config, index, run, source, progress, throwaway, only_project, child):
    """Make a preview and apply the rules. Return (values of the Preview, digest) or None."""
    run.phase = "previewing"
    progress(run, 0, 0)
    preview = run_preview(config, index, source, run.request, only_project=only_project,
                          child=child, progress=lambda reads: progress(run, reads, 0))
    values = json.loads(json.dumps(vars(preview), default=str))
    if preview.incomplete or not preview.usable or preview.sent_changes:
        run.preview, run.failed = values, "preview"
    elif preview.timeline_id is None:
        run.preview, run.failed = values, "no_timeline"
    elif preview.exit:  # for example, no In or Out: the script says why
        run.preview, run.failed = values, "script_stopped"
    elif not preview.changes:
        run.preview, run.failed = values, "nothing"
    else:
        run.blocked = refused_in_preview(preview.changes, preview.coverage, throwaway)
        if run.blocked:
            run.preview, run.failed = values, "blocked"
    return None if run.failed else (values, digest(Preview(**values)))


def _check(run, source, index, throwaway):
    run.refusals = [{"line": refusal.line, "reason": refusal.reason}
                    for refusal in check_script(source, index)]
    run.blocked = [] if run.refusals else refused_in_code(source, index, throwaway)
    run.failed = "refused" if run.refusals else "blocked" if run.blocked else \
        "" if adds_something(source) else "nothing"
    return not run.failed


def prepare(config, index, source, request, progress=lambda run, done, total: None,
            throwaway=False, only_project=None, preview_child=PREVIEW_CHILD):
    """What the person has to confirm. Nothing is changed in Resolve."""
    run, source = RealRun(request, now()), _text(source)
    if not _check(run, source, index, throwaway):
        return run
    try:
        found = _look(config, index, run, source, _safe(progress), throwaway, only_project,
                      preview_child)
    except Cancelled:
        run.cancelled = True
        return run
    if found:
        run.preview, run.digest = found
    for name in ("project", "project_id", "timeline", "timeline_id"):
        setattr(run, name, run.preview[name])
    return run


def real_run(config, index, source, run, progress=lambda run, done, total: None,
             throwaway=False, only_project=None, child=CHILD, preview_child=PREVIEW_CHILD,
             limits=LIMITS):
    """Run it for real. run comes from prepare(), and the person has confirmed it.

    A cancel never raises here: the run says what was added.
    """
    progress, source = _safe(progress), _text(source)
    if not run.ready or run.changed or run.finished:
        raise ValueError("this run was not prepared, or was already made")
    if not _check(run, source, index, throwaway):
        return run
    try:
        found = _look(config, index, run, source, progress, throwaway, only_project,
                      preview_child)
    except Cancelled:
        run.cancelled = True
        return run
    if not found:
        return run
    if found[1] != run.digest:
        run.failed = "different"
        return run

    common = {"index": index, "throwaway": throwaway, "only_project": only_project,
              "project_id": run.project_id, "timeline_id": run.timeline_id,
              **module_paths(config)}
    try:
        outcome = run_child(
            {"kind": "run", "source": source, "calls": list(map(call_of, run.preview["changes"])),
             **common}, child, limits, lambda event: add_event(run, event, progress), "reading")
        if outcome.timed_out:
            run.timed_out = run.phase
        elif not (run.finished or run.stop or run.failed):
            run.failed, run.detail = "ended", outcome.errors
    except Cancelled:
        run.cancelled = True
    except Exception as error:  # whatever happened, look at what was added below
        run.failed, run.detail = "unexpected", f"{type(error).__name__}: {error}"
    if run.stop and run.stop["code"] == "cancelled":
        run.cancelled, run.stop = not run.timed_out, None
    if run.changed:
        finish_run(config, index, run, progress, child, limits, common)
    return run


def finish_run(config, index, run, progress=lambda run, done, total: None, child=CHILD,
               limits=LIMITS, common=None):
    """Open the earlier bin again and compare. Also used after a stop of the program."""
    progress = _safe(progress)
    common = common or {"index": index, "project_id": run.project_id,
                        "timeline_id": run.timeline_id, **module_paths(config)}
    run.phase, run.back = "returning", False
    after = {}

    def receive(event):
        kind = event["kind"]
        if kind == "back":
            run.back = event["ok"]
        elif kind == "after":
            after["rest"] = event["snapshot"]
        elif kind == "end":
            after["ended"] = True
        elif kind == "failed":
            after["failed"] = event["code"]
        elif kind == "phase":
            run.phase = event["phase"]
        progress(run, event.get("done", 0), event.get("total", 0))

    with shielded():  # a cancel must not prevent the comparison
        progress(run, 0, 0)
        run_child({"kind": "finish", **common, "folder": run.folder, "known": run.known},
                  child, limits, receive, "returning")
    if after.get("ended") and "rest" in after:
        compare(run, after["rest"])
        run.before = None  # the large snapshot is not needed any more
    elif after.get("failed"):
        run.detail = after["failed"]


def compare(run, rest):
    """Everything that the report and the Undo need, from the snapshots."""
    find_unsure(run, rest)
    clips = [clip["id"] for clip in run.clips]
    found = compare_added(run.before, rest, run.bin_id, clips)
    names = {**rest["names"], **run.before["names"]}
    run.result = {
        "rest": found, "names": _named(names, found),
        "made": check_made(run.changes, run.clips),
        "missing": len(run.preview["changes"]) - sum(
            change["state"] == "done" for change in run.changes)}
    run.values = own_values(rest, run.bin_id, clips)


def _named(names, found):
    used = {change["id"] for change in found["changes"] + found["usage"]}
    used |= {names[number]["timeline"] for number in used if "timeline" in names.get(number, {})}
    return {number: name for number, name in names.items() if number in used}


def undo_run(config, index, run, accepted=None, progress=lambda run, done, total: None,
             child=CHILD, limits=LIMITS):
    """Remove what this run added, and nothing else. Return {"status": ...}.

    undone, gone (nothing of it is left), used (some subclips are in a timeline: "clips"),
    edited (with a digest: ask again, then pass it as accepted), or failed (with a code).
    """
    progress = _safe(progress)
    answer = {"status": "failed", "code": "ended", "detail": ""}
    clips = [clip["id"] for clip in run.clips]
    start = {}

    def receive(event):
        kind = event["kind"]
        if kind in ("gone", "used", "edited"):
            answer.update(status=kind, code="", **{key: value for key, value in event.items()
                                                   if key != "kind"})
        elif kind == "undoing":
            start["before"] = event["snapshot"]
        elif kind == "undone":
            found = compare_undone(start["before"], event["snapshot"], run.bin_id, clips,
                                   event["kept"])
            names = {**event["snapshot"]["names"], **start["before"]["names"]}
            answer.update(status="undone", code="", undone={
                **found, "kept": event["kept"], "names": _named(names, found["rest"])})
        elif kind in ("failed", "stop"):
            answer.update(status="failed", code=event["code"], detail=event.get("detail", ""))
        elif kind == "phase":
            run.phase = event["phase"]
        progress(run, event.get("done", 0), event.get("total", 0))

    with shielded():  # it is not cancelled halfway
        outcome = run_child({
            "kind": "undo", "index": index, "project_id": run.project_id,
            "timeline_id": run.timeline_id, "bin": run.bin_id, "clips": clips,
            "known": run.known, "values": run.values, "accepted": accepted,
            **module_paths(config),
        }, child, limits, receive, "checking")
    if answer["status"] == "failed" and answer["code"] == "ended":
        # Once the deletion was asked, "nothing was changed" would be false.
        answer["code"] = "undo_unknown" if start else \
            "timed_out" if outcome.timed_out else "ended"
        answer["detail"] = outcome.errors
    return answer


def add_event(run, event, progress):
    """Add what the process says to the run."""
    kind = event["kind"]
    if kind == "phase":
        run.phase = event["phase"]
    elif kind == "before":
        run.before = event["snapshot"]
        run.known = sorted(number for number, entry in run.before["names"].items()
                           if entry["type"] in ("Folder", "MediaPoolItem"))
        run.folder = next((value for key, value in run.before["values"].items()
                           if key.startswith("pool|") and key.endswith("|GetCurrentFolder")), None)
    elif kind == "change":
        run.changes.append(event)
    elif kind == "result":
        run.changes[event["number"]].update(state=event["state"], text=event.get("text", ""))
    elif kind == "bin":
        run.bin_id = event["id"]
    elif kind == "clips":
        run.clips += event["clips"]
    elif kind == "says":
        run.said.append(event["text"])
    elif kind in ("stop", "crash", "exit"):
        setattr(run, kind, event)
    elif kind == "failed":
        run.failed, run.detail = event["code"], event.get("detail", "")
    elif kind == "end":
        run.finished = True
    if kind not in ("start", "says", "bin", "clips"):
        running = run.phase == "running"
        progress(run, len(run.changes) if running else event.get("done", 0),
                 len(run.preview["changes"]) if running else event.get("total", 0))
