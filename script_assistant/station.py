"""The only door to Resolve for the rest of the tool.

Everything behind it runs on the computer where Resolve is open: preview.py, testrun.py,
realrun.py and the processes that they start. Today it is the same computer. Later, this can become
a small helper on each station: so what goes in and out is plain data, and each job checks the
script again itself.

"station" in config.json says where Resolve is:
- "local": on this computer. Only a person who sits at it can use it: anyone else would start work
  in the project of another person, without seeing it.
- "none": nowhere. Requests, comments, rejecting and the library still work.
- "demo": nowhere, and no model either: the demo of postflow, with made-up requests. The pages say it once.
- "helper": later, on the computer of each person. See part 2 in SPEC.md.
"""

from .config import DEMO, LOCAL
from .preview import TIME_LIMIT, Preview, read_place, run_preview
from .realrun import RealRun, prepare, real_run, undo_run
from .realrun import finish_run as finish_real_run
from .testrun import TestRun, delete_copy, finish_run, test_run



def why_not(config, user):
    """Why this person cannot use Resolve here: a key of the interface text, or nothing."""
    if config.station == DEMO:
        return "station_demo"
    if config.station != LOCAL:
        return "station_none"
    return "" if user.local else "station_remote"


def closed(*_):
    """In the place of every function above, when there is no Resolve. The pages say it before."""
    raise RuntimeError("There is no Resolve here: see station in config.json")


__all__ = ["TIME_LIMIT", "Preview", "RealRun", "TestRun", "closed", "delete_copy",
           "finish_real_run", "finish_run", "prepare", "read_place", "real_run", "run_preview", "test_run", "undo_run",
           "why_not"]
