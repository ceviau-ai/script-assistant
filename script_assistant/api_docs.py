"""Read Resolve's two documentation files: the .pyi definitions and the README.

Both parsers return functions as {(object, name): [signature, ...]}. A signature is:
    args         [{"name", "type", "required", "default"}]; "default" is the text of the value,
                 only for an optional argument
    min_args     fewest arguments accepted
    max_args     most arguments accepted, or None for no limit
    returns      return type, as written in the source ("" if not stated)
    description  text, "" if none
    status       "current", "deprecated", "unsupported", or "note" for a call form that
                 is only shown in the README's explanations
    source       "pyi" or "readme"
    text         the signature as one readable line
"""

import ast
import re

MODULE = "DaVinciResolveScript"  # object name for functions outside any class


class DocsError(Exception):
    """The documentation cannot be read. The message is shown to the user."""


# --- .pyi ---------------------------------------------------------------------


def parse_pyi(source):
    """Return (functions, objects, types)."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError) as error:
        raise DocsError(f"The .pyi file cannot be parsed: {error}") from None

    functions, objects, types = {}, {}, {}
    for position, node in enumerate(tree.body):
        if isinstance(node, ast.FunctionDef):
            _add_pyi_function(functions, MODULE, node)
        elif isinstance(node, ast.ClassDef):
            if any(ast.unparse(base).endswith("TypedDict") for base in node.bases):
                types[node.name] = {
                    "definition": "dict",
                    "description": ast.get_docstring(node) or "",
                    "fields": _fields(node.body),
                }
                continue
            objects[node.name] = {
                "description": ast.get_docstring(node) or "",
                "constants": [field["name"] for field in _fields(node.body)],
            }
            for item in node.body:
                if isinstance(item, ast.FunctionDef):
                    _add_pyi_function(functions, node.name, item)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            target = node.targets[0] if isinstance(node, ast.Assign) else node.target
            types[ast.unparse(target)] = {
                "definition": ast.unparse(node.value),
                "description": _docstring_after(tree.body, position),
                "fields": [],
            }
    if not functions:
        raise DocsError("The .pyi file contains no functions.")
    return functions, objects, types


def _docstring_after(body, position):
    """Text placed right after an assignment, which is how the file documents it."""
    following = body[position + 1] if position + 1 < len(body) else None
    if isinstance(following, ast.Expr) and isinstance(following.value, ast.Constant):
        if isinstance(following.value.value, str):
            return following.value.value.strip()
    return ""


def _fields(body):
    return [
        {
            "name": ast.unparse(item.target),
            "type": ast.unparse(item.annotation),
            "description": _docstring_after(body, position),
        }
        for position, item in enumerate(body)
        if isinstance(item, ast.AnnAssign)
    ]


def _add_pyi_function(functions, owner, node):
    spec = node.args
    positional = spec.posonlyargs + spec.args
    optional_from = len(positional) - len(spec.defaults)
    args = [
        _pyi_arg(arg, None if index < optional_from else spec.defaults[index - optional_from])
        for index, arg in enumerate(positional)
    ]
    is_static = any(ast.unparse(item) == "staticmethod" for item in node.decorator_list)
    if owner != MODULE and args and not is_static:
        args = args[1:]  # self
    args += [
        _pyi_arg(arg, default)
        for arg, default in zip(spec.kwonlyargs, spec.kw_defaults)
    ]
    returns = ast.unparse(node.returns) if node.returns else ""
    shown = ", ".join(
        arg["name"] + (f": {arg['type']}" if arg["type"] else "")
        + ("" if arg["required"] else " (optional)")
        for arg in args
    )
    functions.setdefault((owner, node.name), []).append({
        "args": args,
        "min_args": sum(arg["required"] for arg in args),
        "max_args": None if spec.vararg else len(args),
        "returns": returns,
        "description": ast.get_docstring(node) or "",
        "status": "current",
        "source": "pyi",
        "text": f"{node.name}({shown})" + (f" -> {returns}" if returns else ""),
    })


def _pyi_arg(arg, default):
    return {
        "name": arg.arg,
        "type": ast.unparse(arg.annotation) if arg.annotation else "",
        "required": default is None,
        **({} if default is None else {"default": ast.unparse(default)}),
    }


# --- README -------------------------------------------------------------------

FUNCTION_LINE = re.compile(
    r"^\s*(?:(?P<owner>\w+)\.)?(?P<name>[A-Za-z_]\w*)\((?P<args>.*?)\)\s*-->\s*"
    r"(?P<returns>[^#]*?)\s*(?:#\s*(?P<description>.*))?$"
)
# "NameA and NameB --> ... # note": a remark about functions, not a signature
REMARK_LINE = re.compile(
    r"^\s*(?P<names>[A-Za-z_]\w*(?:\s+and\s+[A-Za-z_]\w*)*)\s*-->[^#]*#\s*(?P<text>.*)$"
)
CONTINUATION_LINE = re.compile(r"^\s+#\s*(.*)$")
OBJECT_LINE = re.compile(r"^[A-Z][A-Za-z]*(?:\s+and\s+[A-Z][A-Za-z]*)*$")
MENTION = re.compile(r"`(?:(\w+)\.)?([A-Z]\w*)(?:\(([^`]*)\))?`")


def parse_readme(source):
    """Return (functions, sections, remarks).

    Works with Markdown headings (#) and with the older underlined headings.
    remarks is [(owners, name, status, text)]. A section's mentions are the functions
    its text names: [(owner or "", name, arguments)].
    """
    functions, remarks = {}, []
    sections = [{"title": "", "level": 1, "status": "current", "lines": [], "mentions": []}]
    owners, last, fence = [], None, None
    lines = source.splitlines()

    for number, line in enumerate(lines):
        section = sections[-1]
        stripped = line.strip()

        if stripped.startswith("```"):
            fence = None if fence is not None else (stripped[3:].strip() or "text")
            section["lines"].append(line)
            continue
        if fence not in (None, "text"):  # sample code, not a function list
            section["lines"].append(line)
            continue

        heading = _heading(lines, number) if fence is None else None
        if heading:
            level, title = heading
            sections.append({
                "title": title, "level": level, "lines": [], "mentions": [],
                "status": _section_status(title, level, section),
            })
            owners, last = [], None
            continue
        if fence is None and re.fullmatch(r"[-=]{3,}", stripped):
            continue

        section["lines"].append(line)
        match = FUNCTION_LINE.match(line)
        if match:
            owner_names = [match["owner"]] if match["owner"] else owners
            last = _readme_signature(match, section["status"])
            for owner in owner_names:
                functions.setdefault((owner, match["name"]), []).append(last)
            continue
        match = CONTINUATION_LINE.match(line)
        if match and last is not None:
            last["description"] = f"{last['description']} {match[1]}".strip()
            continue
        last = None
        if fence is None:
            section["mentions"] += MENTION.findall(line)
        match = REMARK_LINE.match(line)
        if match:
            last = {"description": match["text"]}
            names = re.split(r"\s+and\s+", match["names"])
            remarks += [(list(owners), name, section["status"], last) for name in names]
        elif fence is None and OBJECT_LINE.match(line):
            owners = re.split(r"\s+and\s+", stripped)

    return (
        functions,
        [
            {
                "title": item["title"], "level": item["level"], "status": item["status"],
                "text": "\n".join(item["lines"]).strip(),
                "mentions": sorted(set(item["mentions"])),
            }
            for item in sections
            if item["title"]
        ],
        [(names, name, status, text["description"]) for names, name, status, text in remarks],
    )


def _heading(lines, number):
    """Return (level, title), or None."""
    match = re.match(r"^(#{1,6})\s+(.*\S)", lines[number])
    if match:
        return len(match[1]), match[2]
    following = lines[number + 1].strip() if number + 1 < len(lines) else ""
    if lines[number].strip() and re.fullmatch(r"-{3,}|={3,}", following):
        return 2, lines[number].strip()
    return None


def _section_status(title, level, previous):
    lowered = title.lower()
    if "unsupported" in lowered:
        return "unsupported"
    if "deprecated" in lowered:
        return "deprecated"
    # A sub-heading keeps the status of the section it belongs to.
    return previous["status"] if level > previous["level"] else "current"


def split_args(text):
    """Split on commas that are not inside brackets."""
    parts, depth, start = [], 0, 0
    for index, char in enumerate(text):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(text[start:index].strip())
            start = index + 1
    parts.append(text[start:].strip())
    return [part for part in parts if part]


def _readme_signature(match, status):
    return make_signature(match["name"], match["args"], match["returns"], match["description"], status)


def make_signature(name, arg_text, returns, description, status):
    """Build a signature from README text."""
    parts = split_args(arg_text)
    unlimited = bool(parts) and parts[-1] == "..."
    if unlimited:
        parts = parts[:-1]
        # "clip1, clip2, ..." shows one repeated argument twice
        while len(parts) > 1 and re.sub(r"\d+$", "", parts[-1]) == re.sub(r"\d+$", "", parts[-2]):
            parts = parts[:-1]
    args = [
        {"name": part.split("=")[0].strip(), "type": "", "required": "=" not in part,
         **({"default": part.split("=", 1)[1].strip()} if "=" in part else {})}
        for part in parts
    ]
    returns = returns.strip()
    return {
        "args": args,
        "min_args": sum(arg["required"] for arg in args),
        "max_args": None if unlimited else len(args),
        "returns": returns,
        "description": (description or "").strip(),
        "status": status,
        "source": "readme",
        "text": f"{name}({arg_text.strip()})" + (f" -> {returns}" if returns else ""),
    }
