"""What a real run may send to Resolve. Anything else is refused.

A real run works on the open project itself, so it only allows functions that add something, on
this reviewed list. Each one also needs a live test in a throwaway project: see
evaluation/live_real_run.py. SetCurrentFolder adds nothing: it is only allowed to open the bin
that the same run has just created, because Resolve adds clips to the open bin.
"""

import ast
import hashlib
import json

from .preview_rules import CHANGES, READ_ONLY
from .testrun_rules import _connections

NEW_BIN = ("MediaPool", "AddSubFolder")
OPEN_BIN = ("MediaPool", "SetCurrentFolder")
ADD_CLIPS = ("MediaStorage", "AddItemListToMediaPool")
# {(object, function): date and Resolve version of the live test, or ""}. Written by hand.
LIVE = "2026-12-23, Resolve 21.2.1"
ADDS_ONLY = {NEW_BIN: LIVE, OPEN_BIN: LIVE, ADD_CLIPS: LIVE}


def refused_in_code(source, index, throwaway=False):
    """[{"line", "name", "why"}] of the functions that a real run never uses, in the whole script."""
    known = {function["name"] for function in index["functions"]} | CHANGES
    reads = frozenset().union(*READ_ONLY.values())
    names = {name: proven for (_, name), proven in ADDS_ONLY.items()}
    tree = ast.parse(source)
    connections = _connections(tree)
    found = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute) or node.attr not in known or node.attr in reads \
                or node in connections:
            continue
        if node.attr not in names:
            why = "not_adds"
        elif not names[node.attr] and not throwaway:
            why = "not_proven"
        else:
            continue
        found.setdefault(node.attr, {"line": node.lineno, "name": node.attr, "why": why})
    return sorted(found.values(), key=lambda entry: entry["line"])


def adds_something(source):
    """Does this script use the list at all? Without this, there is nothing to run for real."""
    return any(isinstance(node, ast.Attribute) and (node.attr == ADD_CLIPS[1])
               for node in ast.walk(ast.parse(source)))


def refused_in_preview(changes, coverage=None, throwaway=False):
    """The same, from the real calls: one new bin, open it, then only add parts of clips to it."""
    found = {}

    def refuse(change, why):
        name = f"{change['owner']}.{change['name']}"
        found.setdefault((name, why), {"line": change["line"], "name": name, "why": why})

    for position, change in enumerate(changes):
        key = (change["owner"], change["name"])
        if key not in ADDS_ONLY:
            refuse(change, "not_adds")
        elif not ADDS_ONLY[key] and not throwaway:
            refuse(change, "not_proven")
        elif key != (NEW_BIN, OPEN_BIN, ADD_CLIPS)[min(position, 2)]:
            refuse(change, "order")
        elif key == NEW_BIN and not _named(change):
            refuse(change, "bin_name")
        elif key == OPEN_BIN and not _is_new(change["args"][0]):
            refuse(change, "other_bin")
        elif key == ADD_CLIPS and len(change["subclips"]) != 1:  # a cancel stops between two
            refuse(change, "one_by_one")
        elif key == ADD_CLIPS and not all(map(whole_range, change["subclips"])):
            refuse(change, "no_frames")
    if not found and coverage and coverage["strange"]:
        refuse(changes[-1], "strange")
    return sorted(found.values(), key=lambda entry: entry["line"])


def _named(change):
    name = change["args"][1].get("value") if len(change["args"]) == 2 else None
    return isinstance(name, str) and bool(name.strip())


def _is_new(arg):
    return arg.get("object", {}).get("new") is True


def whole_range(subclip):
    """Only parts of clips: without both frames, Resolve would add the whole file."""
    start, end = subclip["start"], subclip["end"]
    return type(start) is int and type(end) is int and 0 <= start <= end


def call_of(change, new_bin=None):
    """One call as text that is the same in the preview and in the real run.

    new_bin: the unique ID of the bin that the run has created. In the preview, it has none.
    """
    def plain(arg):
        if "object" in arg:
            label = arg["object"]
            if label.get("new") or new_bin is not None and label.get("id") == new_bin:
                return [label["type"], "new"]
            return [label["type"], label.get("id")]
        if "list" in arg:
            return [plain(item) for item in arg["list"]]
        if "dict" in arg:
            return {key: plain(item) for key, item in arg["dict"]}
        return arg

    return json.dumps([change["owner"], change["name"], [plain(arg) for arg in change["args"]],
                       change.get("subclips")], sort_keys=True)


def digest(preview):
    """What the person confirms. If any of it is different in a later preview, ask again."""
    kept = [preview.project_id, preview.timeline_id, list(map(call_of, preview.changes)),
            preview.coverage, preview.exit and preview.exit["text"]]
    return hashlib.sha256(json.dumps(kept, sort_keys=True).encode("utf-8")).hexdigest()


