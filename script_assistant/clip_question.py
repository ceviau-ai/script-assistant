"""Does "clip" mean a clip in a bin (MediaPoolItem) or in the timeline (TimelineItem)?"""

import re
import unicodedata

BIN, TIMELINE = "bin", "timeline"
OBJECTS = {BIN: "MediaPoolItem", TIMELINE: "TimelineItem"}

CLIP = re.compile(r"\bclips?\b")
PLACES = re.compile(
    r"\b(?:(?P<bin>bins?|chutiers?|media ?pool|dossiers?|folders?|mediapoolitems?)"
    r"|(?P<timeline>timelines?|pistes?|tracks?|playhead|tete de lecture|[va]\d+|timelineitems?))\b")
# "clips to the timeline" says where they go, not where they are.
DESTINATION = re.compile(
    r"\b(?:to|into|onto|vers|au|aux|a (?:la|une?|cette|ma|l'))\s*(?:[\w']+\s+){0,2}$")


def _fold(text):
    text = unicodedata.normalize("NFKD", text.replace("’", "'").lower())
    return "".join(char for char in text if not unicodedata.combining(char))


def _places(text):
    return [match.lastgroup for match in PLACES.finditer(text)
            if not DESTINATION.search(text[:match.start()])]


def clip_places(request):
    """Return the set of places meant, or None if "clip" is unclear.

    An empty set means that the request does not mention a clip. When in doubt, the
    answer is None: a needless question costs less than a change to the wrong object.
    """
    text = _fold(request)
    clips = list(CLIP.finditer(text))
    everywhere = set(_places(text))
    found = set()
    for number, clip in enumerate(clips):
        end = clips[number + 1].start() if number + 1 < len(clips) else len(text)
        before = [match for match in PLACES.finditer(text[:clip.start()])]
        if before and re.fullmatch(r"\s+", text[before[-1].end():clip.start()]):
            found.add(before[-1].lastgroup)  # "the timeline clips"
            continue
        after = _places(text[clip.end():end])  # "the clips in the current bin"
        if after:
            found.add(after[0])
        elif len(everywhere) == 1:
            found |= everywhere
        else:
            return None
    return found
