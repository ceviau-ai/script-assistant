"""The part of a test run that talks to Resolve, in its own process. Started by testrun.py.

Three jobs, each in a new process, so that a script that hangs cannot stop the next one:
    run      read everything, duplicate the timeline, and run the script on the copy
    finish   go back to the original timeline, then read everything again
    delete   delete the copy, if nobody edited it since the test

The project is never saved. SaveProject is in no list here.
"""

import json
import os
import signal
import sys
import time

from .checker import check_script
from .preview_child import connect, compile_script, make_globals, script_line, MAX_MESSAGE, MAX_MESSAGES
from .preview_gate import MAX_CHANGES, Gate, Thing
from .preview_rules import READ_ONLY
from .snapshot import after_last_image, last_image, read_copy, read_rest, read_usage
from .testrun_compare import digest, higher_usage, same_clips, timeline_ids, values_changed
from .testrun_rules import THROWAWAY, allowed, refused_in_code, ripple

# What the tool itself may change, for each job. The script never reaches these.
TOOL = {
    "run": {("Timeline", "DuplicateTimeline"), ("Project", "SetCurrentTimeline"),
            ("Timeline", "SetCurrentTimecode")},
    "finish": {("Project", "SetCurrentTimeline"), ("Timeline", "SetCurrentTimecode")},
    "delete": {("Project", "SetCurrentTimeline"), ("MediaPool", "DeleteTimelines"),
               ("Timeline", "SetCurrentTimecode")},
}
TICK = 0.3  # seconds between two messages about the progress
SETTLE = 2  # seconds for Resolve to lower the usage counts after a deletion


