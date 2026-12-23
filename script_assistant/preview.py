"""Preview a script: what it would really change, without changing anything.

The script runs in a separate process (preview_child.py) behind the gate (preview_gate.py).
"""

import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from threading import Timer

from .cancel import stoppable
from .checker import check_script
from .checker_rules import ADDS_MEDIA

TIME_LIMIT = 60  # seconds
LONG_LIMIT = 300  # seconds, for a script that makes subclips: it can read hundreds of clips
TRIES = 2  # when Resolve does not answer at all
PLACE_LIMIT = 15  # seconds, only to read which project and timeline are open
CHILD = (sys.executable, "-m", "script_assistant.preview_child")
LIBRARY = "Contents/Libraries/Fusion/fusionscript.so"  # inside Resolve on macOS


@dataclass
class Preview:
    """A preview is only valid for project_id and timeline_id."""
    request: str
    at: str
    refusals: list = field(default_factory=list)
    failed: str = ""  # the preview could not start: a key of preview_text.FAILED
    detail: str = ""
    project: str = None
    project_id: str = None
    timeline: str = None
    timeline_id: str = None
    place: dict = field(default_factory=dict)  # start, playhead and frame rate
    changes: list = field(default_factory=list)
    coverage: dict = None  # the clips between In and Out: see coverage.py
    uncertain: list = field(default_factory=list)
    said: list = field(default_factory=list)
    stop: dict = None
    crash: dict = None
    exit: dict = None
    timed_out: bool = False
    limit: float = TIME_LIMIT
    finished: bool = False
    reads: int = 0
    sent_changes: int = 0

    @property
    def usable(self):
        """It ran in an open project, so there is something to compare with the request."""
        return not (self.failed or self.refusals) and self.project_id is not None

    def same_place(self, other):
        return (self.project_id, self.timeline_id) == (other.project_id, other.timeline_id)

    @property
    def incomplete(self):
        """It must not be approved as it is."""
        return bool(self.failed or self.refusals or self.uncertain or self.stop or self.crash
                    or self.timed_out or not self.finished)


def now():
    return datetime.now().astimezone().isoformat(" ", "seconds")


def module_paths(config):
    """Where Resolve's scripting module is, from the config."""
    docs, app = config.resolve_docs_path, config.resolve_app_path
    library = app / LIBRARY if app else None
    return {"modules": str(docs.parent / "Modules") if docs else "",
            "library": str(library) if library and library.exists() else ""}


def run_preview(config, index, source, request, limit=None, only_project=None, child=CHILD,
                progress=lambda reads: None):
    """If Resolve does not answer in time, try once more: a preview changes nothing.

    A script that started and took too long is not run again.
    child is only changed by the tests, to use a fake Resolve. progress is given the number of
    reads, from time to time.
    """
    text = source.decode("utf-8", "replace") if isinstance(source, bytes) else source
    if limit is None:
        limit = LONG_LIMIT if any(name in text for name in ADDS_MEDIA) else TIME_LIMIT
    refusals = check_script(source, index)
    if refusals:
        return Preview(request, now(), limit=limit, refusals=refusals)

    for _ in range(TRIES):
        preview = Preview(request, now(), limit=limit)
        run_child({"source": text.lstrip("\ufeff"), "index": index, "only_project": only_project,
                   **module_paths(config)}, preview, child, progress)
        if not (preview.timed_out and preview.project_id is None):
            break
    return preview


def read_place(config, index, limit=PLACE_LIMIT, child=CHILD):
    """Which project and timeline are open now. No script runs."""
    preview = Preview("", now(), limit=limit)
    run_child({"source": None, "index": index, **module_paths(config)}, preview, child)
    return preview


def run_child(job, preview, child, progress=lambda reads: None):
    """Run the job in its own process, and add what it says to the preview."""
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(
            child, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
            cwd=Path(__file__).resolve().parent.parent)

        def stop():
            preview.timed_out = True
            process.kill()

        timer = Timer(preview.limit, stop)
        timer.start()
        try:
            with stoppable(process.kill):
                try:
                    process.stdin.write(json.dumps(job).encode("utf-8"))
                    process.stdin.close()
                except BrokenPipeError:
                    pass
                for line in process.stdout:
                    try:
                        event = json.loads(line)
                    except ValueError:  # cut by the time limit
                        continue
                    if event["kind"] == "reading":
                        progress(event["count"])
                    add_event(preview, event)
        finally:
            timer.cancel()
            process.kill()
            process.wait()
            process.stdout.close()
        # A script that ended just before the limit was not stopped by it.
        preview.timed_out = preview.timed_out and not (
            preview.finished or preview.stop or preview.failed)
        if not (preview.finished or preview.stop or preview.failed or preview.timed_out):
            errors.seek(0)
            preview.failed = "ended"
            preview.detail = errors.read().decode("utf-8", "replace").strip()[-500:]


def add_event(preview, event):
    kind = event["kind"]
    if "reads" in event:
        preview.reads, preview.sent_changes = event["reads"], event["sent_changes"]
    if kind == "start":
        for name in ("project", "project_id", "timeline", "timeline_id"):
            setattr(preview, name, event[name])
        preview.place = {name: event[name] for name in ("start", "playhead", "rate")}
    elif kind == "change":
        preview.changes.append(event)
    elif kind == "coverage":
        preview.coverage = event
    elif kind == "uncertain":
        preview.uncertain.append(event)
    elif kind == "says":
        preview.said.append(event["text"])
    elif kind in ("stop", "crash", "exit"):
        setattr(preview, kind, event)
    elif kind == "failed":
        preview.failed, preview.detail = event["code"], event.get("detail", "")
    elif kind == "end":
        preview.finished = True
