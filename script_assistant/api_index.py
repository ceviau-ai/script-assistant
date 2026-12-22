"""Build, save and check the local index of the Resolve API.

Function names, arguments and return types come from the .pyi file. Notes, and
descriptions where it has them, come from the README. Nothing is dropped: every
signature keeps the source it came from, and differences go in the report.
"""

import hashlib
import json
import os
import plistlib
import re
from datetime import datetime
from pathlib import Path

from .api_docs import DocsError, make_signature, parse_pyi, parse_readme

FORMAT = 1  # raise this when the index layout changes
INDEX_NAME = "api_index.json"
REPORT_NAME = "api_report.md"
PYI_NAME = "DaVinciResolveScript.pyi"


# --- Sources ------------------------------------------------------------------


def pyi_path(config):
    """The .pyi beside the README, or None. A link leading elsewhere is ignored."""
    path = config.resolve_docs_path.parent / PYI_NAME
    if path.is_file() and path.resolve().parent == config.resolve_docs_path.resolve().parent:
        return path
    return None


def resolve_version(config):
    """Version of the installed Resolve, or "" if it cannot be read."""
    if config.resolve_app_path is None:
        return ""
    try:
        with open(config.resolve_app_path / "Contents" / "Info.plist", "rb") as file:
            return str(plistlib.load(file).get("CFBundleShortVersionString", ""))
    except (OSError, ValueError, plistlib.InvalidFileException):
        return ""


def _read_sources(config):
    """Return (readme bytes, .pyi bytes or None)."""
    if config.resolve_docs_path is None:
        raise DocsError("resolve_docs_path is not set in config.json.")
    try:
        readme = config.resolve_docs_path.read_bytes()
        stub = pyi_path(config)
        return readme, stub.read_bytes() if stub else None
    except OSError as error:
        raise DocsError(f"The Resolve documentation cannot be read: {error}") from None


def _digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


# --- Build --------------------------------------------------------------------


def build_index(readme, stub=None, version=""):
    """Merge the text of both files into one index."""
    readme_functions, sections, remarks = parse_readme(readme)
    pyi_functions, objects, types = parse_pyi(stub) if stub is not None else ({}, {}, {})

    functions = []
    for key in list(pyi_functions) + [key for key in readme_functions if key not in pyi_functions]:
        signatures = pyi_functions.get(key, []) + readme_functions.get(key, [])
        statuses = {signature["status"] for signature in signatures}
        functions.append({
            "object": key[0],
            "name": key[1],
            "status": next(s for s in ("current", "deprecated", "unsupported") if s in statuses),
            "sources": list(dict.fromkeys(signature["source"] for signature in signatures)),
            "signatures": signatures,
            "remarks": [],
            "notes": [],  # titles of README sections about this function
        })
    for owner, _ in readme_functions:
        objects.setdefault(owner, {"description": "", "constants": []})

    unmatched = _attach_remarks(functions, remarks)
    unmatched += _attach_notes(functions, sections, objects)

    warnings = []
    if stub is None:
        warnings.append("The .pyi file was not found: the index was built from the README alone.")
    if not any(function["status"] == "current" for function in functions):
        warnings.append(
            "The README alone lists no current functions, so this index is not usable "
            "for writing or checking scripts."
        )
    return {
        "format": FORMAT,
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "resolve_version": version,
        "readme_sha256": None,
        "pyi_sha256": None,
        "warnings": warnings,
        "functions": functions,
        "objects": objects,
        "types": types,
        "notes": {
            section["title"]: section["text"]
            for section in sections
            if section["status"] == "current" and section["text"]
        },
        "unmatched_mentions": sorted(set(unmatched)),
    }


def _attach_remarks(functions, remarks):
    unmatched = []
    for owners, name, status, text in remarks:
        found = [f for f in functions if f["name"] == name and f["object"] in owners]
        for function in found:
            function["remarks"].append(f"{status}: {text}")
        if not found:
            unmatched.append(name)
    return unmatched