class RunGate(Gate):
    """Sends the reviewed changes to Resolve, and only on the copy."""

    tools = TOOL

    def __init__(self, index, emit, halt, kind, throwaway=False, cancelled=lambda: False):
        super().__init__(index, emit, halt)
        self.tool = self.tools[kind]
        self.throwaway, self.cancelled = throwaway, cancelled
        self.permit = None  # the one change that send() may make now
        self.holding = False  # a cancel waits
        self.home = None  # (project, copy), once the script can run
        self.clips = set()  # unique IDs of the clips of the copy
        self.shared = False  # the clips of the copy have the same IDs as the original's

    def send(self, thing, name, args):
        """Still the only place that calls Resolve."""
        # Never between "sent" and the change, nor before what was made is known
        if self.permit is None and not self.holding and self.cancelled():
            self.stop("cancelled")
        if name in READ_ONLY.get(thing._owner, ()):
            return super().send(thing, name, args)
        if self.permit != (thing._owner, name):
            raise AssertionError(f"{thing._owner}.{name} must not be sent to Resolve")
        self.permit = None
        self.sent[f"{thing._owner}.{name}"] += 1
        return getattr(thing._real, name)(*args)

    def act(self, thing, name, *args):
        """A change made by the tool itself: duplicate, open, or delete the copy."""
        if (thing._owner, name) not in self.tool:
            raise AssertionError(f"the tool must not use {thing._owner}.{name}")
        self.permit = (thing._owner, name)
        value = self.send(thing, name, [self.unwrap(arg) for arg in args])
        return self.wrap(value, self.returns(thing._owner, name), (thing, name, args, 0))

    # --- What the script calls ---------------------------------------------------------

    def read(self, thing, name, args):
        """Every change was really made, so an answer is never out of date."""
        real = [self.unwrap(arg) for arg in args]
        return self.footage(thing, name, args, self.wrap(
            self.send(thing, name, real), self.returns(thing._owner, name),
            (thing, name, args, 0)))

    def change(self, thing, name, args):
        full_name = f"{thing._owner}.{name}"
        if self.recorded >= MAX_CHANGES:
            self.stop("too_many", count=MAX_CHANGES)
        self.check_change(thing, name, args)
        self.timelines.clear()  # an earlier change can have moved the end
        event = self.describe(thing, name, args)
        self.check_event(event)
        if self.home is None or self.where() != self.home:  # last, just before the change
            self.stop("place_changed", change=full_name)
        number = self.recorded
        self.recorded += 1
        self.emit({**event, "number": number, "state": "sent"})
        self.permit = (thing._owner, name)
        try:
            value = self.send(thing, name, [self.unwrap(arg) for arg in args])
        except Exception as error:
            self.emit({"kind": "result", "number": number, "state": "error",
                       "text": f"{type(error).__name__}: {error}"[:MAX_MESSAGE]})
            raise
        refused = value is None or value is False or value == []
        self.emit({"kind": "result", "number": number, "state": "refused" if refused else "done"})
        result = self.wrap(value, self.returns(thing._owner, name), (thing, name, args, 0))
        if not refused:
            self.holding = True
            self.check_result(thing, name, event, result)
            self.holding = False
        return result

    def check_change(self, thing, name, args):
        """Stop if this change is not allowed. Nothing was sent yet."""
        full_name = f"{thing._owner}.{name}"
        if not allowed(thing._owner, name, self.throwaway):
            self.stop("not_allowed", change=full_name)
        if not self.throwaway and ripple(thing._owner, name, [self.show(arg) for arg in args]):
            self.stop("ripple")
        for item in [thing, *self.things(args)]:
            if not self.in_copy(item, thing._owner, name):
                self.stop("other_timeline", change=full_name)

    def check_event(self, event):
        """The same, once the change is described."""

    def check_result(self, thing, name, event, result):
        """Stop if a change that was made is not where it should be."""
        if name == "AppendToTimeline":
            self.refresh()
            if any(self.id(item) not in self.clips for item in self.things(result)):
                self.stop("wrong_place", change=f"{thing._owner}.{name}")

    def in_copy(self, item, owner, name):
        """Is this object part of the copy? A bin clip can only be a source to append."""
        copy = self.home[1] if self.home else None
        kind = item._owner
        if kind == "Timeline":
            return self.id(item) == copy
        if kind == "TimelineItem":
            root = self.timeline_of(item)
            if root is not None and self.id(root) != copy or root is None and self.shared:
                return False
            if self.id(item) not in self.clips:
                self.refresh()
            return self.id(item) in self.clips
        return owner == "MediaPool" and name == "AppendToTimeline" and kind in (
            "MediaPool", "MediaPoolItem")

    def refresh(self):
        """Read again which clips the copy has."""
        self.clips = set()
        for kind in ("video", "audio", "subtitle"):
            for track in range(1, (self.look(self.copy, "GetTrackCount", kind) or 0) + 1):
                for clip in self.look(self.copy, "GetItemListInTrack", kind, track) or []:
                    self.clips.add(self.id(clip))

    def id(self, thing):
        return str(self.key(thing)[-1])

    # --- Finding things ------------------------------------------------------------------

    def project(self):
        return self.look(self.look_resolve(), "GetCurrentProject")

    def all_timelines(self, project):
        """{unique ID: timeline}"""
        found = [self.look(project, "GetTimelineByIndex", number)
                 for number in range(1, (self.look(project, "GetTimelineCount") or 0) + 1)]
        return {self.id(timeline): timeline for timeline in found if timeline}

    def open(self, project, timeline):
        """Make it the current timeline. Return True only if Resolve confirms it."""
        if self.where()[1] != self.id(timeline):
            self.act(project, "SetCurrentTimeline", timeline)
        return self.where()[1] == self.id(timeline)

    def put_playhead(self, timeline, timecode):
        """Put the playhead of the open timeline there. Return what happened to it.

        Resolve can refuse a place after the last image: then the last image is right.
        """
        now = self.look(timeline, "GetCurrentTimecode")
        result = {"old": timecode, "new": now, "moved": False, "past": False}
        if not timecode or now == timecode:
            return result
        last = last_image(self, timeline)
        result["past"] = after_last_image(timecode, last)
        target = last[0] if result["past"] else timecode
        if now != target:
            self.act(timeline, "SetCurrentTimecode", target)
            result.update(moved=True, new=self.look(timeline, "GetCurrentTimecode"))
        return result


