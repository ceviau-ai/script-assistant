"""Ask the model for a script, check it, and send the refusals back.

Nothing here runs a script. A script that the checker refused is never returned as
usable: Result.script is only set when the checker accepted it.
"""

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from .api_search import best_fields, search_keys
from .checker import check_script, chooses_output
from .checker_rules import (
    LOADS_SETTINGS, PATH_SETTINGS, RENDERS, UNCLEAR_SETTINGS, USES_NETWORK, WRITES_MEDIA,
)
from .clip_question import BIN, OBJECTS, TIMELINE, clip_places
from .meaning_search import closest, find_functions, find_notes
from .ollama import chat
from .style_limits import limits_text

MAX_ATTEMPTS = 3
MAX_FUNCTIONS = 12  # found by the search; the ones needed to reach them are added
MAX_FIELDS = 12  # keys shown for one dict; some have more than 100
MAX_NOTES = 3
MAX_EXAMPLE = 2000  # characters: a prompt that is too long is an error for Ollama
EXAMPLE_PATH = Path(__file__).resolve().parent / "prompts" / "example.py"

ACCEPTED, REFUSED, QUESTION = "accepted", "refused", "question"

# How to reach each object, and the basics that most scripts need: name, position, length.
# Functions missing from the index are left out.
ROUTES = {
    "ProjectManager": ("Resolve.GetProjectManager",),
    "Project": ("Resolve.GetCurrentProject",),
    "Timeline": ("Project.GetCurrentTimeline", "Project.GetTimelineCount",
                 "Project.GetTimelineByIndex", "Timeline.GetName",
                 "Timeline.GetStartFrame", "Timeline.GetEndFrame"),
    "TimelineItem": ("Timeline.GetTrackCount", "Timeline.GetItemListInTrack",
                     "TimelineItem.GetName", "TimelineItem.GetStart", "TimelineItem.GetEnd",
                     "TimelineItem.GetDuration", "TimelineItem.GetMediaPoolItem"),
    "MediaPool": ("Project.GetMediaPool",),
    "Folder": ("MediaPool.GetCurrentFolder", "MediaPool.GetRootFolder",
               "Folder.GetSubFolderList", "Folder.GetName"),
    "MediaPoolItem": ("Folder.GetClipList", "MediaPoolItem.GetName"),
    "Graph": ("TimelineItem.GetNodeGraph",),
    "Effect": ("TimelineItem.GetEffects",),
    "ColorGroup": ("Project.GetColorGroupsList",),
    "Gallery": ("Project.GetGallery",),
    "GalleryStillAlbum": ("Gallery.GetCurrentStillAlbum",),
    "GalleryStill": ("GalleryStillAlbum.GetStills",),
    "MediaStorage": ("Resolve.GetMediaStorage",),
    "PhotoAlbum": ("Project.GetCurrentPhotoAlbum",),
    "PhotoAlbumItem": ("PhotoAlbum.GetPhotoList",),
}

SYSTEM = """You write Python scripts for DaVinci Resolve. A strict checker reads each \
script and refuses it if it breaks a rule.

Rules:
{limits}

Do exactly what the request asks, and nothing else. Write the messages that the script \
prints in the language of the request. Answer with one complete script in a ```python \
block, without explanations.

Example of an accepted script, for another request:
```python
{example}```"""

CLIP_MEANING = {
    BIN: "In this request, \"clip\" means a clip in a bin: a MediaPoolItem.",
    TIMELINE: "In this request, \"clip\" means a clip in the timeline: a TimelineItem.",
}

RETRY = """The checker refused this script:
{refusals}

Correct every point and answer with the complete corrected script in a ```python block. \
It must still do what the request asks."""


@dataclass(frozen=True)
class Problem:
    """One reason to refuse an answer. Same wording as the checker's refusals."""
    line: int  # 0 if it is about the whole answer
    rule: str
    reason: dict  # {"fr": ..., "en": ...}
    fix: dict


