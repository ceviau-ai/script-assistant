"""Check a script against the API index and the safety rules, without running it.

The script is only parsed. The checker then walks through it the way Python would,
but follows types instead of values: which Resolve object each variable holds, whether
it can still be None, and whether DRY_RUN is known to be off. Functions are followed
into at each call, with the objects they are given.

Whatever the checker does not understand is refused. It never assumes.

A type is a set of "atoms", one per thing the value can be:
    ("none",) ("num",) ("str",) ("bool",) ("data",)   ordinary values
    ("dry",) ("notdry",)       the value of DRY_RUN, and its opposite
    ("obj", owner)             a Resolve object
    ("rec", type name)         a dict with documented keys
    ("list" | "tuple" | "dict", cell)   a container; what it holds is in self.cells
    ("unknown", reason)        refused as soon as it is used
    ("poison",)                already refused, so not reported again
    ("module", name) ("member", module, name) ("func", node)   only usable by name
"""

import ast
import builtins
import difflib
import io
import re
import tokenize
import warnings
from dataclasses import dataclass

from .checker_rules import (
    ADDS_MEDIA, ALWAYS_THERE, CHOOSES_OUTPUT, CLASS_METHODS, DATA_ATTRIBUTES, DATA_METHODS,
    DRY_RUN, EXCEPTIONS, EXPORT_PREFIX, FOLDER_ARGUMENT, LOADS_SETTINGS, MEDIA_ITEM_KEYS, MODULES,
    NEEDS_PROJECT, PATH_ARGUMENT, PATH_SETTINGS, READ_FUNCTIONS, READ_PREFIXES, READS_PATH,
    REFUSED_BUILTINS, REFUSED_MODULES, RENDERS, REPLACEMENTS, RESOLVE_MODULE, SAFE_SETTINGS,
    SETS_SETTINGS, UNCLEAR_SETTINGS, USES_NETWORK, WRITES_MEDIA,
)
from .checker_text import HINTS, WHY, message, phrase

MAX_STEPS = 300_000  # nodes visited, about a few seconds
MAX_PASSES = 25

NONE, NUM, STR, BOOL, DATA = ("none",), ("num",), ("str",), ("bool",), ("data",)
DRY, NOT_DRY, POISON = ("dry",), ("notdry",), ("poison",)
FOOTAGE = ("data", "file path of a clip")  # exactly as Resolve gave it: any operation loses it
PLAIN = {NONE, NUM, STR, BOOL, DATA, DRY, NOT_DRY, FOOTAGE}
EMPTY = frozenset()
UNWRITTEN = frozenset({None})  # a dict key that is not written directly in the script
CONTAINERS = ("list", "tuple", "dict")
BY_NAME_ONLY = ("module", "member", "func")


@dataclass(frozen=True)
class Refusal:
    line: int
    rule: str
    reason: dict  # {"fr": ..., "en": ...}
    fix: dict


class _TooComplex(Exception):
    pass