def ticker(emit):
    """Send the progress, but not for every clip."""
    last = 0

    def tick(done, total):
        nonlocal last
        if done == total or time.monotonic() - last > TICK:
            last = time.monotonic()
            emit({"kind": "progress", "done": done, "total": total})
    return tick


def run(job, gate, resolve, emit):
    """Duplicate the timeline and run the script on the copy."""
    def fail(code):
        emit({"kind": "failed", "code": code})

    expected = (job["project_id"], job["timeline_id"])
    if None in expected or gate.place != expected:
        return fail("place_changed")
    playhead = gate.playhead

    def ticking(phase):
        emit({"kind": "phase", "phase": phase})
        return ticker(emit)

    before = read_rest(gate, gate.project(), tick=ticking("reading"))
    emit({"kind": "before", "snapshot": before})
    names = [entry["name"] for entry in before["names"].values() if entry["type"] == "Timeline"]
    if job["copy_name"] in names:
        return fail("name_used")
    if gate.where() != expected:  # reading can take a while
        return fail("place_changed")

    emit({"kind": "phase", "phase": "copying"})
    project = gate.project()
    original = gate.look(project, "GetCurrentTimeline")
    emit({"kind": "duplicating"})
    copy = gate.act(original, "DuplicateTimeline", job["copy_name"])
    if not isinstance(copy, Thing):
        return fail("not_duplicated")
    number = gate.id(copy)
    if number in timeline_ids(before) or gate.look(copy, "GetName") != job["copy_name"]:
        return fail("copy_not_new")
    emit({"kind": "copy", "id": number})
    if not gate.open(project, copy) or gate.where() != (expected[0], number):
        return fail("copy_not_current")
    start = read_copy(gate, copy)
    emit({"kind": "copy_before", "snapshot": start})
    # Once more while it is closed: a script that is stopped can only be compared that way.
    if not gate.open(project, original) or gate.where() != expected:
        return fail("place_changed")
    emit({"kind": "copy_closed", "snapshot": read_copy(gate, copy)})
    if not gate.open(project, copy) or gate.where() != (expected[0], number):
        return fail("copy_not_current")
    if gate.look(copy, "GetCurrentTimecode") != playhead:
        gate.act(copy, "SetCurrentTimecode", playhead)  # a script can use the playhead
    if gate.look(copy, "GetCurrentTimecode") != playhead:
        return fail("copy_playhead")
    pairs = same_clips(before, job["timeline_id"], start, number)
    if pairs is None:
        return fail("copy_differs")

    gate.copy, gate.home = copy, (expected[0], number)
    gate.clips = set(pairs)
    gate.shared = bool(set(pairs) & set(pairs.values()))
    gate.place, gate.playhead = gate.home, playhead
    gate.recorded = 0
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
    if gate.where() != gate.home:
        emit({"kind": "moved"})
        return emit({"kind": "end", **gate.counts()})
    emit({"kind": "end", **gate.counts()})
    emit({"kind": "phase", "phase": "comparing"})
    emit({"kind": "copy_open", "snapshot": read_copy(gate, copy)})


def finish(job, gate, resolve, emit):
    """Go back first, then compare. It never changes the project if another one is open."""
    if gate.place[0] != job["project_id"]:
        emit({"kind": "failed", "code": "other_project"})
        return
    project = gate.project()
    timelines = gate.all_timelines(project)
    original = timelines.get(job["timeline_id"])
    if original is None:
        emit({"kind": "back", "ok": False})
    else:
        ok = gate.open(project, original)
        emit({"kind": "back", "ok": ok,
              "playhead": gate.put_playhead(original, job["playhead"]) if ok else None})
    copy_id = job["copy_id"]
    if copy_id is None:  # it stopped just after the duplication: only its name is known
        copy_id = next((number for number, timeline in timelines.items()
                        if number not in job["known"]
                        and gate.look(timeline, "GetName") == job["copy_name"]), None)
    copy = timelines.get(copy_id)
    emit({"kind": "copy", "id": copy_id if copy else None})
    emit({"kind": "phase", "phase": "comparing"})
    if copy:
        emit({"kind": "copy_after", "snapshot": read_copy(gate, copy)})
    emit({"kind": "after", "snapshot": read_rest(
        gate, project, copy_id, ticker(emit))})
    emit({"kind": "end", **gate.counts()})


