"""Search by meaning, with a local embedding model, combined with the word search.

The model turns a text into a list of numbers (a vector); texts that mean the same thing,
in French or in English, get close vectors. The vectors of the functions are computed once
and kept in data_dir. Without Ollama or its model, the word search is used alone.
"""

import base64
import hashlib
import json
import math
import os
import threading
from array import array
from pathlib import Path

from .api_search import best_fields, search, shared_words, tokenize
from .ollama import ModelError, embed

VECTORS_NAME = "api_vectors.json"
FORMAT = 1  # raise this when the texts given to the model change
BATCH = 64
CLOSE = 0.62
CLOSE_WORDS = 0.6  # of the words of the request
RANK_OFFSET = 20  # the usual way to merge two rankings: 1 / (offset + rank)


def describe(function):
    """The text that stands for a function: "timeline item get duration".

    Names alone worked better than names with descriptions on evaluation/search_cases.json.
    """
    return " ".join(tokenize(function["object"]) + tokenize(function["name"]))


def find_functions(config, index, request):
    """Return ([functions, best first], True if the meaning search was used)."""
    by_words = [function for _, function in search(index, request, len(index["functions"]))]
    current = [f for f in index["functions"] if f["status"] == "current"]
    try:
        closeness = compare(config, request, [describe(function) for function in current])
    except ModelError:
        return by_words, False
    order = sorted(range(len(current)), key=lambda position: -closeness[position])
    return merge(by_words, [current[position] for position in order]), True


def find_notes(config, request, notes, limit):
    """The notes ({"name", "description"}) closest to the request, at most limit."""
    by_words = best_fields(notes, request, len(notes), True)
    try:
        closeness = compare(config, request, [note["description"] for note in notes])
    except ModelError:
        return by_words[:limit]
    order = sorted(range(len(notes)), key=lambda position: -closeness[position])
    return merge(by_words, [notes[position] for position in order])[:limit]


def closest(config, request, texts):
    """Return (how close the request is to each text, the least that counts as close).

    Measured with bge-m3 on 19 requests and 6 short descriptions, in both languages: the right
    description got 0.62 or more, and the others stayed under 0.62, except for two similar tasks.
    """
    try:
        return compare(config, request, texts), CLOSE
    except ModelError:
        return [shared_words(request, text) for text in texts], CLOSE_WORDS


def merge(*rankings):
    """One ranking out of several: being high in any of them helps, high in all helps more."""
    scores, entries = {}, {}
    for ranking in rankings:
        for rank, entry in enumerate(ranking):
            entries[id(entry)] = entry
            scores[id(entry)] = scores.get(id(entry), 0) + 1 / (RANK_OFFSET + rank)
    return [entries[key] for key in sorted(scores, key=lambda key: -scores[key])]


def compare(config, request, texts):
    """How close the request is to each text. Raises ModelError."""
    if not config.ollama_search_model:
        raise ModelError("model_unset")
    if not texts:
        return []
    known = _load(config)
    missing = [text for text in dict.fromkeys(texts) if _key(text) not in known]
    if missing:
        for start in range(0, len(missing), BATCH):
            batch = missing[start:start + BATCH]
            for text, vector in zip(batch, embed(config, batch)):
                known[_key(text)] = _unit(vector)
        _save(config, known)
    wanted = _unit(embed(config, [request])[0])
    return [sum(a * b for a, b in zip(wanted, known[_key(text)])) for text in texts]


def _key(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _unit(vector):
    length = math.sqrt(sum(value * value for value in vector)) or 1.0
    return array("f", (value / length for value in vector))


def _load(config):
    """The saved vectors, or {} if there are none for this model."""
    try:
        saved = json.loads((config.data_dir / VECTORS_NAME).read_text(encoding="utf-8"))
        if (saved["format"], saved["model"]) != (FORMAT, config.ollama_search_model):
            return {}
        return {key: array("f", base64.b64decode(value))
                for key, value in saved["vectors"].items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _save(config, vectors):
    """Only numbers and fingerprints are saved, no text. Failing to save is harmless."""
    path = config.data_dir / VECTORS_NAME
    temporary = Path(f"{path}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        temporary.write_text(json.dumps({
            "format": FORMAT, "model": config.ollama_search_model,
            "vectors": {key: base64.b64encode(vector.tobytes()).decode("ascii")
                        for key, vector in vectors.items()},
        }), encoding="utf-8")
        os.replace(temporary, path)
    except OSError:
        temporary.unlink(missing_ok=True)
