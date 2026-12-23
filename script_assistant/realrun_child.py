"""The part of a real run that talks to Resolve, in its own process. Started by realrun.py.

Three jobs, each in a new process, so that a script that hangs cannot stop the next one:
    run      read everything, then run the script on the open project
    finish   open the earlier bin again, then read everything again
    undo     delete what this run added, and nothing else

The project is never saved, and no file is ever touched: DeleteClips only removes entries of the
Media Pool.
"""

from . import testrun_child
from .checker import check_script
from .preview_child import MAX_MESSAGE, MAX_MESSAGES, compile_script, make_globals, script_line
from .preview_gate import Thing
from .realrun_compare import described, edited, own_values, uses
from .realrun_rules import (
    ADD_CLIPS, ADDS_ONLY, NEW_BIN, OPEN_BIN, call_of, refused_in_code, whole_range,
)
from .snapshot import read_rest
from .testrun_child import RunGate, ticker
from .testrun_rules import THROWAWAY

# What the tool itself may change, for each job. The script never reaches these.
TOOL = {
    "run": set(),
    "finish": {OPEN_BIN},
    "undo": {OPEN_BIN, ("MediaPool", "DeleteClips"), ("MediaPool", "DeleteFolders")},
}


class AddGate(RunGate):
    """Sends the changes that the person confirmed, in the same order, and nothing else."""

    tools = TOOL

    def prepare(self, expected, known):
        """expected: the calls of the preview. known: every unique ID that was there before."""
        self.expected, self.known = expected, known
        self.bin = None

    def check_change(self, thing, name, args):
        key = (thing._owner, name)
        full_name = f"{thing._owner}.{name}"
        if key not in ADDS_ONLY or not (ADDS_ONLY[key] or self.throwaway):
            self.stop("not_allowed", change=full_name)
        if key == NEW_BIN:
            if self.bin is not None:
                self.stop("not_allowed", change=full_name)
            bins = self.look(args[0], "GetSubFolderList") or []
            if args[1] in [self.look(folder, "GetName") for folder in bins]:
                self.stop("bin_exists", name=args[1])
        elif self.bin is None or key == OPEN_BIN and self.id(args[0]) != self.bin:
            self.stop("other_bin", change=full_name)
        elif key == ADD_CLIPS:
            pool = self.look(self.project(), "GetMediaPool")
            folder = self.look(pool, "GetCurrentFolder")
            if folder is None or self.id(folder) != self.bin:
                self.stop("other_bin", change=full_name)

    def check_event(self, event):
        number = self.recorded
        if not all(map(whole_range, event.get("subclips", ()))) or number >= len(self.expected) \
                or call_of(event, self.bin) != self.expected[number]:
            self.stop("not_confirmed", change=f"{event['owner']}.{event['name']}")

    def check_result(self, thing, name, event, result):
        number = self.recorded - 1
        if (thing._owner, name) == NEW_BIN:
            if self.id(result) in self.known:
                self.stop("not_new", change=f"{thing._owner}.{name}")
            self.bin = self.id(result)
            self.emit({"kind": "bin", "id": self.bin})
        elif (thing._owner, name) == ADD_CLIPS:
            made = [item for item in result if isinstance(item, Thing)]
            ours = [item for item in made if self.id(item) not in self.known]
            self.emit({"kind": "clips", "number": number,
                       "clips": [made_clip(self, item, number) for item in ours]})
            self.known |= {self.id(item) for item in ours}
            if len(ours) != len(event["subclips"]) or len(made) != len(ours):
                self.stop("not_new", change=f"{thing._owner}.{name}")


def made_clip(gate, clip, number):
    """What Resolve says about a clip that it has just made, to compare with the preview."""
    found = gate.look(clip, "GetClipProperty")
    return described(gate.id(clip), number, gate.look(clip, "GetName"),
                     found if isinstance(found, dict) else {})


def run(job, gate, resolve, emit):
    def fail(code):
        emit({"kind": "failed", "code": code})

    expected = (job["project_id"], job["timeline_id"])
    if None in expected or gate.place != expected:
        return fail("place_changed")
    emit({"kind": "phase", "phase": "reading"})
    before = read_rest(gate, gate.project(), tick=ticker(emit))
    emit({"kind": "before", "snapshot": before})
    if gate.where() != expected:  # reading can take a while
        return fail("place_changed")
    gate.prepare(job["calls"], set(before["names"]))
    gate.home, gate.recorded = expected, 0
    messages = 0

    def say(text):
        nonlocal messages
        messages += 1
        if messages <= MAX_MESSAGES:
            emit({"kind": "says", "text": text[:MAX_MESSAGE]})

    emit({"kind": "phase", "phase": "running"})
    try:
        exec(compile_script(job["source"]), make_globals(resolve, say))
    except SystemExit as error:
        if error.code not in (None, 0):
            emit({"kind": "exit", "line": script_line(error), "text": str(error.code)[:MAX_MESSAGE]})
    except Exception as error:
        emit({"kind": "crash", "line": script_line(error),
              "text": f"{type(error).__name__}: {error}"[:MAX_MESSAGE]})
    emit({"kind": "end", **gate.counts()})