def _attach_notes(functions, sections, objects):
    """Link each README section to the functions it names.

    If the text shows a call with a number of arguments that no signature accepts,
    that call form is kept too, with the status "note".
    """
    unmatched = []
    for section in sections:
        for owner, name, args in section["mentions"]:
            # "mpItem.GetX" uses a variable name, so only a real object name narrows it.
            found = [
                f for f in functions
                if f["name"] == name and (owner not in objects or f["object"] == owner)
            ]
            if args.strip():
                shown = make_signature(name, args, "", f"Shown in \"{section['title']}\"", "note")
                shown["min_args"] = len(shown["args"])  # "x=False" here is a value passed
                accepting = [f for f in found if _accepts(f, shown)]
                if not accepting:
                    for function in found:
                        function["signatures"].append(shown)
                        if "readme" not in function["sources"]:
                            function["sources"].append("readme")
                found = accepting or found
            if section["status"] != "current":
                continue
            for function in found:
                if section["title"] not in function["notes"]:
                    function["notes"].append(section["title"])
            if not found and owner in objects and name not in objects[owner]["constants"]:
                unmatched.append(f"{owner}.{name}")
    return unmatched


def _accepts(function, shown):
    return any(
        signature["min_args"] <= shown["min_args"]
        and (signature["max_args"] is None or shown["min_args"] <= signature["max_args"])
        for signature in function["signatures"]
    )


# --- Differences between the sources ------------------------------------------


def _return_kind(text):
    """Broad type, so that "Bool" equals "bool" and "[clips...]" equals "list[X]"."""
    text = re.sub(r"\s*\|\s*None\b", "", text).strip()
    lowered = text.lower()
    if text.startswith("{") or lowered.startswith("dict"):
        return "dict"
    if text.startswith("[") or lowered.startswith("list"):
        return "list"
    return {"string": "str", "boolean": "bool", "integer": "int"}.get(lowered, lowered)


def _count(signature):
    low, high = signature["min_args"], signature["max_args"]
    if high is None:
        return f"{low} or more"
    return str(low) if low == high else f"{low} to {high}"


def find_disagreements(index):
    """Return [(function, README signature, [reasons])] for functions in both files."""
    result = []
    for function in index["functions"]:
        stubs = [s for s in function["signatures"] if s["source"] == "pyi"]
        if not stubs:
            continue
        for signature in function["signatures"]:
            if signature["source"] != "readme":
                continue
            reasons = []
            counts = {_count(stub) for stub in stubs}
            if _count(signature) not in counts:
                reasons.append(
                    f"arguments: README {_count(signature)}, .pyi {' / '.join(sorted(counts))}"
                )
            kinds = {_return_kind_of(stub, index) for stub in stubs}
            if signature["returns"] and _return_kind(signature["returns"]) not in kinds:
                reasons.append(
                    f"return type: README `{signature['returns']}`, "
                    f".pyi `{' / '.join(stub['returns'] or 'not stated' for stub in stubs)}`"
                )
            if reasons:
                result.append((function, signature, reasons))
    return result


def _return_kind_of(stub, index):
    """Like _return_kind, but follows a named dict type such as "MarkerInfo"."""
    bare = re.sub(r"\s*\|\s*None\b", "", stub["returns"]).strip()
    definition = index["types"].get(bare, {}).get("definition", "")
    if definition == "dict" or definition.startswith("TypedDict"):
        return "dict"
    return _return_kind(stub["returns"])


STATUS_TEXT = {
    "current": "current in the README",
    "deprecated": "deprecated in the README",
    "unsupported": "unsupported in the README",
    "note": "shown in the README's notes",
}


