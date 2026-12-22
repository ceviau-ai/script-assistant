"""Find API functions from a plain French or English request."""

import math
import re
import unicodedata

STOPWORDS = set(
    "a an and are as at all by do for from i in into is it me my of on or that the their this to "
    "want with each every please can you "
    "au aux avec ce ces cette chaque dans de des du en est et il je la le les leur ma mes mon "
    "ou par pour que qui sa ses son sur tous tout toute toutes un une veux vers peux tu vous "
    "returns return string given true false if"
    .split()
)

# Request word -> words used by the API. Accents and plurals are removed first.
SYNONYMS = {
    # French actions
    "ajoute": "add create", "applique": "apply set", "change": "set", "modifie": "set update",
    "charge": "load", "cherche": "find get", "cree": "create add", "copie": "copy duplicate",
    "coupe": "cut", "deplace": "move", "desactive": "enabled set", "active": "enabled set",
    "duplique": "duplicate", "efface": "delete clear", "enleve": "delete remove clear",
    "enregistre": "save", "sauvegarde": "save", "exporte": "export", "importe": "import",
    "lie": "link", "liste": "list get", "lance": "start", "arrete": "stop", "mets": "set",
    "nettoie": "clear", "ouvre": "open load", "remplace": "replace", "renomme": "name rename",
    "selectionne": "selected current", "supprime": "delete remove", "synchronise": "sync",
    "transcris": "transcribe", "verrouille": "lock", "deverrouille": "lock",
    "trouve": "find get", "compte": "count",
    # French nouns
    "chutier": "folder sub", "dossier": "folder", "sous-titre": "subtitle", "soustitre": "subtitle",
    "couleur": "color", "piste": "track", "plan": "clip item", "marqueur": "marker",
    "nom": "name", "projet": "project", "rendu": "render", "etalonnage": "grade",
    "noeud": "node", "duree": "duration", "debut": "start", "fin": "end", "vitesse": "speed",
    "reglage": "setting", "parametre": "setting", "propriete": "property", "effet": "effect",
    "galerie": "gallery", "image": "frame still", "metadonnee": "metadata", "modele": "preset",
    "fichier": "file", "tete": "playhead", "lecture": "playhead", "volet": "transition",
    "groupe": "group", "fondu": "transition", "drapeau": "flag", "voix": "voice", "langue": "language",
    # English words that the API says differently
    "bin": "folder sub", "rename": "name", "remove": "delete", "erase": "delete",
    "change": "set", "make": "create", "new": "create", "show": "get", "find": "get",
    "copy": "duplicate", "dissolve": "transition", "playhead": "timecode", "colour": "color", "caption": "subtitle",
    "disable": "enabled set", "enable": "enabled set", "clip": "item", "shot": "clip item",
}

# Request word -> objects it usually refers to, used to rank similar functions
OBJECT_HINTS = {
    "bin": ("Folder", "MediaPool"), "chutier": ("Folder", "MediaPool"),
    "timeline": ("Timeline",), "project": ("Project", "ProjectManager"),
    "projet": ("Project", "ProjectManager"), "clip": ("TimelineItem", "MediaPoolItem"),
    "plan": ("TimelineItem", "MediaPoolItem"), "node": ("Graph",), "noeud": ("Graph",),
    "rendu": ("Project",), "render": ("Project",), "photo": ("PhotoAlbum", "PhotoAlbumItem"),
    "still": ("GalleryStillAlbum", "Gallery"),
}
HINT_BOOST = 1.4

# Request word -> function name that does exactly this
NAME_HINTS = {"rename": "SetName", "renomme": "SetName"}
NAME_BOOST = 2.0

RARE_WORD = 5  # a word in this many function names or fewer is specific

# How much a match counts, by where the word is found
WEIGHTS = (("name", 4.0), ("object", 2.0), ("description", 1.5), ("args", 1.0))


def _fold(text):
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _stem(word):
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 7 and word.endswith("ing"):  # rendering, but not setting
        word = word[:-3]
    return word


def tokenize(text):
    """Split into lower-case words. "AddMarker" gives "add", "marker"."""
    text = _fold(text)
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", text)
    return [_stem(word) for word in re.findall(r"[a-z0-9]+", text.lower())]


def _forms(word):
    """The word, and its base if it is a French verb: ajouter, ajoutez -> ajoute."""
    return (word, re.sub(r"(er|ez)$", "e", word))


def _alternatives(word):
    """Return {API word: weight} for one word of the request."""
    result = {word: 1.0}
    for form in _forms(word):
        for synonym in SYNONYMS.get(form, "").split():
            result.setdefault(_stem(synonym), 0.8)
    return result