def all_bins(gate, pool):
    """{unique ID: (bin, the bin that contains it)}"""
    root = gate.look(pool, "GetRootFolder")
    found, todo = {}, [(root, None)] if root else []
    while todo:
        folder, parent = todo.pop()
        found[gate.id(folder)] = (folder, parent)
        todo += [(child, folder) for child in gate.look(folder, "GetSubFolderList") or []]
    return found


def finish(job, gate, resolve, emit):
    """Open the earlier bin again, if the new one is open. Then compare."""
    if gate.place[0] != job["project_id"]:
        emit({"kind": "failed", "code": "other_project"})
        return
    project = gate.project()
    pool = gate.look(project, "GetMediaPool")
    bins = all_bins(gate, pool)
    now = gate.look(pool, "GetCurrentFolder")
    # Only the run leaves the new bin open. Any other one was opened by the person since.
    if now is not None and gate.id(now) != job["folder"] and gate.id(now) not in job["known"] \
            and job["folder"] in bins:
        gate.act(pool, "SetCurrentFolder", bins[job["folder"]][0])
        now = gate.look(pool, "GetCurrentFolder")
    emit({"kind": "back", "ok": now is not None and gate.id(now) == job["folder"]})
    emit({"kind": "phase", "phase": "comparing"})
    emit({"kind": "after", "snapshot": read_rest(gate, project, tick=ticker(emit))})
    emit({"kind": "end", **gate.counts()})


def undo(job, gate, resolve, emit):
    """Delete the subclips of one run by their unique ID, then its bin if nothing else is in it."""
    def fail(code):
        emit({"kind": "failed", "code": code})

    bin_id, ours = job["bin"], set(job["clips"])
    if gate.place[0] != job["project_id"]:
        return fail("other_project")
    if not bin_id or ({bin_id} | ours) & set(job["known"]):  # it was there before the run
        return fail("not_ours")
    project = gate.project()
    emit({"kind": "phase", "phase": "checking"})
    before = read_rest(gate, project, tick=ticker(emit))
    ours &= set(before["names"])
    if bin_id not in before["names"] and not ours:
        emit({"kind": "gone"})
        return emit({"kind": "end", **gate.counts()})
    used = uses(before, ours)
    if used:
        emit({"kind": "used", "clips": used})
        return emit({"kind": "end", **gate.counts()})
    changes, state = edited(job["values"], own_values(before, bin_id, ours))
    if changes and job["accepted"] != state:
        emit({"kind": "edited", "digest": state, "changes": changes,
              "names": {number: before["names"].get(number) for number in {
                  bin_id, *ours, *(change["id"] for change in changes)}}})
        return emit({"kind": "end", **gate.counts()})

    pool = gate.look(project, "GetMediaPool")
    bins = all_bins(gate, pool)
    clips = [clip for folder, _ in bins.values() for clip in gate.look(folder, "GetClipList") or []
             if gate.id(clip) in ours]
    if gate.where()[0] != job["project_id"]:  # last, just before the change
        return fail("other_project")
    emit({"kind": "phase", "phase": "undoing"})
    emit({"kind": "undoing", "snapshot": before})
    opened = gate.look(pool, "GetCurrentFolder")
    if clips:
        gate.act(pool, "DeleteClips", clips)
    folder, parent = all_bins(gate, pool).get(bin_id, (None, None))
    kept = False
    if folder is not None:
        kept = bool(gate.look(folder, "GetClipList") or gate.look(folder, "GetSubFolderList"))
        if not kept and parent is not None:
            if opened is None or gate.id(opened) == bin_id:
                opened = parent
            gate.act(pool, "DeleteFolders", [folder])
    # Resolve opens the first bin of the project when a bin is deleted, whatever bin was open.
    now = gate.look(pool, "GetCurrentFolder")
    if opened is not None and (now is None or gate.id(now) != gate.id(opened)):
        gate.act(pool, "SetCurrentFolder", opened)
    emit({"kind": "phase", "phase": "comparing"})
    emit({"kind": "undone", "kept": kept,
          "snapshot": read_rest(gate, project, tick=ticker(emit))})
    emit({"kind": "end", **gate.counts()})


JOBS = {"run": run, "finish": finish, "undo": undo}


def run_job(job, emit, connect, halt, cancelled=lambda: False):
    """halt() must end the job at once, without returning."""
    kind, throwaway = job["kind"], bool(job.get("throwaway"))
    # The checks of realrun.py are made again here: nothing is trusted because of who asks.
    if kind == "run" and (check_script(job["source"], job["index"])
                          or refused_in_code(job["source"], job["index"], throwaway)):
        emit({"kind": "failed", "code": "refused"})
        return
    try:
        real = connect(job)
    except Exception as error:  # Resolve's module can raise anything
        emit({"kind": "failed", "code": "no_module", "detail": f"{type(error).__name__}: {error}"})
        return
    if real is None:
        emit({"kind": "failed", "code": "no_resolve"})
        return
    gate = AddGate(job["index"], emit, halt, kind, throwaway, cancelled)
    # A function that is not proven can only be tried in the throwaway project.
    resolve = gate.begin(real, THROWAWAY if throwaway else job.get("only_project"))
    JOBS[kind](job, gate, resolve, emit)


def main(connect=testrun_child.connect):
    testrun_child.main(connect, run_job)


if __name__ == "__main__":
    main()