CUT = Problem(0, "answer_cut", {
    "fr": "La réponse du modèle est trop longue et a été coupée.",
    "en": "The model's answer is too long and was cut.",
}, {"fr": "Écrire un script plus court.", "en": "Write a shorter script."})
NO_SCRIPT = Problem(0, "no_script", {
    "fr": "La réponse du modèle ne contient pas un script.",
    "en": "The model's answer does not contain one script.",
}, {"fr": "Répondre avec un seul script complet dans un bloc ```python.",
    "en": "Answer with a single complete script in a ```python block."})


@dataclass(frozen=True)
class Attempt:
    refused_script: str  # "" if it was accepted, or if there was no script
    problems: list
    seconds: float


@dataclass
class Result:
    status: str  # ACCEPTED, REFUSED or QUESTION
    script: str = ""  # only when ACCEPTED
    attempts: list = field(default_factory=list)
    by_meaning: bool = True  # False if only the word search could be used


def write_script(config, index, request, clip=None, ask=chat, progress=lambda attempt: None,
                 approved=()):
    """clip is the assistant's answer to the "clip" question: "bin", "timeline" or None.

    ask(config, messages) returns an ollama.Reply. Raises ollama.ModelError.
    progress(number) is called before each attempt.
    approved are scripts of the library that can be the example: {"text", "source"}.
    """
    places = {clip} if clip else clip_places(request)
    if places is None:
        return Result(QUESTION)
    prompt, by_meaning = make_prompt(config, index, request, places, approved)
    messages = prompt
    attempts = []
    for number in range(1, MAX_ATTEMPTS + 1):
        progress(number)
        started = time.monotonic()
        reply = ask(config, messages)
        script, problems = check_reply(reply, index)
        seconds = time.monotonic() - started
        attempts.append(Attempt("" if not problems else script, problems, seconds))
        if not problems:
            return Result(ACCEPTED, script, attempts, by_meaning)
        # Only the last script is sent back: older ones would fill the context.
        messages = prompt + [
            {"role": "assistant", "content": reply.text},
            {"role": "user", "content": RETRY.format(refusals=refusals_text(problems))},
        ]
    return Result(REFUSED, "", attempts, by_meaning)


def check_reply(reply, index):
    """Return (script, problems). The script is usable only if there are no problems."""
    script = find_script(reply.text)
    if not reply.complete:
        return script, [CUT]
    if not script:
        return "", [NO_SCRIPT]
    return script, check_script(script, index)


def find_script(answer):
    """The one code block of the answer, or "" if there is not exactly one."""
    blocks = re.findall(r"^```[^\n]*\n(.*?)^```[ \t]*$", answer, re.DOTALL | re.MULTILINE)
    return blocks[0] if len(blocks) == 1 and blocks[0].strip() else ""


def refusals_text(problems):
    lines = {}
    for problem in problems:  # the same problem on several lines is sent once
        lines.setdefault((problem.reason["en"], problem.fix["en"]), []).append(problem.line)
    return "\n".join(
        (f"- Line {', '.join(map(str, numbers))}: " if all(numbers) else "- ")
        + f"{reason} {fix}"
        for (reason, fix), numbers in lines.items())


# --- What the model is given ----------------------------------------------------


def make_prompt(config, index, request, places, approved=()):
    """Return (messages, True if the search by meaning was used)."""
    found, by_meaning = find_functions(config, index, request)
    functions = choose_functions(index, request, found, places)
    parts = ["Resolve functions that you can use:",
             describe_functions(index, functions, request)]
    notes = choose_notes(config, request)
    if notes:
        parts += ["Technical notes:", *notes]
    if len(places) == 1:
        parts.append(CLIP_MEANING[next(iter(places))])
    parts.append(f"Request: {request.strip()}")
    system = SYSTEM.format(limits=limits_text(), 
                           example=choose_example(config, index, request, approved))
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n\n".join(parts)}], by_meaning


def choose_example(config, index, request, approved):
    """The approved script that is closest to the request, or the built-in example.

    Only one, because the model is small. A script approved before an update of Resolve or of
    the checker may not pass any more, so it is checked again.
    """
    approved = [entry for entry in approved if len(entry["source"]) <= MAX_EXAMPLE]
    if approved:
        closeness, least = closest(config, request, [entry["text"] for entry in approved])
        for position in sorted(range(len(approved)), key=lambda number: -closeness[number]):
            if closeness[position] < least:
                break
            if not check_script(approved[position]["source"], index):
                return approved[position]["source"].rstrip() + "\n"
    return EXAMPLE_PATH.read_text(encoding="utf-8")