def make_report(index):
    """Short Markdown report of where the two files differ."""
    functions = index["functions"]
    both = [f for f in functions if len(f["sources"]) == 2]
    # The README does not list these; its explanations only show a call to them.
    only_shown = [
        f"`{f['object']}.{f['name']}`" for f in both
        if all(s["status"] == "note" for s in f["signatures"] if s["source"] == "readme")
    ]
    lines = [
        "# Resolve API index report",
        "",
        "Built from Blackmagic's documentation. Local file: do not commit.",
        "",
        f"- Resolve version: {index['resolve_version'] or 'unknown'}",
        f"- Built: {index['built_at']}",
        f"- Functions: {len(functions)}",
        f"- In both files: {len(both)}",
    ]
    if only_shown:
        lines.append(
            f"  - of which {len(only_shown)} not listed in the README, only shown in its "
            f"notes: {', '.join(only_shown)}"
        )
    lines += [f"- **Warning:** {warning}" for warning in index["warnings"]]

    disagreements = find_disagreements(index)
    lines += ["", f"## The files disagree ({len(disagreements)})", ""]
    if disagreements:
        lines += ["Number of arguments and return type are compared. Both versions are kept.", ""]
    for function, signature, reasons in disagreements:
        lines.append(
            f"- `{function['object']}.{signature['text']}` "
            f"({STATUS_TEXT[signature['status']]}): {'; '.join(reasons)}"
        )

    only_readme = [f for f in functions if f["sources"] == ["readme"]]
    lines += ["", f"## Only in the README ({len(only_readme)})", ""]
    lines += [f"- `{f['object']}.{f['name']}` ({f['status']})" for f in only_readme]

    only_pyi = {}
    for function in functions:
        if function["sources"] == ["pyi"]:
            only_pyi.setdefault(function["object"], []).append(function["name"])
    lines += ["", f"## Only in the .pyi ({sum(map(len, only_pyi.values()))})", ""]
    lines += [
        f"- **{owner}** ({len(names)}): {', '.join(names)}" for owner, names in only_pyi.items()
    ]

    mentions = index["unmatched_mentions"]
    lines += ["", f"## Named in README notes but defined nowhere ({len(mentions)})", ""]
    lines += [f"- `{name}`" for name in mentions]
    return "\n".join(lines).rstrip() + "\n"


# --- Save, load, state --------------------------------------------------------


def create_index(config):
    """Read the documentation, then write the index and the report to data_dir."""
    readme, stub = _read_sources(config)
    try:
        index = build_index(
            readme.decode("utf-8"),
            stub.decode("utf-8") if stub is not None else None,
            resolve_version(config),
        )
    except UnicodeDecodeError as error:
        raise DocsError(f"The Resolve documentation is not UTF-8 text: {error}") from None
    if not index["functions"]:
        raise DocsError("No functions were found in the Resolve documentation.")
    index["readme_sha256"] = _digest(readme)
    index["pyi_sha256"] = _digest(stub)
    try:
        config.data_dir.mkdir(parents=True, exist_ok=True)
        _write(config.data_dir / REPORT_NAME, make_report(index))
        _write(config.data_dir / INDEX_NAME, json.dumps(index, ensure_ascii=False, indent=1))
    except OSError as error:
        raise DocsError(f"The index cannot be saved: {error}") from None
    return index


def _write(path, text):
    """Replace the file in one step, so a crash never leaves half an index."""
    temporary = Path(f"{path}.{os.getpid()}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def load_index(config):
    """Return the saved index, or None if there is none that this version can use."""
    try:
        index = json.loads((config.data_dir / INDEX_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(index, dict) or index.get("format") != FORMAT:
        return None
    return index


def index_state(config, index):
    """Return "missing", "outdated" or "current".

    "outdated" means that Resolve's version or its documentation has changed.
    If the documentation is out of reach, the saved index is still used.
    """
    if index is None:
        return "missing"
    version = resolve_version(config)
    if version and version != index["resolve_version"]:
        return "outdated"
    try:
        readme, stub = _read_sources(config)
    except DocsError:
        return "current"
    if (_digest(readme), _digest(stub)) != (index["readme_sha256"], index["pyi_sha256"]):
        return "outdated"
    return "current"


def find_function(index, owner, name):
    """Exact lookup, or None."""
    for function in index["functions"]:
        if function["object"] == owner and function["name"] == name:
            return function
    return None
