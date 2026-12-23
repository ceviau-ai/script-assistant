"""Runs one script behind the gate, in its own process. Started by preview.py.

It receives a job on the standard input and writes one JSON event per line on the standard
output. What was written before the time limit is kept.
"""

import ast
import builtins
import json
import os
import sys
import traceback
from types import SimpleNamespace

from .checker import BUILTINS, _is_dry_run_line, check_script
from .checker_rules import ADDS_MEDIA, EXCEPTIONS, MODULES, RESOLVE_MODULE
from .coverage import Coverage
from .preview_gate import SCRIPT_NAME, Gate

MAX_MESSAGES = 200
MAX_MESSAGE = 500


def connect(job):
    """Return Resolve's own object. The script never receives it."""
    sys.path.insert(0, job["modules"])
    if job["library"]:
        os.environ["RESOLVE_SCRIPT_LIB"] = job["library"]
    import DaVinciResolveScript  # noqa: E402 - Resolve's own module
    return DaVinciResolveScript.scriptapp("Resolve")


def compile_script(source):
    """The script as it would really run: with DRY_RUN off, in memory only."""
    tree = ast.parse(source)
    lines = [node for node in tree.body if _is_dry_run_line(node)]
    if len(lines) != 1:
        raise ValueError("DRY_RUN")
    lines[0].value = ast.copy_location(ast.Constant(False), lines[0].value)
    return compile(tree, SCRIPT_NAME, "exec", dont_inherit=True)


def make_globals(resolve, say):
    """Only what the checker allows. It is a second barrier, not a sandbox."""
    def scriptapp(app):
        """Resolve's own scriptapp would give the real object: a script only gets the stand-in."""
        if app != "Resolve":
            raise ValueError("scriptapp")
        return resolve

    modules = {}
    for name, members in MODULES.items():
        if name == RESOLVE_MODULE:
            modules[name] = SimpleNamespace(scriptapp=scriptapp)
        elif name == "sys":
            modules[name] = SimpleNamespace(exit=sys.exit)
        else:
            module = __import__(name)
            modules[name] = SimpleNamespace(**{
                member: getattr(module, member) for member in members if hasattr(module, member)})

    def load(name, globals=None, locals=None, fromlist=(), level=0):
        if name not in modules or level:
            raise ImportError(name)
        return modules[name]

    def show(*values, sep=" ", end="\n", flush=False):
        say((" " if sep is None else sep).join(map(str, values)))

    allowed = {name: getattr(builtins, name) for name in BUILTINS | EXCEPTIONS
               if hasattr(builtins, name)}
    allowed.update(print=show, __import__=load)
    return {"__builtins__": allowed, "__name__": "__main__", "resolve": resolve}


def script_line(error):
    lines = [frame.lineno for frame in traceback.extract_tb(error.__traceback__)
             if frame.filename == SCRIPT_NAME]
    return lines[-1] if lines else 0


def run_job(job, emit, connect, halt):
    """Run the script. halt() must end it at once, without returning.

    Without a script, only say which project and timeline are open.
    """
    if job["source"] is not None and check_script(job["source"], job["index"]):  # already checked by preview.py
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

    messages = 0

    def say(text):
        nonlocal messages
        messages += 1
        if messages <= MAX_MESSAGES:
            emit({"kind": "says", "text": text[:MAX_MESSAGE]})

    gate = Gate(job["index"], emit, halt)
    resolve = gate.begin(real, job.get("only_project"))
    if job["source"] is None:
        gate.end()
        return
    try:
        exec(compile_script(job["source"]), make_globals(resolve, say))
    except SystemExit as error:
        if error.code not in (None, 0):
            emit({"kind": "exit", "line": script_line(error), "text": str(error.code)[:MAX_MESSAGE]})
    except Exception as error:
        emit({"kind": "crash", "line": script_line(error),
              "text": f"{type(error).__name__}: {error}"[:MAX_MESSAGE]})
    cover(gate, job["source"], emit)
    gate.end()


def cover(gate, source, emit):
    """If the script makes subclips between In and Out, say which clips it leaves out."""
    if not any(name in source for name in ADDS_MEDIA) or not gate.sent["Timeline.GetMarkInOut"]:
        return
    project = gate.look(gate.look_resolve(), "GetCurrentProject")
    timeline = gate.look(project, "GetCurrentTimeline") if project else None
    if timeline and gate.where() == gate.place:
        found = Coverage(gate, timeline, gate.subclips).read()
        if found:
            emit(found)


def main(connect=connect):
    job = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    # Resolve's library may print: only events may reach the real output.
    output = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)

    def emit(event):
        output.write(json.dumps(event, default=str) + "\n")
        output.flush()

    # A script could catch an exception, so a stop ends the whole process.
    run_job(job, emit, connect, halt=lambda: os._exit(0))
    os._exit(0)  # no cleanup code of Resolve's library


if __name__ == "__main__":
    main()
