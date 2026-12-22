"""What can be said about a request before the model is called.

always_refused() finds an export or a render, which the checker always refuses. split_request()
finds several tasks in one request, which the small model does badly.

Both only look at words, so they can be wrong: the assistant can always answer "try anyway".
When in doubt they say nothing, and the checker still decides.
"""

import re
import unicodedata

EXPORT, RENDER = "export", "render"

QUOTED = re.compile(r"«[^»]*»|\"[^\"]*\"|“[^”]*”|(?<!\w)'[^']*'(?!\w)")
NOT = r"(?<!not )(?<!n')(?<!ne )(?<!never )(?<!without )(?<!sans )(?<!pas )"

# --- Words of an action -----------------------------------------------------------------

# French verbs in -er: "ajoute", "ajoutez", "ajouter"
STEMS = ("ajout supprim effac enlev renomm chang modifi desactiv activ reactiv verrouill "
         "deverrouill deplac copi dupliqu coup coll cre export import plac remplac lanc appliqu "
         "marqu color colori sauvegard enregistr nettoi nettoy retir ferm tri rang archiv "
         "synchronis numerot regl flagu").split()
FRENCH = (rf"(?:{'|'.join(STEMS)})(?:e|es|ez|er)|mets|mettez|mettre|fais|faites|faire|"
          r"reduis|reduire|raccourcis|raccourcir")
ENGLISH = ("add|remove|delete|erase|rename|change|set|put|move|copy|duplicate|disable|enable|lock|"
           "unlock|mute|unmute|create|make|export|render|import|replace|apply|mark|color|colour|"
           "flag|clear|cut|trim|insert|append|place|save|archive|sort|link|unlink|group")
# After a word that is also a noun, these words show that it is not an action: "name and color of"
NOT_A_VERB = r"(?!\s*(?:$|[,.;:!?\n]|(?:of|from|for|on|in|and|to|is|are|et|du|des|de|dans|sur)\b))"
ACTION = re.compile(rf"(?:{FRENCH}|(?:{ENGLISH})(?!\s+sure\b))\b{NOT_A_VERB}")

POLITE = (r"please|also|then|aussi|puis|ensuite|enfin|finally|and|et|apres(?: ca)?|after that|"
          r"now|maintenant|to|de|i (?:want|need|would like) to|can you|could you|"
          r"je v(?:eux|oudrais)|il faut|peux-tu|pouvez-vous")
FILLER = re.compile(rf"(?:\s+|[-•*]\s*|\d+\s*[.)]\s+|(?:{POLITE})\b\s*,?)*")
SEPARATOR = re.compile(r"[.!?](?=\s|$)|[;,\n]|\b(?:et|and|puis|then|ensuite|mais|but|plus)\b")

# A part that speaks of the part before it is the same task: "create a bin and put them in it"
SAME_TASK = re.compile(
    r"-(?:les?|la|y|lui|leur|en)\b|\b(?:them|it|its|there|dedans|celui-ci|celle-ci|ceux-ci|"
    r"the (?:copy|copies|new \w+|same)|(?:la|les) copies?|le nouveau|la nouvelle|"
    r"(?:ce|cette|ces|this|these|those) \w+|"
    r"that (?:bin|timeline|track|clip|marker|folder|copy|name)|"
    r"(?:les?|la|y) (?:mettre|renommer|deplacer|placer|"
    r"copier|colorer|verrouiller|supprimer|ajouter))\b")
CREATES = re.compile(r"\b(?:cre(?:e|es|ez|er)|create|make|ajoute[rz]?|add|dupliqu\w+|duplicate)\b"
                     r"[^,.;]*?\b(bin|timeline|piste|track|folder|dossier|chutier)s?\b")

# --- Always refused ---------------------------------------------------------------------

STARTS = (r"(?:^|[,.;:!?\n]\s*|\b(?:and|then|to|please|also|you|et|puis|ensuite|but|mais)\s+)")
PLACE = r"(?!\s+(?:bins?|folders?|tracks?|markers?|page|cache)\b)"
MAKES = (r"\b(?:make|create|generate|write|give me|get|do|fais|faire|faites|cree[rz]?|genere[rz]?|"
         r"ecris|ecrire|sors|sortir|donne[rz]?(?:-moi)?)\b")
STARTS_IT = (r"\b(?:start|launch|run|queue|begin|prepare|set|change|load|add|lance[rz]?|demarre[rz]?|"
             r"prepare[rz]?|regle[rz]?|change[rz]?|charge[rz]?|ajoute[rz]?|mets|mettre)\b")
