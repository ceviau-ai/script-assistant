"""The values of a script that are named at its top, for example VIDEO_TRACK = 2.

The library shows them in plain words, "Video track: 2". A value that seems to be written
deeper in the code is only reported: the TD decides. The script is read, never run.
"""

import ast

from .preview_sentences import TRACKS

DRY_RUN = "DRY_RUN"

# Whole names, then {what is said about an object: ...} and {object: ...}, as (French, English)
NAMES = {
    "TRACK": ("Piste", "Track"),
    "TRACK_TYPE": ("Type de piste", "Track type"),
    "VIDEO_TRACK": ("Piste vidéo", "Video track"),
    "AUDIO_TRACK": ("Piste audio", "Audio track"),
    "SUBTITLE_TRACK": ("Piste de sous-titres", "Subtitle track"),
    "TRACKS": ("Pistes", "Tracks"),
    "VIDEO_TRACKS": ("Pistes vidéo", "Video tracks"),
    "AUDIO_TRACKS": ("Pistes audio", "Audio tracks"),
    "COLOR": ("Couleur", "Color"),
    "OLD_COLOR": ("Ancienne couleur", "Old color"),
    "NEW_COLOR": ("Nouvelle couleur", "New color"),
    "NAME": ("Nom", "Name"),
    "OLD_NAME": ("Ancien nom", "Old name"),
    "NEW_NAME": ("Nouveau nom", "New name"),
    "PREFIX": ("Préfixe", "Prefix"),
    "SUFFIX": ("Suffixe", "Suffix"),
    "WORD": ("Mot", "Word"),
    "TEXT": ("Texte", "Text"),
    "NOTE": ("Note", "Note"),
    "FRAME": ("Frame", "Frame"),
    "FRAMES": ("Frames", "Frames"),
    "SECONDS": ("Secondes", "Seconds"),
    "DURATION": ("Durée", "Duration"),
    "TIMECODE": ("Timecode", "Timecode"),
    "OPACITY": ("Opacité", "Opacity"),
}
ABOUT = {
    "COLOR": ("Couleur", "color"), "NAME": ("Nom", "name"), "NOTE": ("Note", "note"),
    "PREFIX": ("Préfixe", "prefix"), "SUFFIX": ("Suffixe", "suffix"),
    "DURATION": ("Durée", "duration"), "FRAME": ("Frame", "frame"),
}
OBJECTS = {
    "MARKER": ("du marker", "Marker"), "FLAG": ("du flag", "Flag"), "CLIP": ("du clip", "Clip"),
    "BIN": ("du bin", "Bin"), "TIMELINE": ("de la timeline", "Timeline"),
    "TRACK": ("de la piste", "Track"), "PROJECT": ("du projet", "Project"),
    "NODE": ("du node", "Node"),
}
SAME = {"COLOUR": "COLOR", "FOLDER": "BIN", "LENGTH": "DURATION"}
WORDS = {"fr": {True: "oui", False: "non", "": "(vide)"},
         "en": {True: "yes", False: "no", "": "(empty)"}}

# Arguments that say what kind of thing is meant, not which one
KINDS = {"propertyName", "pageName"}
NAME_TESTS = {"startswith", "endswith", "replace"}
ORDINARY = (0, 1, -1, "", None)


def named_values(source):
    """The [name, value] pairs written as simple lines before the first line that does work."""
    return [(target, value) for target, value, _ in _top(ast.parse(source))]


def label(name, language):
    """VIDEO_TRACK gives "Piste vidéo" or "Video track". An unknown name is shown as it is."""
    position = 0 if language == "fr" else 1
    parts = [SAME.get(part, part) for part in name.upper().strip("_").split("_")]
    if parts[-1] in ("NUMBER", "INDEX") and "TRACK" in parts[:-1]:
        parts.pop()
    known = NAMES.get("_".join(parts))
    if known:
        return known[position]
    if len(parts) == 2 and parts[0] in OBJECTS and parts[1] in ABOUT:
        thing, about = OBJECTS[parts[0]][position], ABOUT[parts[1]][position]
        return f"{about} {thing}" if language == "fr" else f"{thing} {about}"
    return " ".join(part for part in name.split("_") if part).lower().capitalize() or name


def value_text(value, language):
    if isinstance(value, (list, tuple)):
        return ", ".join(value_text(item, language) for item in value) or WORDS[language][""]
    if isinstance(value, bool) or value == "":
        return WORDS[language][value]
    if isinstance(value, str):
        return TRACKS[language].get(value, value)
    return str(value)


def describe_values(source, language):
    """[["Video track", "2"], ...] for the page."""
    return [[label(name, language), value_text(value, language)]
            for name, value in named_values(source)]


def buried_values(source, index):
    """[(line, value)] that seem to be fixed in the code instead of named at its top.

    A guess: it can miss some, and can report a value that never needs to change.
    """
    tree = ast.parse(source)
    top = {id(node) for _, _, node in _top(tree)}
    functions = {function["name"]: function["signatures"][0]["args"]
                 for function in index["functions"] if function["signatures"]}
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in functions and node.func.attr != "scriptapp":
                names = [arg["name"] for arg in functions[node.func.attr]]
                for position, arg in enumerate(node.args):
                    name = names[position] if position < len(names) else ""
                    if name not in KINDS and not name.endswith("Type"):
                        found += _constants(arg)
            elif node.func.attr in NAME_TESTS:
                found += [entry for arg in node.args for entry in _constants(arg)]
        elif isinstance(node, ast.Compare):
            found += [entry for side in (node.left, *node.comparators)
                      for entry in _constants(side) if entry[1] not in ORDINARY]
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and id(node) not in top:
            value = _fixed(node.value) if node.value else None
            if value is not None and _target(node) != DRY_RUN:
                found += [(node.lineno, item)
                          for item in (value if isinstance(value, (list, tuple)) else [value])
                          if item not in ORDINARY]
    kinds = TRACKS["en"]
    return sorted({(line, value) for line, value in found
                   if not isinstance(value, bool) and value not in (0, "", None)
                   and value not in kinds}, key=lambda entry: (entry[0], str(entry[1])))


def _top(tree):
    """(name, value, node) of each simple line before the first line that does work."""
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)) or (
                isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)):
            continue
        value = _fixed(node.value) if isinstance(node, (ast.Assign, ast.AnnAssign)) \
            and node.value else None
        name = _target(node)
        if value is None or name is None:
            return
        if name != DRY_RUN:
            yield name, value, node


def _target(node):
    targets = getattr(node, "targets", None) or [getattr(node, "target", None)]
    return targets[0].id if len(targets) == 1 and isinstance(targets[0], ast.Name) else None


def _fixed(node):
    """The text, number, yes/no or list of them that is written there, or None."""
    try:
        value = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None
    items = value if isinstance(value, (list, tuple)) else [value]
    return value if all(isinstance(item, (str, int, float)) for item in items) else None


def _constants(node):
    """The values written directly in an argument, not those of a call inside it."""
    if isinstance(node, ast.UnaryOp) and _fixed(node) is not None:
        return [(node.lineno, _fixed(node))]
    if isinstance(node, ast.Constant):
        text = node.value
        if isinstance(text, str) and not any(char.isalnum() for char in text):
            return []  # only a separator
        return [(node.lineno, text)] if isinstance(text, (str, int, float)) else []
    if isinstance(node, ast.Dict):  # the keys are names of settings
        return [entry for value in node.values for entry in _constants(value)]
    if isinstance(node, (ast.Call, ast.Compare, ast.Subscript, ast.Lambda)):
        return []
    return [entry for child in ast.iter_child_nodes(node) for entry in _constants(child)]