def always_refused(function, types):
    """True if the checker refuses this function however it is called."""
    return (function["name"] in WRITES_MEDIA | USES_NETWORK | RENDERS | LOADS_SETTINGS
            or chooses_output(function, types))


def choose_functions(index, request, found, places=frozenset()):
    """Current functions that fit the request, and those needed to reach their objects.

    found is what the search returned, best first.
    """
    functions = {(f["object"], f["name"]): f for f in index["functions"]
                 if f["status"] == "current" and not always_refused(f, index["types"])}
    unwanted = set()  # objects whose functions only repeat those of the object meant
    if len(places) == 1:
        unwanted = set(OBJECTS.values()) - {OBJECTS[next(iter(places))]}
    if not re.search(r"photo", request, re.IGNORECASE):
        unwanted |= {"PhotoAlbum", "PhotoAlbumItem"}

    chosen = {}
    for function in search_keys(index, request) + found:
        key = (function["object"], function["name"])
        elsewhere = any(name == key[1] and owner not in unwanted for owner, name in functions)
        if key not in functions or (key[0] in unwanted and elsewhere):
            continue
        chosen[key] = function
        if len(chosen) == MAX_FUNCTIONS:
            break

    todo = [owner for owner, _ in chosen] + [OBJECTS[place] for place in sorted(places)]
    done = set()
    while todo:
        owner = todo.pop()
        if owner in done:
            continue
        done.add(owner)
        for route in ROUTES.get(owner, ()):
            key = tuple(route.split("."))
            if key in functions:
                chosen.setdefault(key, functions[key])
                todo.append(key[0])
    return list(chosen.values())


def describe_functions(index, functions, request):
    """Functions by object, with the current call forms only, then the types they use."""
    types = index["types"]
    by_object = {}
    texts = []
    for function in functions:
        for form in function["signatures"]:
            if form["status"] == "current":
                line = f"- {form['text']}"
                if form["description"]:
                    line += f"  # {' '.join(form['description'].split())}"
                by_object.setdefault(function["object"], []).append(line)
                texts += [arg["type"] for arg in form["args"]] + [form["returns"]]
    order = ["Resolve", *ROUTES]
    blocks = [
        f"{owner}:\n" + "\n".join(by_object[owner])
        for owner in sorted(by_object, key=lambda name: (
            order.index(name) if name in order else len(order), name))
    ]

    described = {}
    while texts:
        for word in re.findall(r"\w+", texts.pop()):
            if word in types and word not in described:
                described[word], inner = describe_type(word, types[word], request)
                texts += inner
    if described:
        blocks.append("Types:\n" + "\n".join(described[name] for name in sorted(described)))
    return "\n\n".join(blocks)


def describe_type(name, definition, request):
    """Return (one line of text, the types of the keys shown)."""
    if not definition["fields"]:
        note = f"  # {definition['description']}" if definition["description"] else ""
        return f"- {name} = {definition['definition']}{note}", []
    allowed = [f for f in definition["fields"]
               if f["name"] not in PATH_SETTINGS | UNCLEAR_SETTINGS]
    shown = best_fields(allowed, request, MAX_FIELDS)
    keys = "; ".join(
        f"\"{f['name']}\": {f['type']}" + (f" ({f['description']})" if f["description"] else "")
        for f in shown)
    more = "; other keys exist but are not listed here" if len(shown) < len(allowed) else ""
    return f"- {name} = dict; give only the keys that the request needs: {keys}{more}", [f["type"] for f in shown]


def choose_notes(config, request):
    """The text of the notes that are closest to the request."""
    notes = []
    for path in sorted(config.notes_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        if path.name != "TEMPLATE.md" and text:
            notes.append({"name": path.stem, "type": "", "description": text})
    return [note["description"] for note in find_notes(config, request, notes, MAX_NOTES)]