def delete(job, gate, resolve, emit):
    """Delete the copy of one test, and only that one."""
    def fail(code):
        emit({"kind": "failed", "code": code})

    copy_id = job["copy_id"]
    if gate.place[0] != job["project_id"]:
        return fail("other_project")
    if not copy_id or copy_id == job["timeline_id"] or copy_id in job["known"]:
        return fail("not_a_copy")
    project = gate.project()
    timelines = gate.all_timelines(project)
    copy, original = timelines.get(copy_id), timelines.get(job["timeline_id"])
    if copy is None:
        emit({"kind": "gone"})
        return emit({"kind": "end", **gate.counts()})
    # The copy is closed first, because the reading made after the test was of a closed timeline.
    if gate.where()[1] == copy_id and (original is None or not gate.open(project, original)):
        return fail("no_original")
    now = read_copy(gate, copy)
    state = digest(now)
    known = job["copy_after"]
    if known and (known["open"] is not False or now["open"] is not False):
        known = None  # not in the same state: ask
    if (known is None or values_changed(known, now)) and job["accepted"] != state:
        emit({"kind": "edited", "digest": state, "snapshot": now})
        return emit({"kind": "end", **gate.counts()})
    if gate.where()[1] == copy_id and (original is None or not gate.open(project, original)):
        return fail("no_original")
    current = gate.look(project, "GetCurrentTimeline")
    playhead = gate.look(current, "GetCurrentTimecode") if current else None
    gate.act(gate.look(project, "GetMediaPool"), "DeleteTimelines", [copy])
    left = set(gate.all_timelines(project))
    if copy_id in left:
        return fail("not_deleted")
    emit({"kind": "deleted", "others_kept": left == set(timelines) - {copy_id}})
    # {clip: usage count before the test}. Wait a little if a count is still higher.
    wanted, end = job["usage"], time.monotonic() + SETTLE
    while True:
        usage = read_usage(gate, project, wanted)
        if not higher_usage(wanted, usage) or time.monotonic() > end:
            break
        time.sleep(0.2)
    emit({"kind": "usage", "usage": usage})
    if current and gate.where()[1] == gate.id(current):
        emit({"kind": "playhead", "playhead": gate.put_playhead(current, playhead)})
    emit({"kind": "end", **gate.counts()})


JOBS = {"run": run, "finish": finish, "delete": delete}


def run_job(job, emit, connect, halt, cancelled=lambda: False):
    """halt() must end the job at once, without returning."""
    kind, throwaway = job["kind"], bool(job.get("throwaway"))
    # The checks of testrun.py are made again here: nothing is trusted because of who asks.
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
    gate = RunGate(job["index"], emit, halt, kind, throwaway, cancelled)
    # A function that is not proven can only be tried in the throwaway project.
    resolve = gate.begin(real, THROWAWAY if throwaway else job.get("only_project"))
    JOBS[kind](job, gate, resolve, emit)


def main(connect=connect, run_job=run_job):
    """run_job is another one for a real run: see realrun_child.py."""
    asked = []  # a cancel only takes effect between two calls to Resolve, never inside one
    signal.signal(signal.SIGTERM, lambda *_: asked.append(True))
    job = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    output = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)

    def emit(event):
        # If the tool is gone, this fails, and the script stops before its next change.
        try:
            output.write(json.dumps(event, default=str) + "\n")
            output.flush()
        except OSError:
            os._exit(1)

    run_job(job, emit, connect, halt=lambda: os._exit(0), cancelled=lambda: bool(asked))
    os._exit(0)


if __name__ == "__main__":
    main()