def _fields(function):
    signatures = function["signatures"]
    return {
        "name": set(tokenize(function["name"])),
        "object": set(tokenize(function["object"])),
        "description": {w for s in signatures for w in tokenize(s["description"])},
        "args": {w for s in signatures for a in s["args"]
                 for w in tokenize(f"{a['name']} {a['type']}")},
    }


def search(index, query, limit=10):
    """Return [(score, function)], best first."""
    words = [word for word in dict.fromkeys(tokenize(query)) if word not in STOPWORDS]
    if not words:
        return []
    wanted = [_alternatives(word) for word in words]
    documents = [(function, _fields(function)) for function in index["functions"]]

    frequency = {}
    for _, fields in documents:
        for word in set().union(*fields.values()):
            frequency[word] = frequency.get(word, 0) + 1

    hinted = {owner for word in words for owner in OBJECT_HINTS.get(word, ())}
    named = {NAME_HINTS[form] for word in words for form in _forms(word) if form in NAME_HINTS}
    exact = {part.lower() for part in re.findall(r"\w+", query)}
    results = []
    for function, fields in documents:
        score, matched = 0.0, set()
        for alternatives in wanted:
            best = 0.0
            for word, closeness in alternatives.items():
                if word not in frequency:
                    continue
                rarity = math.log(1 + len(documents) / frequency[word])
                for field, weight in WEIGHTS:
                    if word in fields[field]:
                        best = max(best, weight * closeness * rarity)
                        if field == "name":
                            matched.add(word)
            score += best
        if not score:
            continue
        # Prefer names that say little beyond what was asked.
        score *= 0.6 + 0.4 * len(matched) / len(fields["name"])
        if function["object"] in hinted:
            score *= HINT_BOOST
        if function["name"] in named:
            score *= NAME_BOOST
        if function["name"].lower() in exact:
            score += 100
        if function["status"] != "current":
            score *= 0.4
        results.append((round(score, 2), function))
    results.sort(key=lambda item: (-item[0], item[1]["object"], item[1]["name"]))
    return results[:limit]


def search_keys(index, query, limit=2):
    """Functions that take a dict with a key about the request, such as a resolution.

    search() misses these: "SetSettings" says nothing about the settings that it sets.
    Only words that few function names contain are used, so that a request for a color or
    a name does not bring in every settings function.
    """
    names = [set(tokenize(function["name"])) for function in index["functions"]]
    wanted = {
        option for word in tokenize(query) if word not in STOPWORDS
        for option in _alternatives(word)
        if sum(option in name for name in names) <= RARE_WORD
    }
    hinted = {owner for word in tokenize(query) for owner in OBJECT_HINTS.get(word, ())}
    results = []
    for function in index["functions"]:
        if function["status"] != "current" or function["name"].startswith("Get"):
            continue
        kinds = {word for form in function["signatures"] for arg in form["args"]
                 for word in re.findall(r"\w+", arg["type"])}
        found = {field["name"] for kind in kinds if kind in index["types"]
                 for field in index["types"][kind]["fields"]
                 if wanted & set(tokenize(field["name"]))}
        if found:
            results.append((function["object"] not in hinted, -len(found),
                            function["object"], function["name"], function))
    return [result[-1] for result in sorted(results, key=lambda r: r[:-1])[:limit]]


def shared_words(query, text):
    """The part of the words of the query that the text has too, from 0 to 1."""
    wanted = [word for word in dict.fromkeys(tokenize(query))
              if word not in STOPWORDS and not word.isdigit()]
    known = set(tokenize(text))
    known |= {other for word in known for other in _alternatives(word)}
    return sum(max((closeness for word, closeness in _alternatives(wanted_word).items()
                    if word in known), default=0)
               for wanted_word in wanted) / len(wanted) if wanted else 0


def best_fields(fields, query, limit, matching_only=False):
    """The entries ({"name", "description"}) that share the most words with the query.

    Without matching_only, a list that is already short enough is returned whole, and so
    is the start of a list where nothing matches.
    """
    if len(fields) <= limit and not matching_only:
        return fields
    wanted = [_alternatives(word) for word in dict.fromkeys(tokenize(query))
              if word not in STOPWORDS]
    scored = []
    for position, field in enumerate(fields):
        name, text = set(tokenize(field["name"])), set(tokenize(field["description"]))
        score = sum(
            max((closeness * (2 if word in name else 1) for word, closeness in options.items()
                 if word in name | text), default=0)
            for options in wanted)
        scored.append((-score, position, field))
    matching = [entry for entry in scored if entry[0]]
    if matching or matching_only:
        scored = matching
    return [field for _, _, field in sorted(scored, key=lambda item: item[:2])[:limit]]