# Words between the action and the file that show that the request is about something else
OTHER = (r"(?:(?!\b(?:bins?|folders?|chutiers?|dossiers?|tracks?|pistes?|markers?|flags?|clips?|"
         r"from|depuis|partir|named|called|nommee?|appelee?|note|before|avant|for|pour)\b)[^.;,\n])"
         r"{0,40}?")
# "the render", "the render settings", but not "the render timeline"
RENDER_ENDS = (r"(?=\s*(?:$|[,.;:!?\n])|\s+(?:settings?|presets?|jobs?|queue|in|en|at|to|of|for|de|du|"
               r"with|avec|as|now|maintenant|vers|dans)\b)")
FILES = r"(?:edl|aaf|xml|fcpxml|otio)"
REFUSED = {
    EXPORT: re.compile("|".join((
        rf"{NOT}\bexporte[rsz]?\b",
        rf"{STARTS}export\b{PLACE}",
        rf"{MAKES}{OTHER}\b(?:export|{FILES})\b{PLACE}",
        rf"\b(?:save|sauvegarde[rz]?|enregistre[rz]?)\b[^.;,\n]{{0,60}}?\b(?:as|en|in|un|an)\s+"
        rf"(?:an?\s+|un\s+)?{FILES}\b",
        rf"{NOT}\barchive[rz]?\b{OTHER}\bproje(?:c?t)\b"))),
    RENDER: re.compile("|".join((
        rf"{STARTS}render\b{PLACE}(?!\s+(?:settings?|presets?|jobs?|queue)\s*$)",
        rf"{MAKES}{OTHER}\b(?:render|rendu|rendering)\b{RENDER_ENDS}",
        rf"{STARTS_IT}{OTHER}\b(?:render|rendu|rendering)\b{RENDER_ENDS}"))),
}


def _fold(text):
    """Lower case without accents, and without what is quoted. The length does not change."""
    folded = "".join(unicodedata.normalize("NFKD", char)[0].lower()[:1] or char for char in
                     text.replace("’", "'"))
    return QUOTED.sub(lambda match: "“" + "x" * (len(match[0]) - 2) + "”", folded)


def always_refused(request):
    """EXPORT or RENDER if the request asks for it, or None."""
    text = _fold(request)
    return next((kind for kind, words in REFUSED.items() if words.search(text)), None)


def split_request(request):
    """The tasks of a request, in its own words. Only one if there is nothing to split."""
    request = unicodedata.normalize("NFC", request)
    text = _fold(request)
    begins = [0]  # where each part starts, with its action
    for separator in SEPARATOR.finditer(text):
        start = FILLER.match(text, separator.end()).end()
        if start <= begins[-1] or not ACTION.match(text, start):
            continue
        before = text[begins[-1]:separator.start()]
        if not any(_is_action(before, match) for match in ACTION.finditer(before)):
            continue  # "every clip on v1, change its color" is one task
        end = SEPARATOR.search(text, start)
        rest = text[start:end.start() if end else len(text)]
        if SAME_TASK.search(rest) or _uses_new(before, rest):
            continue
        begins.append(start)
    ends = begins[1:] + [len(request)]
    parts = [_clean(request[start:end]) for start, end in zip(begins, ends)]
    return parts if len(parts) > 1 else [request.strip()]


def _is_action(text, match):
    """The action opens the text, or follows words such as "I want to"."""
    return re.fullmatch(rf".*?(?:^|[\s,;:.])(?:{FILLER.pattern})?", text[:match.start()],
                        re.DOTALL) is not None


def _uses_new(before, rest):
    """The first part creates a bin, for example, and the second one uses a bin."""
    created = CREATES.search(before)
    return created is not None and not CREATES.match(rest) \
        and re.search(rf"\b{created[1]}s?\b", rest) is not None


def _clean(part):
    """Without the words and signs that linked it to the next part."""
    before = None
    while before != part:
        before, part = part, _shorten(part)
    return part[:1].upper() + part[1:]


def _shorten(part):
    part = re.sub(rf"(?:[\s,;:•*-]|[\n;,]\s*\d+\s*[.)]|\b(?:{POLITE}|mais|but|plus)\s*$)+$", "", part.strip(),
                  flags=re.IGNORECASE)
    return re.sub(r"^(?:\d+\s*[.)]|[-•*])\s+", "", part.strip()).rstrip(" ,;.")