def check_script(source, index):
    """Return the refusals, by line. An empty list means that the script passed.

    source is text or bytes. The script is never run.
    """
    try:
        text = source.decode("utf-8") if isinstance(source, bytes) else source
        # Python obeys an encoding comment, so another encoding could hide code.
        encoding = tokenize.detect_encoding(io.BytesIO(text.encode("utf-8")).readline)[0]
        if encoding not in ("utf-8", "utf-8-sig"):
            raise SyntaxError(f"encoding {encoding}")
        text = text.lstrip("\ufeff")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
            # Finds errors that parsing alone misses, such as "return" outside a function.
            # This compiles; it does not run.
            compile(text, "<script>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        detail = getattr(error, "msg", None) or type(error).__name__
        return [Refusal(getattr(error, "lineno", None) or 1, "syntax",
                        *message("syntax", error=detail))]
    checker = _Checker(tree, index)
    try:
        return checker.run()
    except (_TooComplex, RecursionError):
        text = {"fr": "un script trop long ou trop imbriqué", "en": "a script too long or too nested"}
        return [Refusal(1, "unsupported", *message("unsupported", code=text))]


def chooses_output(function, types):
    """True if a script could choose, through this function, where a file is written."""
    name = function["name"]
    if name.startswith(EXPORT_PREFIX) or name in CHOOSES_OUTPUT:
        return True
    if name in READS_PATH or name.startswith(READ_PREFIXES):
        return False
    todo = [(arg["name"], arg["type"]) for form in function["signatures"] for arg in form["args"]]
    seen = set()
    while todo:  # also look at the keys of the dicts that it takes
        argument, kind = todo.pop()
        if re.search(PATH_ARGUMENT, argument):
            return True
        for word in set(re.findall(r"\w+", kind)) & set(types) - seen:
            seen.add(word)
            todo += [(field["name"], field["type"]) for field in types[word]["fields"]]
    return False


class _State:
    """What is known at one point of the script."""

    def __init__(self, env=None, dry="maybe"):
        self.env = env or {}
        self.dry = dry  # "on", "off" or "maybe"

    def copy(self):
        return _State(dict(self.env), self.dry)

    def same(self, other):
        return self.env == other.env and self.dry == other.dry


def _join(*states):
    states = [state for state in states if state is not None]
    if not states:
        return None
    result = states[0].copy()
    for state in states[1:]:
        for name, atoms in state.env.items():
            result.env[name] = result.env.get(name, EMPTY) | atoms
        if state.dry != result.dry:
            result.dry = "maybe"
    return result


class _Frame:
    """One function call being followed, or the script itself."""

    def __init__(self, stack=(), nodes=(), local_names=None):
        self.stack = stack  # lines of the calls that lead here, to tell containers apart
        self.nodes = nodes  # functions being followed
        self.local_names = local_names  # None at the top level
        self.returned = EMPTY
        self.return_states = []
        self.loops = []  # [(break states, continue states)]
        self.tries = []  # states seen inside each open "try"


class _Checker:
    def __init__(self, tree, index):
        self.tree = tree
        self.functions = {(f["object"], f["name"]): f for f in index["functions"]}
        self.objects = index["objects"]
        self.types = index["types"]
        self.owners = {owner for owner, _ in self.functions}
        self.cells = {}
        self.cells_changed = False
        self.findings = {}
        self.ever_refused = {}  # in any pass, also while muted
        self.mute = 0
        self.steps = 0
        self.checked_calls = set()
        self.called = set()

    # --- Results ---------------------------------------------------------------

    def refuse(self, node, rule, **values):
        line = getattr(node, "lineno", 1)
        reason, fix = message(rule, **values)
        key = (line, rule, reason["en"])
        self.ever_refused.setdefault(key, Refusal(line, rule, reason, fix))
        if not self.mute:
            self.findings.setdefault(key, self.ever_refused[key])
        return frozenset({POISON})

    def undetermined(self, node, code, why, hint="determine", **values):
        hint = why if why in HINTS else hint
        return self.refuse(node, "undetermined", code=code, why=phrase(WHY, why, **values),
                           hint=phrase(HINTS, hint, code=code, **values))

    def not_yet_known(self, node, code, why):
        """Like undetermined, but a later pass may still find the answer."""
        reported = any(line == node.lineno and rule == "undetermined"
                       for line, rule, _ in self.findings)
        if not self.mute and not reported:
            self.undetermined(node, code, why)
        return EMPTY

    def run(self):
        for _ in range(MAX_PASSES):
            self.cells_changed = False
            self.findings = {}
            self.checked_calls = set()
            self.called = set()
            self.walk_script()
            if not self.cells_changed:
                break
        else:
            raise _TooComplex
        self.check_dry_run()
        # Safety nets: nothing may be skipped without a word.
        for node in ast.walk(self.tree):
            for name in _bound_names(node):
                if name and name.startswith("__"):
                    self.refuse(node, "hidden_call", code=name)
            if isinstance(node, (ast.Call, ast.Attribute)) and node not in self.checked_calls:
                if not any(line == node.lineno for line, _, _ in self.findings):
                    self.refuse(node, "unsupported", code=_code(node))
        if not self.findings:
            self.findings = self.ever_refused
        return sorted(self.findings.values(), key=lambda refusal: (refusal.line, refusal.rule))

    def walk_script(self):
        self.frame = _Frame()
        # Inside Resolve, the variable "resolve" already exists.
        state = _State({"resolve": frozenset({("obj", "Resolve")})})
        self.module_state = state
        end = self.block(self.tree.body, state)
        self.module_state = end or self.last_state
        for node in self.tree.body:
            if isinstance(node, ast.FunctionDef) and node not in self.called:
                unknown = frozenset({("unknown", "never_called")})
                names = [arg.arg for arg in _parameters(node)]
                self.follow(node, dict.fromkeys(names, unknown), _State(dry="maybe"), node)

    def check_dry_run(self):
        good, lines = 0, []
        for node in ast.walk(self.tree):
            if _binds(node, DRY_RUN):
                lines.append(node)
        for node in self.tree.body:
            if _is_dry_run_line(node):
                good += 1
        if not lines:
            self.refuse(None, "dry_run_missing")
        elif good != 1 or len(lines) != 1:
            wrong = [node for node in lines if not _is_dry_run_target(node, self.tree)] or lines[1:]
            self.refuse(wrong[0], "dry_run_off")

    # --- Containers ------------------------------------------------------------

    def container(self, kind, node, items=EMPTY, keys=EMPTY, fields=None, part="",
                  names=UNWRITTEN, media=None):
        """A container made at this place. Its cell only ever gains atoms."""
        cell = (self.frame.stack, node.lineno, node.col_offset, type(node).__name__, kind, part)
        content = self.cells.setdefault(cell, {
            "items": EMPTY, "keys": EMPTY, "fields": None, "names": EMPTY, "media": EMPTY})
        if fields is not None and content["fields"] is None:
            content["fields"] = [EMPTY] * len(fields)
            self.cells_changed = True
        for position, atoms in enumerate(fields or ()):
            if not atoms <= content["fields"][position]:
                content["fields"][position] |= atoms
                self.cells_changed = True
            items |= atoms
        atom = (kind, cell)
        self.put(atom, items, keys, names, media)
        return frozenset({atom})

    def put(self, atom, items, keys=EMPTY, names=UNWRITTEN, media=None):
        """names: the keys as written in the script. If not given, they count as unwritten.

        media: what the key "media" can hold. If not given, any of the items.
        """
        content = self.cells[atom[1]]
        if media is None:
            media = items if names & {None, "media"} else EMPTY
        if not media <= content["media"]:
            content["media"] |= media
            self.cells_changed = True
        if not names <= content["names"]:
            content["names"] |= names
            self.cells_changed = True
        if not (items <= content["items"] and keys <= content["keys"]):
            content["items"] |= items
            content["keys"] |= keys
            self.cells_changed = True

    def is_plain(self, atoms, seen=frozenset()):
        """True if no Resolve object, function or unknown value can be inside."""
        for atom in atoms:
            if atom in PLAIN or atom == POISON:
                continue
            if atom[0] == "rec":
                if not self.is_plain_record(atom[1], seen):
                    return False
            elif atom[0] in CONTAINERS:
                if atom[1] in seen:
                    continue
                content = self.cells[atom[1]]
                if not self.is_plain(content["items"] | content["keys"], seen | {atom[1]}):
                    return False
            else:
                return False
        return True

    def is_plain_record(self, name, seen):
        if ("rec", name) in seen:
            return True
        seen = seen | {("rec", name)}
        fields = self.types[name]["fields"]
        return all(self.is_plain(self.parse_type(field["type"], None), seen) for field in fields)

    # --- Types written in the documentation --------------------------------------

    def parse_type(self, text, node, part=""):
        """Turn "list[TimelineItem] | None" into atoms. node is None for a mere test."""
        try:
            return self.read_type(ast.parse(text.strip(), mode="eval").body, node, part)
        except (SyntaxError, ValueError):
            return frozenset({("unknown", "not_documented")})

    def read_type(self, tree, node, part):
        if isinstance(tree, ast.Constant):
            if tree.value is None:
                return frozenset({NONE})
            if isinstance(tree.value, str):
                return self.parse_type(tree.value, node, part)
        if isinstance(tree, ast.BinOp) and isinstance(tree.op, ast.BitOr):
            both = self.read_type(tree.left, node, part + "l") | self.read_type(
                tree.right, node, part + "r")
            # "str | dict": ordinary data whose exact shape is unknown
            if len(both - {NONE}) > 1 and self.is_plain(both):
                return frozenset({DATA}) | (both & {NONE})
            return both
        if isinstance(tree, ast.Name):
            return self.read_type_name(tree.id, node, part)
        if isinstance(tree, ast.Subscript) and isinstance(tree.value, ast.Name):
            inner = tree.slice
            if tree.value.id == "Literal":
                return frozenset({STR})
            if tree.value.id == "list":
                items = self.read_type(inner, node, part + "i")
                if node is None:
                    return frozenset({DATA}) if self.is_plain(items) else items
                return self.container("list", node, items, part=part)
            if tree.value.id == "dict" and isinstance(inner, ast.Tuple) and len(inner.elts) == 2:
                keys = self.read_type(inner.elts[0], node, part + "k")
                items = self.read_type(inner.elts[1], node, part + "v")
                if node is None:
                    return frozenset({DATA}) if self.is_plain(keys | items) else keys | items
                return self.container("dict", node, items, keys, part=part)
        if isinstance(tree, ast.Call):  # a helper used for optional keys, always plain
            return frozenset({DATA})
        return frozenset({("unknown", "not_documented")})

    def read_type_name(self, name, node, part):
        simple = {"int": NUM, "float": NUM, "str": STR, "string": STR, "bool": BOOL,
                  "dict": DATA, "list": DATA, "None": NONE}
        if name in self.objects:
            return frozenset({("obj", name)})
        if name in self.types:
            definition = self.types[name]["definition"]
            if definition == "dict":
                return frozenset({("rec", name)})
            if definition.startswith("TypedDict"):
                return frozenset({DATA})
            return self.parse_type(definition, node, part)
        if name in simple or name.lower() in simple:
            return frozenset({simple.get(name) or simple[name.lower()]})
        return frozenset({("unknown", "not_documented")})

    # --- Statements ------------------------------------------------------------

    def block(self, body, state):
        """Follow statements in order. Return the state after them, or None if never reached."""
        reached = True
        for node in body:
            self.last_state = state
            for seen in self.frame.tries:
                seen.append(state.copy())
            after = self.statement(node, state.copy())
            if after is None:
                # Code after "return" is still checked, but changes nothing further.
                reached = False
            else:
                state = after
            for seen in self.frame.tries:
                seen.append(state.copy())
        self.last_state = state
        return state if reached else None

    def statement(self, node, state):
        self.step()
        handler = getattr(self, "do_" + type(node).__name__, None)
        if handler is None:
            self.refuse(node, "unsupported", code=_code(node))
            return state
        if not self.frame.stack and self.frame.local_names is None:
            self.module_state = state
        return handler(node, state)

    def step(self):
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise _TooComplex

    def do_Pass(self, node, state):
        return state

    def do_Expr(self, node, state):
        self.exits = None
        self.value(node.value, state)
        return None if self.exits is node.value else state

    def do_Assert(self, node, state):
        self.value(node.test, state)
        if node.msg:
            self.value(node.msg, state)
        return state  # Python can skip asserts, so they prove nothing

    def do_Raise(self, node, state):
        for part in (node.exc, node.cause):
            if part is not None and not (isinstance(part, ast.Name) and self.is_exception(part, state)):
                self.value(part, state)
        return None

    def is_exception(self, node, state):
        return isinstance(node, ast.Name) and node.id in EXCEPTIONS and node.id not in state.env

    def do_Return(self, node, state):
        atoms = self.value(node.value, state) if node.value else frozenset({NONE})
        self.frame.returned |= atoms
        self.frame.return_states.append(state)
        return None

    def do_Assign(self, node, state):
        atoms = self.value(node.value, state)
        for target in node.targets:
            self.assign(target, atoms, state)
        return state

    def do_AnnAssign(self, node, state):
        if node.value is not None:
            self.assign(node.target, self.value(node.value, state), state)
        return state

    def do_AugAssign(self, node, state):
        value = self.value(node.value, state)
        old = self.value(_as_load(node.target), state)
        lists = [atom for atom in old if atom[0] in CONTAINERS]
        if lists and isinstance(node.op, (ast.Add, ast.BitOr)):
            for atom in lists:
                if atom[0] == "tuple":
                    return self.assign(node.target, frozenset({("unknown", "mixed")}), state) or state
                items, keys = (self.dict_parts(value, node) if atom[0] == "dict"
                               else (self.items_of(value, node.value), EMPTY))
                self.put(atom, items, keys)
            return state
        self.assign(node.target, self.combine(node, node.op, old, value), state)
        return state

    def assign(self, target, atoms, state):
        if isinstance(target, ast.Name):
            state.env[target.id] = atoms
            if target.id == DRY_RUN:
                state.env[target.id] = frozenset({DRY})  # check_dry_run judges the value
        elif isinstance(target, (ast.Tuple, ast.List)):
            for position, element in enumerate(target.elts):
                if isinstance(element, ast.Starred):
                    self.refuse(element, "unsupported", code=_code(element))
                    continue
                self.assign(element, self.part_of(atoms, position, target), state)
        elif isinstance(target, ast.Subscript):
            base = self.value(target.value, state)
            key = self.subscript_key(target.slice, state)
            for atom in base:
                if atom[0] in ("list", "dict"):
                    self.put(atom, atoms, key if atom[0] == "dict" else EMPTY,
                             _written(target.slice))
                elif atom[0] == "obj":
                    self.refuse(target, "hidden_call", code=_code(target))
                elif atom not in (POISON, NONE) and not self.is_plain(atoms):
                    self.undetermined(target, _code(target), "mixed")
        else:
            self.refuse(target, "unsupported", code=_code(target))

    def part_of(self, atoms, position, node):
        """Element at a fixed position, for "a, b = ..." and x[0]."""
        result = EMPTY
        for atom in atoms:
            fields = self.cells[atom[1]]["fields"] if atom[0] == "tuple" else None
            if fields is not None and -len(fields) <= position < len(fields):
                result |= fields[position]
            else:
                result |= self.items_of(frozenset({atom}), node)
        return result

    def do_If(self, node, state):
        self.value(node.test, state)
        yes, no = self.narrow(node.test, state)
        return _join(self.block(node.body, yes), self.block(node.orelse, no))

    def do_While(self, node, state):
        def enter(current):
            self.value(node.test, current)
            return self.narrow(node.test, current)
        return self.loop(node, state, enter)

    def do_For(self, node, state):
        iterable = self.value(node.iter, state)

        def enter(current):
            inside = current.copy()
            self.assign(node.target, self.items_of(iterable, node.iter), inside)
            return inside, current
        return self.loop(node, state, enter)

    def loop(self, node, state, enter):
        """Repeat until nothing new is learned, then once more to report."""
        self.mute += 1
        try:
            while True:
                after = _join(state, self.loop_once(node, state, enter)[0])
                if after.same(state):
                    break
                state = after
        finally:
            self.mute -= 1
        again, left, breaks = self.loop_once(node, state, enter)
        finished = self.block(node.orelse, _join(left, again) if again else left)
        return _join(finished, *breaks)

    def loop_once(self, node, state, enter):
        breaks, continues = [], []
        inside, left = enter(state)
        self.frame.loops.append((breaks, continues))
        end = self.block(node.body, inside)
        self.frame.loops.pop()
        return _join(end, *continues), left, breaks

    def do_Break(self, node, state):
        self.frame.loops[-1][0].append(state)
        return None

    def do_Continue(self, node, state):
        self.frame.loops[-1][1].append(state)
        return None

    def do_Try(self, node, state):
        for item in node.finalbody:
            for inner in ast.walk(item):
                if isinstance(inner, (ast.Return, ast.Break, ast.Continue)):
                    self.refuse(inner, "unsupported", code=_code(inner) + " (finally)")
        everything = []
        if node.finalbody:
            self.frame.tries.append(everything)
        seen = [state.copy()]
        self.frame.tries.append(seen)
        end = self.block(node.body, state.copy())
        self.frame.tries.pop()
        if end is not None:
            end = self.block(node.orelse, end)
        else:
            self.block(node.orelse, _join(*seen))
        ends = [end]
        for handler in node.handlers:
            current = _join(*seen)
            types = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
            for kind in types:
                if kind is not None and not self.is_exception(kind, current):
                    self.refuse(kind, "unsupported", code=_code(kind))
            if handler.name:
                current.env[handler.name] = frozenset({DATA})
            ends.append(self.block(handler.body, current))
        result = _join(*ends)
        if node.finalbody:
            self.frame.tries.pop()
            self.mute += 1  # what matters is reported on the pass with everything joined
            after = self.block(node.finalbody, result) if result else None
            self.mute -= 1
            self.block(node.finalbody, _join(result, *seen, *everything))
            return after
        return result

    def do_Import(self, node, state):
        for alias in node.names:
            name = alias.asname or alias.name.split(".")[0]
            state.env[name] = self.import_module(node, alias.name)
        return state

    def do_ImportFrom(self, node, state):
        module = "." * node.level + (node.module or "")
        found = self.import_module(node, module)
        for alias in node.names:
            name = alias.asname or alias.name
            if found == frozenset({POISON}):
                state.env[name] = found
            elif alias.name == "*" or not self.has_member(module, alias.name):
                state.env[name] = self.refuse_member(node, module, alias.name)
            else:
                state.env[name] = frozenset({("member", module, alias.name)})
        return state

    def import_module(self, node, module):
        if module in MODULES:
            return frozenset({("module", module)})
        rule = REFUSED_MODULES.get(module.split(".")[0], "import")
        if rule == "import":
            return self.refuse(node, rule, module=module, allowed=", ".join(MODULES))
        if rule == "hidden_call":
            return self.refuse(node, rule, code=f"import {module}")
        return self.refuse(node, rule, name=f"import {module}")

    def has_member(self, module, name):
        return name in MODULES[module] or (
            module == RESOLVE_MODULE and (RESOLVE_MODULE, name) in self.functions)

    def refuse_member(self, node, module, name):
        members = MODULES[module] or {n for owner, n in self.functions if owner == module}
        allowed = ", ".join(f"{module}.{member}" for member in sorted(members))
        return self.refuse(node, "import", module=f"{module}.{name}", allowed=allowed)

    def do_FunctionDef(self, node, state):
        spec = node.args
        if node not in self.tree.body or node.decorator_list or spec.vararg or spec.kwarg:
            self.refuse(node, "unsupported", code=f"def {node.name}")
            state.env[node.name] = frozenset({POISON})
            return state
        for default in spec.defaults + [item for item in spec.kw_defaults if item]:
            # A list or dict given as a default would be shared by all calls.
            self.value(default, state)
            simple = default.operand if isinstance(default, ast.UnaryOp) else default
            if not isinstance(simple, ast.Constant) and _code(simple) != DRY_RUN:
                self.refuse(default, "unsupported", code=f"def {node.name}(... = {_code(default)})")
        state.env[node.name] = frozenset({("func", node)})
        return state

    # --- What a test proves ------------------------------------------------------

    def narrow(self, test, state):
        """Return (state if the test is true, state if it is false)."""
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            yes, no = self.narrow(test.operand, state)
            return no, yes
        if isinstance(test, ast.BoolOp):
            is_and = isinstance(test.op, ast.And)
            current, others = state, []
            for part in test.values:
                yes, no = self.narrow(part, current)
                current, other = (yes, no) if is_and else (no, yes)
                others.append(other)
            return (current, _join(*others)) if is_and else (_join(*others), current)
        yes, no = state.copy(), state.copy()
        if isinstance(test, ast.Name):
            atoms = self.lookup(test.id, state) or EMPTY
            if atoms in (frozenset({DRY}), frozenset({NOT_DRY})):
                on, off = (yes, no) if atoms == {DRY} else (no, yes)
                on.dry, off.dry = "on", "off"
            elif atoms:
                yes.env[test.id] = atoms - {NONE}
                if NONE in atoms:
                    no.env[test.id] = frozenset(a for a in atoms if a[0] not in ("obj", "rec"))
        elif isinstance(test, ast.Compare) and len(test.ops) == 1:
            self.narrow_comparison(test, state, yes, no)
        return yes, no

    def narrow_comparison(self, test, state, yes, no):
        left, op, right = test.left, test.ops[0], test.comparators[0]
        if isinstance(left, ast.Constant):
            left, right = right, left
        if (isinstance(left, ast.Call) and isinstance(left.func, ast.Name) and left.func.id == "len"
                and len(left.args) == 1 and isinstance(left.args[0], ast.Name)
                and self.lookup("len", state) is None):
            name = left.args[0].id
            atoms = self.lookup(name, state) or EMPTY
            for branch in (yes, no):  # len(None) would have stopped the script
                branch.env[name] = atoms - {NONE}
            return
        if not (isinstance(left, ast.Name) and isinstance(right, ast.Constant)):
            return
        if isinstance(op, (ast.IsNot, ast.NotEq)):
            yes, no = no, yes
        elif not isinstance(op, (ast.Is, ast.Eq)):
            return
        # From here, "yes" is the branch where the variable equals the constant.
        atoms = self.lookup(left.id, state) or EMPTY
        if right.value is None and atoms:
            if NONE in atoms:
                yes.env[left.id] = frozenset({NONE})
            no.env[left.id] = atoms - {NONE}
        elif isinstance(right.value, bool) and atoms in (frozenset({DRY}), frozenset({NOT_DRY})):
            on, off = (yes, no) if right.value == (atoms == {DRY}) else (no, yes)
            on.dry, off.dry = "on", "off"

    # --- Expressions -------------------------------------------------------------

    def lookup(self, name, state):
        """Atoms of a variable, or None if the script does not define it."""
        if name in state.env:
            return state.env[name]
        if self.frame.local_names is not None and name not in self.frame.local_names:
            return self.module_state.env.get(name)
        return None

    def value(self, node, state):
        """Atoms of an expression used as a value."""
        self.step()
        handler = getattr(self, "of_" + type(node).__name__, None)
        if handler is None:
            return self.refuse(node, "unsupported", code=_code(node))
        atoms = handler(node, state)
        if any(atom[0] in BY_NAME_ONLY for atom in atoms):
            return self.refuse(node, "hidden_call", code=_code(node))
        return atoms

    def of_Constant(self, node, state):
        value = node.value
        if value is None:
            return frozenset({NONE})
        if isinstance(value, bool):
            return frozenset({BOOL})
        if isinstance(value, (int, float)):
            return frozenset({NUM})
        return frozenset({STR if isinstance(value, str) else DATA})

    def of_JoinedStr(self, node, state):
        for part in node.values:
            if isinstance(part, ast.FormattedValue):
                self.value(part.value, state)
                if part.format_spec:
                    self.value(part.format_spec, state)
        return frozenset({STR})

    def of_Name(self, node, state):
        atoms = self.lookup(node.id, state)
        if atoms is not None:
            return atoms
        if node.id in REFUSED_BUILTINS:
            return self.refuse_builtin(node, node.id)
        if node.id.startswith("__") and node.id != "__name__":
            return self.refuse(node, "hidden_call", code=node.id)
        if node.id == "__name__":
            return frozenset({STR})
        if node.id in BUILTINS or node.id in EXCEPTIONS:
            return self.refuse(node, "hidden_call", code=node.id)
        return self.refuse_name(node, node.id)

    def refuse_name(self, node, name):
        if hasattr(builtins, name):  # part of Python, but not on the allowed list
            return self.refuse(node, "unsupported", code=name)
        return self.not_yet_known(node, name, "undefined")

    def refuse_builtin(self, node, name):
        rule = REFUSED_BUILTINS[name]
        key = "code" if rule == "hidden_call" else "name"
        return self.refuse(node, rule, **{key: name})

    def of_List(self, node, state):
        items = EMPTY
        for element in node.elts:
            if isinstance(element, ast.Starred):
                items |= self.items_of(self.value(element.value, state), element)
            else:
                items |= self.value(element, state)
        return self.container("list", node, items)

    of_Set = of_List

    def of_Tuple(self, node, state):
        if any(isinstance(element, ast.Starred) for element in node.elts):
            return self.of_List(node, state)
        return self.container("tuple", node, fields=[self.value(e, state) for e in node.elts])

    def of_Dict(self, node, state):
        items, keys, names, media = EMPTY, EMPTY, EMPTY, EMPTY
        for key, value in zip(node.keys, node.values):
            atoms = self.value(value, state)
            written = self.names_in(atoms) if key is None else _written(key)
            names |= written
            if key is None:  # {**other}
                more, atoms = self.dict_parts(atoms, value)[::-1]
                keys |= more
            else:
                keys |= self.value(key, state)
            items |= atoms
            if written & {None, "media"}:
                media |= atoms
        return self.container("dict", node, items, keys, names=names, media=media)

    def names_in(self, atoms):
        """Keys of a dict as written in the script, with None if some are not."""
        names = EMPTY
        for atom in atoms - {NONE}:
            names |= self.cells[atom[1]]["names"] if atom[0] == "dict" else UNWRITTEN
        return names

    def dict_parts(self, atoms, node):
        """(values, keys) of a dict."""
        items, keys = EMPTY, EMPTY
        for atom in atoms:
            if atom[0] == "dict":
                items |= self.cells[atom[1]]["items"]
                keys |= self.cells[atom[1]]["keys"]
            elif atom[0] == "rec":
                keys |= {STR}
                for field in self.types[atom[1]]["fields"]:
                    items |= self.parse_type(field["type"], node, field["name"])
            elif atom == DATA:
                items, keys = items | {DATA}, keys | {DATA}
            elif atom not in (NONE, POISON):
                items |= {("unknown", "mixed")}
        return items, keys

    def of_ListComp(self, node, state):
        inside = self.comprehension(node, state)
        return self.container("list", node, self.value(node.elt, inside))

    of_SetComp = of_ListComp

    def of_GeneratorExp(self, node, state):
        # Runs later than it is written, unless given straight to one of these functions.
        return self.refuse(node, "unsupported", code=_code(node))

    def of_DictComp(self, node, state):
        inside = self.comprehension(node, state)
        keys, items = self.value(node.key, inside), self.value(node.value, inside)
        return self.container("dict", node, items, keys)

    def comprehension(self, node, state):
        inside = state.copy()
        for generator in node.generators:
            if generator.is_async:
                self.refuse(node, "unsupported", code=_code(node))
            iterable = self.value(generator.iter, inside)
            self.assign(generator.target, self.items_of(iterable, generator.iter), inside)
            for test in generator.ifs:
                self.value(test, inside)
                inside = self.narrow(test, inside)[0]
        return inside

    def items_of(self, atoms, node):
        """What a "for" loop over this value gives."""
        result = EMPTY
        for atom in atoms:
            if atom[0] in ("list", "tuple"):
                result |= self.cells[atom[1]]["items"]
            elif atom[0] == "dict":
                result |= self.cells[atom[1]]["keys"]
            elif atom[0] in ("str", "rec"):
                result |= {STR}
            elif atom[0] == "obj":
                self.refuse(node, "unsupported", code=_code(node))
                result |= {POISON}
            elif atom[0] in ("unknown", "poison"):
                result |= {atom}
            elif atom != NONE:
                result |= {DATA}
        return result

    def of_BoolOp(self, node, state):
        """a and b, a or b"""
        result, current = EMPTY, state.copy()
        for position, part in enumerate(node.values):
            atoms = self.value(part, current)
            yes, no = self.narrow(part, current)
            is_and = isinstance(node.op, ast.And)
            current = yes if is_and else no
            if position == len(node.values) - 1:
                result |= atoms
            elif is_and:  # the first part is the result only if it is empty or None
                result |= frozenset(a for a in atoms if a[0] != "obj")
            else:
                result |= atoms - {NONE}
        return result

    def of_UnaryOp(self, node, state):
        atoms = self.value(node.operand, state)
        if isinstance(node.op, ast.Not):
            opposite = {frozenset({DRY}): NOT_DRY, frozenset({NOT_DRY}): DRY}
            return frozenset({opposite.get(atoms, BOOL)})
        return frozenset({NUM}) if self.is_plain(atoms) else frozenset({("unknown", "mixed")})

    def of_BinOp(self, node, state):
        return self.combine(node, node.op, self.value(node.left, state), self.value(node.right, state))

    def combine(self, node, op, left, right):
        both = left | right
        if POISON in both:
            return frozenset({POISON})
        if isinstance(op, ast.Mod) and left == {STR}:
            return frozenset({STR})
        if any(atom[0] in CONTAINERS for atom in both):
            kinds = {atom[0] for atom in both if atom != NONE}
            if kinds <= {"list", "tuple"} or (isinstance(op, ast.Mult) and kinds <= {"list", "num"}):
                only_lists = frozenset(a for a in both if a[0] in CONTAINERS)
                return self.container("list", node, self.items_of(only_lists, node))
            return frozenset({DATA if self.is_plain(both) else ("unknown", "mixed")})
        if both <= {NUM, BOOL}:
            return frozenset({NUM})
        if both == {STR}:
            return frozenset({STR})
        return frozenset({DATA if self.is_plain(both) else ("unknown", "mixed")})

    def of_Compare(self, node, state):
        for part in [node.left] + node.comparators:
            self.value(part, state)
        return frozenset({BOOL})

    def of_IfExp(self, node, state):
        self.value(node.test, state)
        yes, no = self.narrow(node.test, state)
        return self.value(node.body, yes) | self.value(node.orelse, no)

    def subscript_key(self, node, state):
        if isinstance(node, ast.Slice):
            for part in (node.lower, node.upper, node.step):
                if part is not None:
                    self.value(part, state)
            return EMPTY
        return self.value(node, state)

    def of_Subscript(self, node, state):
        base = self.value(node.value, state)
        self.subscript_key(node.slice, state)
        key = node.slice.value if isinstance(node.slice, ast.Constant) else None
        if isinstance(node.slice, ast.UnaryOp) and isinstance(node.slice.operand, ast.Constant):
            key = -node.slice.operand.value if isinstance(node.slice.op, ast.USub) else None
        is_slice = isinstance(node.slice, ast.Slice)
        result = EMPTY
        for atom in base:
            if atom[0] == "obj":
                result |= self.refuse(node, "hidden_call", code=_code(node))
            elif atom[0] in ("list", "tuple") and is_slice:
                result |= {("list", atom[1])}
            elif atom[0] == "tuple" and type(key) is int:
                result |= self.part_of(frozenset({atom}), key, node)
            elif atom[0] == "dict":
                result |= self.cells[atom[1]]["items"]
            elif atom[0] == "rec":
                result |= self.field(atom[1], key, node)
            elif atom != NONE:
                result |= self.items_of(frozenset({atom}), node)
        if not base - {NONE}:
            return self.not_yet_known(node, _code(node.value), "empty")
        if NONE in base and not self.is_plain(result):
            result |= {NONE}  # clips[0] is not checked if clips is not
        return result

    def field(self, name, key, node):
        for field in self.types[name]["fields"]:
            if field["name"] == key:
                atoms = self.parse_type(field["type"], node, key)
                return atoms if self.is_plain(atoms) else atoms | {NONE}
        if self.is_plain_record(name, frozenset()):
            return frozenset({DATA})
        return frozenset({("unknown", "mixed")})

    def of_Attribute(self, node, state):
        """An attribute that is not called: a constant, or an attempt to hide a call."""
        self.checked_calls.add(node)
        if node.attr.startswith("__"):
            return self.refuse(node, "hidden_call", code=_code(node))
        base = self.reference(node.value, state)
        result = EMPTY
        for atom in base:
            if atom[0] == "obj":
                if node.attr in self.objects[atom[1]]["constants"]:
                    result |= {NUM}
                elif (atom[1], node.attr) in self.functions:
                    result |= self.refuse(node, "hidden_call", code=_code(node))
                else:
                    result |= self.refuse_unknown(node, atom[1], node.attr, _code(node.value))
            elif atom[0] == "module":
                if self.has_member(atom[1], node.attr):
                    result |= self.member_value(atom[1], node.attr)
                else:
                    result |= self.refuse_member(node, atom[1], node.attr)
            elif atom == ("member", "datetime", "timezone") and node.attr == "utc":
                result |= {DATA}
            elif atom[0] == "unknown":
                result |= self.undetermined(node, _code(node.value), atom[1])
            elif atom == POISON:
                result |= {POISON}
            elif atom in PLAIN and node.attr in DATA_ATTRIBUTES:
                result |= {DATA}
            elif atom != NONE:
                result |= self.refuse(node, "unsupported", code=_code(node))
        return result if base else self.not_yet_known(node, _code(node.value), "empty")

    def member_value(self, module, name):
        """A constant such as math.pi has a value; a function stays usable by name only."""
        if name in ("pi", "e", "tau", "inf") or (module == "re" and name.isupper()):
            return frozenset({NUM})
        return frozenset({("member", module, name)})

    def reference(self, node, state):
        """Like value(), but a module or its member may be named before a dot."""
        if isinstance(node, ast.Name):
            self.step()
            atoms = self.lookup(node.id, state)
            if atoms and all(atom[0] in ("module", "member") for atom in atoms):
                return atoms
        elif isinstance(node, ast.Attribute):
            self.step()
            atoms = self.of_Attribute(node, state)
            if any(atom[0] == "func" for atom in atoms):
                return self.refuse(node, "hidden_call", code=_code(node))
            return atoms
        return self.value(node, state)

    # --- Calls -------------------------------------------------------------------

    def of_Call(self, node, state):
        self.checked_calls.add(node)
        function = node.func
        if isinstance(function, ast.Name):
            return self.call_name(node, function.id, state)
        if isinstance(function, ast.Attribute):
            return self.call_attribute(node, function, state)
        self.arguments(node, state)
        return self.refuse(node, "hidden_call", code=_code(function))

    def arguments(self, node, state):
        """Atoms of each positional argument. Keyword arguments are followed too."""
        positional = []
        for arg in node.args:
            if isinstance(arg, ast.Starred):
                self.value(arg.value, state)
                self.refuse(arg, "unsupported", code=_code(arg))
            else:
                positional.append(self.value(arg, state))
        for keyword in node.keywords:
            self.value(keyword.value, state)
            if keyword.arg is None:
                self.refuse(keyword.value, "unsupported", code=f"**{_code(keyword.value)}")
        return positional

    def call_name(self, node, name, state):
        atoms = self.lookup(name, state)
        if atoms is None:
            if name in REFUSED_BUILTINS or name.startswith("__"):
                self.arguments(node, state)
                if name in REFUSED_BUILTINS:
                    return self.refuse_builtin(node, name)
                return self.refuse(node, "hidden_call", code=name)
            if name in EXCEPTIONS:
                self.arguments(node, state)
                return frozenset({DATA})
            if name in BUILTINS:
                return getattr(self, "call_" + name)(node, state)
            self.arguments(node, state)
            return self.refuse_name(node, name)
        if len(atoms) == 1:
            atom, = atoms
            if atom[0] == "func":
                return self.call_function(node, atom[1], state)
            if atom[0] == "member":
                return self.call_member(node, atom[1], atom[2], state)
        self.arguments(node, state)
        if POISON in atoms:
            return frozenset({POISON})
        return self.refuse(node, "hidden_call", code=_code(node.func))

    def call_function(self, node, function, state):
        """Follow a function of the script, with the arguments of this call."""
        given = self.arguments(node, state)
        if self.frame.local_names is None:
            self.module_state = state  # what the function sees as global variables
        spec = function.args
        names = [arg.arg for arg in spec.posonlyargs + spec.args]
        by_name = [arg.arg for arg in spec.args + spec.kwonlyargs]
        bound = dict(zip(names, given))
        wrong = len(given) > len(names)
        self.mute += 1  # already reported by arguments()
        for keyword in node.keywords:
            wrong = wrong or keyword.arg in bound or keyword.arg not in by_name
            bound[keyword.arg] = self.value(keyword.value, state)
        for arg, default in list(zip(names[len(names) - len(spec.defaults):], spec.defaults)) + [
                (arg.arg, default) for arg, default in zip(spec.kwonlyargs, spec.kw_defaults)
                if default]:
            if arg not in bound:
                bound[arg] = self.value(default, _State(dict(self.module_state.env)))
        self.mute -= 1
        required = len(names) + len(spec.kwonlyargs)
        if wrong or len(bound) != required:
            self.called.add(function)
            return self.refuse(
                node, "argument_count", name=function.name,
                given=len(node.args) + len(node.keywords), expected=required,
                signature=f"{function.name}({', '.join(arg.arg for arg in _parameters(function))})")
        if function in self.frame.nodes:
            return self.refuse(node, "unsupported", code=f"{function.name}() → {function.name}()")
        returned, after = self.follow(function, bound, _State(dry=state.dry), node)
        if after is None:
            self.exits = node
        else:
            state.dry = after.dry
        return returned

    def follow(self, function, bound, state, node):
        """Return (atoms returned, state after), or (.., None) if it never comes back."""
        self.called.add(function)
        caller = self.frame
        local_names = {name for inner in _walk_scope(function) for name in _bound_names(inner)}
        self.frame = _Frame(caller.stack + ((node.lineno, node.col_offset),),
                            caller.nodes + (function,), local_names)
        state.env.update(bound)
        end = self.block(function.body, state)
        if end is not None:
            self.frame.returned |= {NONE}
        returned, after = self.frame.returned, _join(end, *self.frame.return_states)
        self.frame = caller
        return returned, after

    def call_member(self, node, module, name, state):
        """A function of an allowed module."""
        given = self.arguments(node, state)
        if module == RESOLVE_MODULE:
            argument = node.args[0] if len(node.args) == 1 else None
            if name == "scriptapp" and not (
                    isinstance(argument, ast.Constant) and argument.value == "Resolve"):
                return self.undetermined(node, _code(node), "mixed")
            return self.call_api(node, module, name, given, state)
        if module == "sys" and name == "exit":
            self.exits = node
            return EMPTY
        if not all(self.is_plain(atoms) for atoms in given):
            return frozenset({("unknown", "mixed")})
        return frozenset({NUM if module in ("math",) else DATA})

    def call_attribute(self, node, function, state):
        name = function.attr
        self.checked_calls.add(function)
        if name.startswith("__"):
            self.arguments(node, state)
            return self.refuse(node, "hidden_call", code=_code(function))
        base = self.reference(function.value, state)
        code = _code(function.value)
        given = None
        result = EMPTY
        for atom in sorted(base, key=repr):
            if atom[0] == "module":
                if not self.has_member(atom[1], name):
                    self.arguments(node, state)
                    result |= self.refuse_member(node, atom[1], name)
                else:
                    result |= self.call_member(node, atom[1], name, state)
                continue
            if atom[0] in CONTAINERS and name == "sort":
                self.sort_key(node, frozenset({atom}), state)
                result |= {NONE}
                continue
            if given is None:
                given = self.arguments(node, state)
            if atom[0] == "obj":
                result |= self.call_api(node, atom[1], name, given, state, base)
            elif atom[0] == "member":
                if name in CLASS_METHODS.get(atom[2], ()) and atom[1] == "datetime":
                    result |= {DATA}
                else:
                    result |= self.refuse_member(node, atom[1], f"{atom[2]}.{name}")
            elif atom[0] in CONTAINERS:
                result |= self.call_container(node, atom, name, given)
            elif atom[0] == "unknown":
                result |= self.undetermined(node, code, atom[1])
            elif atom == POISON:
                result |= {POISON}
            elif atom != NONE:
                result |= self.call_data(node, atom, name, given, function.value)
        if not base - {NONE}:
            self.arguments(node, state)
            return self.not_yet_known(node, code, "empty")
        return result

    def call_data(self, node, atom, name, given, base):
        """A method of text, a date, or other ordinary data."""
        if name == "format":
            # "{0.name}" can reach inside an object, so only simple fields are allowed.
            text = base.value if isinstance(base, ast.Constant) else None
            if atom == STR and isinstance(text, str) and not re.search(r"\{[^{}:!]*[.\[]", text):
                return frozenset({STR})
            return self.refuse(node, "hidden_call", code=_code(node.func))
        if name not in DATA_METHODS:
            return self.refuse(node, "wrong_object", name=name, code=_code(base),
                               owner={"fr": "une valeur ordinaire", "en": "an ordinary value"},
                               others=self.owners_of(name))
        if atom[0] == "rec" and name in ("get", "values", "items"):
            items = self.dict_parts(frozenset({atom}), node)[0]
            if name == "get" and node.args and isinstance(node.args[0], ast.Constant):
                default = given[1] if len(given) > 1 else frozenset({NONE})
                return self.field(atom[1], node.args[0].value, node) | default
            if not self.is_plain(items):
                return frozenset({("unknown", "mixed")})
        if not all(self.is_plain(atoms) for atoms in given):
            return self.undetermined(node, _code(node), "mixed")
        if atom == STR:
            if name in ("split", "rsplit", "splitlines"):
                return self.container("list", node, frozenset({STR}))
            if name not in ("find", "rfind", "index", "rindex", "count") and not name.startswith("is"):
                return frozenset({STR})
        return frozenset({DATA})

    def call_container(self, node, atom, name, given):
        """A method of a list, tuple, set or dict made by the script or by Resolve."""
        content = self.cells[atom[1]]
        same = frozenset({atom})
        first = given[0] if given else EMPTY
        if atom[0] == "dict":
            if name in ("get", "pop", "setdefault"):
                default = given[1] if len(given) > 1 else frozenset({NONE})
                if name == "setdefault":
                    self.put(atom, default, first,
                             _written(node.args[0]) if node.args else UNWRITTEN)
                return content["items"] | default
            if name == "keys":
                return self.container("list", node, content["keys"])
            if name == "values":
                return self.container("list", node, content["items"])
            if name == "items":
                pair = self.container("tuple", node, fields=[content["keys"], content["items"]])
                return self.container("list", node, pair)
            if name == "update" and not node.keywords:
                self.put(atom, *self.dict_parts(first, node), self.names_in(first))
                return frozenset({NONE})
        else:
            if name in ("append", "add"):
                self.put(atom, first)
                return frozenset({NONE})
            if name == "insert" and len(given) == 2:
                self.put(atom, given[1])
                return frozenset({NONE})
            if name in ("extend", "update", "union"):
                for atoms in given:
                    self.put(atom, self.items_of(atoms, node))
                return same if name == "union" else frozenset({NONE})
            if name == "pop":
                return content["items"]
            if name in ("intersection", "difference"):
                return same
            if name in ("index", "count"):
                return frozenset({NUM})
            if name in ("issubset", "issuperset"):
                return frozenset({BOOL})
            if name in ("remove", "discard", "reverse"):
                return frozenset({NONE})
        if name == "copy":
            return same
        if name == "clear":
            return frozenset({NONE})
        others = self.owners_of(name)
        if others:
            kind = {"fr": "une liste ou un dict", "en": "a list or a dict"}
            return self.refuse(node, "wrong_object", name=name, code=_code(node.func.value),
                               owner=kind, others=others)
        return self.refuse(node, "unsupported", code=_code(node.func))

    # --- Python functions that scripts may use -------------------------------------

    def eager(self, node, state):
        """Arguments of a function that uses a generator at once."""
        result = []
        for arg in node.args:
            if isinstance(arg, ast.GeneratorExp):
                self.step()
                result.append(self.of_ListComp(arg, state))
            elif isinstance(arg, ast.Starred):
                self.value(arg.value, state)
                result.append(self.refuse(arg, "unsupported", code=_code(arg)))
            else:
                result.append(self.value(arg, state))
        return result

    def keywords(self, node, state, allowed):
        """Atoms of the allowed keyword arguments, by name."""
        result = {}
        for keyword in node.keywords:
            if keyword.arg not in allowed:
                self.refuse(keyword.value, "unsupported", code=f"{_code(node.func)}({keyword.arg}=...)")
            elif keyword.arg != "key":
                result[keyword.arg] = self.value(keyword.value, state)
        return result

    def call_print(self, node, state):
        self.eager(node, state)
        self.keywords(node, state, ("sep", "end", "flush"))
        return frozenset({NONE})

    def simple(result):  # noqa: N805 - builds the methods below
        def call(self, node, state):
            self.eager(node, state)
            self.keywords(node, state, ())
            return frozenset({result})
        return call

    call_len = call_abs = call_round = call_ord = call_int = call_float = simple(NUM)
    call_str = call_repr = call_chr = simple(STR)
    call_bool = call_any = call_all = simple(BOOL)
    call_divmod = simple(DATA)
    del simple

    def call_sum(self, node, state):
        given = self.eager(node, state)
        self.keywords(node, state, ())
        plain = all(self.is_plain(atoms) for atoms in given)  # sum() can also join lists
        return frozenset({NUM if plain else ("unknown", "mixed")})

    def call_isinstance(self, node, state):
        if len(node.args) == 2:
            self.value(node.args[0], state)
            kinds = node.args[1].elts if isinstance(node.args[1], ast.Tuple) else [node.args[1]]
            names = ("str", "int", "float", "bool", "list", "dict", "tuple", "set")
            if all(isinstance(kind, ast.Name) and kind.id in names for kind in kinds):
                return frozenset({BOOL})
        return self.refuse(node, "unsupported", code=_code(node))

    def call_range(self, node, state):
        self.eager(node, state)
        self.keywords(node, state, ())
        return self.container("list", node, frozenset({NUM}))

    def call_list(self, node, state):
        given = self.eager(node, state)
        self.keywords(node, state, ())
        return self.container("list", node, self.items_of(given[0], node) if given else EMPTY)

    call_tuple = call_set = call_reversed = call_list

    def call_dict(self, node, state):
        given = self.eager(node, state)
        items, keys = EMPTY, EMPTY
        names = frozenset().union(*map(self.names_in, given))
        for atoms in given:
            pairs = frozenset(a for a in atoms if a[0] in ("list", "tuple"))
            items, keys = self.dict_parts(atoms - pairs, node)
            for pair in self.items_of(pairs, node):
                keys |= self.part_of(frozenset({pair}), 0, node)
                items |= self.part_of(frozenset({pair}), 1, node)
        for keyword in node.keywords:
            if keyword.arg is None:
                self.refuse(keyword.value, "unsupported", code=_code(node))
            items, keys = items | self.value(keyword.value, state), keys | {STR}
            names |= {keyword.arg}
        return self.container("dict", node, items, keys, names=names)

    def call_enumerate(self, node, state):
        given = self.arguments(node, state)
        self.keywords(node, state, ("start",))
        items = self.items_of(given[0], node) if given else EMPTY
        pair = self.container("tuple", node, fields=[frozenset({NUM}), items])
        return self.container("list", node, pair)

    def call_zip(self, node, state):
        given = self.arguments(node, state)
        self.keywords(node, state, ())
        pair = self.container("tuple", node, fields=[self.items_of(atoms, node) for atoms in given])
        return self.container("list", node, pair)

    def sort_key(self, node, items, state):
        """Follow key=lambda x: ..., given the list being sorted."""
        self.keywords(node, state, ("key", "reverse", "default"))
        for keyword in node.keywords:
            if keyword.arg != "key":
                continue
            key = keyword.value
            if isinstance(key, ast.Lambda) and len(_parameters(key)) == 1 and not (
                    key.args.defaults or key.args.vararg or key.args.kwarg):
                inside = state.copy()
                inside.env[_parameters(key)[0].arg] = self.items_of(items, node)
                self.value(key.body, inside)
            elif not (isinstance(key, ast.Name) and key.id in ("len", "str", "int", "float", "abs")
                      and self.lookup(key.id, state) is None):
                self.refuse(key, "hidden_call", code=_code(key))

    def call_sorted(self, node, state):
        given = self.eager(node, state)
        self.sort_key(node, given[0] if given else EMPTY, state)
        return self.container("list", node, self.items_of(given[0], node) if given else EMPTY)

    def call_min(self, node, state):
        given = self.eager(node, state)
        if len(given) == 1:
            self.sort_key(node, given[0], state)
            result = self.items_of(given[0], node)
        else:
            result = frozenset().union(*given)
            self.sort_key(node, self.container("list", node, result), state)
        self.mute += 1
        for keyword in node.keywords:
            if keyword.arg == "default":
                result |= self.value(keyword.value, state)
        self.mute -= 1
        return result

    call_max = call_min

    def call_next(self, node, state):
        """Only next(... for ... in ...), with an optional default."""
        if not node.args or not isinstance(node.args[0], ast.GeneratorExp):
            self.arguments(node, state)
            return self.refuse(node, "unsupported", code=_code(node))
        given = self.eager(node, state)
        self.keywords(node, state, ())
        return self.items_of(given[0], node) | (given[1] if len(given) > 1 else EMPTY)

    # --- Resolve functions -----------------------------------------------------------

    def owners_of(self, name):
        return ", ".join(sorted(owner for owner, other in self.functions if other == name))

    def refuse_unknown(self, node, owner, name, code):
        others = self.owners_of(name)
        if owner not in self.owners:
            return self.undetermined(node, code, "no_functions", owner=owner)
        if others:
            return self.refuse(node, "wrong_object", name=name, owner=owner, code=code, others=others)
        names = [n for o, n in self.functions
                 if o == owner and self.functions[o, n]["status"] == "current"]
        close = difflib.get_close_matches(name, names, 3, 0.6)
        hint = phrase(HINTS, "similar" if close else "look_up", owner=owner, names=", ".join(close))
        return self.refuse(node, "unknown_function", owner=owner, name=name, hint=hint)

    def call_api(self, node, owner, name, given, state, base=EMPTY):
        """Check one call to a documented function. Return what it gives back."""
        function = self.functions.get((owner, name))
        if function is None:
            return self.refuse_unknown(node, owner, name, _code(node.func.value))
        full_name = f"{owner}.{name}"
        if name in WRITES_MEDIA:
            return self.refuse(node, "files", name=full_name)
        if name in USES_NETWORK:
            return self.refuse(node, "network", name=full_name)
        if name in RENDERS:
            return self.refuse(node, "render", name=full_name)
        if name in LOADS_SETTINGS:
            return self.unclear_setting(node, full_name, "preset")
        if chooses_output(function, self.types):
            return self.refuse(node, "output_path", name=full_name)
        if node.keywords:
            if name.startswith("Delete"):  # to report both mistakes at once
                self.forget_deleted(node, state)
            return self.refuse_named(node, function)
        if len(given) != len(node.args):
            return frozenset({POISON})  # *args, already refused

        signature = self.check_signature(node, function, full_name, given)
        if signature is None:
            return frozenset({POISON})
        self.check_argument_objects(node, name, signature, given)
        if len(given) >= FOLDER_ARGUMENT.get(name, 99):
            argument = _code(node.args[FOLDER_ARGUMENT[name] - 1])
            self.refuse(node, "setting_path", code=f"{full_name}(..., {argument})")
        if name in ADDS_MEDIA and given:
            self.check_media(node, full_name, given[0])
        if name in SETS_SETTINGS and given:
            self.check_settings(node, full_name, given[0])
        if not (name.startswith(READ_PREFIXES) or name in READ_FUNCTIONS):
            self.check_change(node, full_name, given, state, base)
        if name.startswith("Delete"):
            self.forget_deleted(node, state)

        if full_name == "MediaPoolItem.GetClipProperty" and _constants(node.args) == ["File Path"]:
            return frozenset({FOOTAGE})
        result = self.parse_type(signature["returns"], node) if signature["returns"] else (
            frozenset({DATA}))
        returned = {atom[1] for atom in result if atom[0] == "obj"}
        maybe_missing = returned - ALWAYS_THERE or NONE in base or (
            owner == "Resolve" and returned & NEEDS_PROJECT)
        if maybe_missing or any(
                atom[0] in CONTAINERS and not self.is_plain(frozenset({atom})) for atom in result):
            result |= {NONE}
        return result

    def forget_deleted(self, node, state):
        """A variable given to a deletion, alone or in a list, holds nothing usable after it.

        The preview stops there too. A list that is itself in a variable is not followed.
        """
        for arg in node.args:
            for item in arg.elts if isinstance(arg, (ast.List, ast.Tuple)) else [arg]:
                if isinstance(item, ast.Name) and any(
                        atom[0] == "obj" for atom in state.env.get(item.id, EMPTY)):
                    state.env[item.id] = frozenset({("unknown", "deleted")})

    def refuse_named(self, node, function):
        """Resolve ignores a named argument without saying so. Show the same call without names."""
        names = [keyword.arg for keyword in node.keywords if keyword.arg]
        if len(names) != len(node.keywords) or any(
                isinstance(arg, ast.Starred) for arg in node.args):
            return frozenset({POISON})  # **values or *values, already refused
        forms = [s for s in function["signatures"] if s["status"] == "current"]
        exact = next(filter(None, (_by_position(node, form) for form in forms)), None)
        if exact:
            hint = phrase(HINTS, "exact_call", call=exact)
        else:
            hint = phrase(HINTS, "in_order", call=" / ".join(
                f"{function['name']}({', '.join(arg['name'] for arg in form['args'])})"
                for form in forms))
        return self.refuse(node, "named_argument", name=function["name"],
                           names=", ".join(f"{name}=" for name in names), hint=hint)

    def unclear_setting(self, node, code, why):
        return self.refuse(node, "setting_unclear", code=code, why=phrase(WHY, why),
                           hint=phrase(HINTS, why))

    def check_settings(self, node, full_name, atoms):
        """Settings that choose a folder are refused, and so is any that is not known."""
        for setting in sorted(self.names_in(atoms), key=str):
            if setting is None:
                self.unclear_setting(node, full_name, "unwritten_setting")
            elif setting in PATH_SETTINGS:
                self.refuse(node, "setting_path", code=setting)
            elif setting in UNCLEAR_SETTINGS:
                self.unclear_setting(node, setting, "unclear_setting")
            elif setting not in SAFE_SETTINGS:
                self.unclear_setting(node, setting, "unknown_setting")

    def check_media(self, node, full_name, atoms):
        """The files must be those of clips of the project, exactly as Resolve gave the path."""
        for atom in atoms:
            items = self.cells[atom[1]]["items"] if atom[0] in ("list", "tuple") else {atom}
            for item in items:
                content = self.cells[item[1]] if item[0] == "dict" else None
                if content is None or not content["names"] <= MEDIA_ITEM_KEYS \
                        or not content["media"] <= {FOOTAGE}:
                    self.refuse(node, "media_path", name=full_name)
                    return

    def check_signature(self, node, function, full_name, given):
        """Return the signature that this call follows, or None if it was refused."""
        count = len(given)
        signatures = function["signatures"]
        current = [s for s in signatures if s["status"] == "current"]
        old = [s for s in signatures if s["status"] in ("deprecated", "unsupported")]
        shown = [s for s in signatures if s["status"] == "note"]

        if full_name == "Project.SetSetting":
            # The only exception in SPEC.md: "2x Enhanced" super scale, in this exact form
            if count == 4 and _constants(node.args[:2]) == ["superScale", 2] and all(
                    atoms and atoms <= {NUM, DATA} for atoms in given[2:]):
                return {"args": [], "returns": "bool"}
        if function["status"] != "current":
            hint = self.replacement(function, full_name)
            self.refuse(node, "deprecated", owner=function["object"], name=function["name"], hint=hint)
            return None

        form = " / ".join(self.describe(s) for s in current)
        for signature in current:
            if not _accepts(signature, count):
                continue
            for other in old:
                if not _accepts(other, count) or _same_names(signature, other, count):
                    continue
                # The old form takes as many arguments, so their types must settle it.
                proofs = [self.proves(atoms, arg["type"])
                          for atoms, arg in zip(given, signature["args"])]
                if False in proofs:
                    self.refuse(node, "old_call_style", owner=function["object"],
                                name=function["name"], signature=form)
                    return None
                if None in proofs:
                    self.undetermined(node, _code(node.args[proofs.index(None)]), "old_or_new",
                                      "current_form", signature=form)
                    return None
            return signature
        for signature in shown:  # a form that the README shows with fixed first arguments
            if _accepts(signature, count) and all(
                    fixed is _NOT_FIXED or _constants([arg]) == [fixed]
                    for arg, fixed in zip(node.args, map(_fixed_value, signature["args"]))):
                return dict(signature, args=[], returns=current[0]["returns"])
        if any(_accepts(signature, count) for signature in old):
            self.refuse(node, "old_call_style", owner=function["object"], name=function["name"],
                        signature=form)
        else:
            self.refuse(node, "argument_count", name=full_name, given=count, signature=form,
                        expected=" / ".join(_count_text(s) for s in current))
        return None

    def describe(self, signature):
        """The signature, with the keys of the dicts that it takes."""
        text = signature["text"]
        for name in re.findall(r"\w+", " ".join(arg["type"] for arg in signature["args"])):
            keys = [field["name"] for field in self.types.get(name, {}).get("fields", ())]
            if keys:
                more = ", ..." if len(keys) > 8 else ""
                text += f" ; {name} = {{{', '.join(keys[:8])}{more}}}"
        return text

    def replacement(self, function, full_name):
        name = REPLACEMENTS.get(full_name, "")
        found = self.functions.get(tuple(name.split("."))) if name else None
        if found is None or found["status"] != "current":
            return phrase(HINTS, "no_replacement")
        signature = next(
            self.describe(s) for s in found["signatures"] if s["status"] == "current")
        return phrase(HINTS, "replacement", names=name, signature=signature)

    def proves(self, atoms, wanted):
        """True: surely of the documented type. False: surely not. None: cannot tell."""
        bare = re.sub(r"\s*\|\s*None\b", "", wanted).strip()
        atoms = atoms - {NONE}
        if not atoms:
            return True  # never reached with a value
        match = re.fullmatch(r"list\[(.*)\]", bare)
        if match:
            answers = set()
            for atom in atoms:
                if atom[0] in ("list", "tuple"):
                    items = self.cells[atom[1]]["items"]
                    answers.add(self.proves(items, match[1]))
                else:
                    answers.add(None if atom[0] in ("data", "unknown", "poison") else False)
        else:
            expected = self.read_type_name(bare, None, "") if bare.isidentifier() else EMPTY
            answers = set()
            for atom in atoms:
                if atom[0] in ("data", "unknown", "poison") or not expected:
                    answers.add(None)
                elif any(item[0] == "rec" for item in expected) or bare == "dict":
                    answers.add(atom[0] in ("dict", "rec"))
                else:
                    answers.add(atom in expected)
        return False if False in answers else None if None in answers else True

    def check_argument_objects(self, node, name, signature, given):
        """A TimelineItem where a MediaPoolItem is expected, and the like."""
        for position, (atoms, arg) in enumerate(zip(given, signature["args"]), 1):
            wanted = self.objects_named(arg["type"])
            if not wanted:
                continue
            only_objects = re.sub(r"^list\[|\]$|\s*\|\s*None\b", "", arg["type"]) in self.objects
            for atom in sorted(self.leaves(atoms), key=repr):
                if atom[0] == "unknown":
                    self.undetermined(node, _code(node.args[position - 1]), atom[1])
                elif (atom[0] == "obj" and atom[1] not in wanted) or (
                        only_objects and atom[0] not in ("obj", "none", "poison")):
                    given_text = atom[1] if atom[0] == "obj" else {
                        "fr": "valeur ordinaire", "en": "plain value"}
                    self.refuse(node, "argument_object", position=position, name=name,
                                given=given_text, expected=arg["type"])

    def objects_named(self, text, seen=()):
        """Resolve objects in a documented type, also inside the keys of its dicts."""
        result = set()
        for word in re.findall(r"\w+", text):
            if word in self.objects:
                result.add(word)
            elif word in self.types and word not in seen:
                for field in self.types[word]["fields"]:
                    result |= self.objects_named(field["type"], (*seen, word))
        return result

    def leaves(self, atoms, seen=frozenset()):
        """Everything that is not a container, also inside lists and dicts."""
        result = set()
        for atom in atoms:
            if atom[0] not in CONTAINERS:
                result.add(atom)
            elif atom[1] not in seen:
                result |= self.leaves(self.cells[atom[1]]["items"], seen | {atom[1]})
        return result

    def check_change(self, node, full_name, given, state, base):
        if state.dry != "off":
            self.refuse(node, "dry_run_ignored", name=full_name)
        if NONE in base:
            self.refuse(node, "unchecked", name=full_name, code=_code(node.func.value))
        for arg, atoms in zip(node.args, given):
            if self.may_miss_object(atoms):
                self.refuse(node, "unchecked", name=full_name, code=_code(arg))

    def may_miss_object(self, atoms, seen=frozenset()):
        """True if an object was expected here, but None is still possible."""
        if NONE in atoms and not self.is_plain(atoms):
            return True
        return any(
            self.may_miss_object(self.cells[atom[1]]["items"], seen | {atom[1]})
            for atom in atoms if atom[0] in CONTAINERS and atom[1] not in seen)


BUILTINS = {name[5:] for name in dir(_Checker) if name.startswith("call_")} - {
    "name", "function", "member", "attribute", "data", "container", "api"}

# --- Helpers -------------------------------------------------------------------------

_NOT_FIXED = object()


def _by_position(node, form):
    """The same call with every value in its place and no name, or None if it is not possible."""
    order = [arg["name"] for arg in form["args"]]
    named = {keyword.arg: keyword.value for keyword in node.keywords}
    if len(named) != len(node.keywords) or not set(named) <= set(order[len(node.args):]):
        return None
    values = list(node.args)
    last = max(order.index(name) for name in named)
    for arg in form["args"][len(values):last + 1]:
        if arg["name"] in named:
            values.append(named[arg["name"]])
            continue
        try:  # an optional value was skipped: its default takes the place
            values.append(ast.Constant(ast.literal_eval(arg["default"])))
        except (KeyError, ValueError, SyntaxError):
            return None
    if len(values) < form["min_args"]:
        return None
    return " ".join(ast.unparse(ast.Call(node.func, values, [])).split())


def _code(node):
    """The code as written, shortened."""
    try:
        text = " ".join(ast.unparse(node).split())
    except (AttributeError, ValueError, RecursionError):
        text = type(node).__name__
    return text if len(text) <= 60 else text[:57] + "..."


def _written(key):
    """The text of a dict key, if it is written directly in the script."""
    if isinstance(key, ast.Constant) and isinstance(key.value, str):
        return frozenset({key.value})
    return UNWRITTEN


def _parameters(function):
    spec = function.args
    return spec.posonlyargs + spec.args + spec.kwonlyargs


def _as_load(target):
    """The same variable, read instead of written."""
    if isinstance(target, ast.Name):
        return ast.copy_location(ast.Name(target.id, ast.Load()), target)
    return target


def _bound_names(node):
    """Names that this node gives a value to."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        return [node.id]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler)):
        return [node.name]
    if isinstance(node, ast.arg):
        return [node.arg]
    if isinstance(node, ast.alias):
        return [node.asname or node.name.split(".")[0]]
    return []


def _walk_scope(function):
    """Every node inside a function, except comprehensions: their variables stay inside."""
    todo = list(ast.iter_child_nodes(function))
    while todo:
        node = todo.pop()
        yield node
        if not isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.Lambda)):
            todo += ast.iter_child_nodes(node)


def _binds(node, name):
    return name in _bound_names(node) or (
        isinstance(node, (ast.Global, ast.Nonlocal)) and name in node.names)


def _is_dry_run_line(node):
    """DRY_RUN = True, with or without a type."""
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        target = node.targets[0]
    elif isinstance(node, ast.AnnAssign):
        target = node.target
    else:
        return False
    return (isinstance(target, ast.Name) and target.id == DRY_RUN
            and isinstance(node.value, ast.Constant) and node.value.value is True)


def _is_dry_run_target(name_node, tree):
    return any(
        _is_dry_run_line(node) and name_node in ast.walk(node) for node in tree.body)


def _accepts(signature, count):
    return signature["min_args"] <= count and (
        signature["max_args"] is None or count <= signature["max_args"])


def _same_names(signature, other, count):
    """True if the old form is the current one, documented a second time."""
    names = [[arg["name"] for arg in form["args"][:count]] for form in (signature, other)]
    return names[0] == names[1] and other["max_args"] is not None


def _count_text(signature):
    low, high = signature["min_args"], signature["max_args"]
    return f"{low}+" if high is None else str(low) if low == high else f"{low}-{high}"


def _constants(nodes):
    """Values of literal arguments. 2, 2.0 and True are told apart."""
    result = []
    for node in nodes:
        value = node.value if isinstance(node, ast.Constant) else _NOT_FIXED
        result.append(value if type(value) in (str, int) else _NOT_FIXED)
    return result


def _fixed_value(arg):
    """'Super Scale' or 2 in a form shown by the README; anything else is a placeholder."""
    try:
        return ast.literal_eval(arg["name"])
    except (SyntaxError, ValueError):
        return _NOT_FIXED
