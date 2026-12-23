"""Refusal messages of the checker. In French, technical terms stay in English.

Each rule has {language: (reason, how to fix it)}. Words in braces are filled in by
the checker; a value can itself be {"fr": ..., "en": ...}.
"""

RULES = {
    "syntax": {
        "fr": ("Erreur de syntaxe Python : {error}.",
               "Corriger cette ligne. Le script doit être du Python valide, en UTF-8."),
        "en": ("Python syntax error: {error}.",
               "Correct this line. The script must be valid Python, in UTF-8."),
    },
    "unknown_function": {
        "fr": ("{owner}.{name} n'existe pas dans la documentation de Resolve.", "{hint}"),
        "en": ("{owner}.{name} does not exist in the Resolve documentation.", "{hint}"),
    },
    "wrong_object": {
        "fr": ("{name} n'appartient pas à {owner}, l'objet utilisé ici ({code}). "
               "Cette fonction appartient à : {others}.",
               "Appeler {name} sur le bon objet, ou choisir une fonction de {owner}."),
        "en": ("{name} does not belong to {owner}, the object used here ({code}). "
               "This function belongs to: {others}.",
               "Call {name} on the right object, or choose a function of {owner}."),
    },
    "argument_count": {
        "fr": ("{name} reçoit {given} argument(s), mais en attend {expected}.",
               "Utiliser cette forme : {signature}"),
        "en": ("{name} is given {given} argument(s), but expects {expected}.",
               "Use this form: {signature}"),
    },
    "named_argument": {
        "fr": ("{name} reçoit une valeur par son nom ({names}). Resolve ignore ces valeurs, sans "
               "le dire.", "{hint}"),
        "en": ("{name} is given a value by name ({names}). Resolve ignores such values, without "
               "saying so.", "{hint}"),
    },
    "argument_object": {
        "fr": ("L'argument {position} de {name} est un {given}, mais la fonction attend : {expected}.",
               "Passer un objet du bon type. Un clip dans un bin est un MediaPoolItem ; "
               "un clip dans la timeline est un TimelineItem."),
        "en": ("Argument {position} of {name} is a {given}, but the function expects: {expected}.",
               "Pass an object of the right type. A clip in a bin is a MediaPoolItem; "
               "a clip in the timeline is a TimelineItem."),
    },
    "deprecated": {
        "fr": ("{owner}.{name} est une ancienne fonction, qui n'est plus à utiliser.", "{hint}"),
        "en": ("{owner}.{name} is an old function that must no longer be used.", "{hint}"),
    },
    "old_call_style": {
        "fr": ("{owner}.{name} est appelée avec une ancienne forme d'arguments.",
               "Utiliser la forme actuelle : {signature}"),
        "en": ("{owner}.{name} is called with an old form of arguments.",
               "Use the current form: {signature}"),
    },
    "dry_run_missing": {
        "fr": ("Le script n'a pas d'option DRY_RUN.",
               "Ajouter la ligne DRY_RUN = True au début du script, hors de toute fonction."),
        "en": ("The script has no DRY_RUN option.",
               "Add the line DRY_RUN = True at the top of the script, outside any function."),
    },
    "dry_run_off": {
        "fr": ("DRY_RUN n'est pas simplement activé par défaut, ou sa valeur change dans le script.",
               "Garder une seule ligne DRY_RUN = True, et ne donner ce nom à rien d'autre."),
        "en": ("DRY_RUN is not simply on by default, or its value changes in the script.",
               "Keep a single line DRY_RUN = True, and use this name for nothing else."),
    },
    "dry_run_ignored": {
        "fr": ("{name} change quelque chose même quand DRY_RUN est activé.",
               "Placer cet appel sous « if not DRY_RUN: », et afficher avec print ce qui "
               "changerait dans l'autre cas."),
        "en": ("{name} changes something even when DRY_RUN is on.",
               "Put this call under \"if not DRY_RUN:\", and print what would change otherwise."),
    },
    "import": {
        "fr": ("L'import de {module} n'est pas permis.",
               "Utiliser seulement : {allowed}."),
        "en": ("Importing {module} is not allowed.", "Use only: {allowed}."),
    },
    "files": {
        "fr": ("{name} peut supprimer, déplacer, renommer ou écrire des fichiers.",
               "Retirer cette opération. Les scripts ne touchent pas aux fichiers ; les rendus "
               "se lancent à la main dans Resolve."),
        "en": ("{name} can delete, move, rename or write files.",
               "Remove this operation. Scripts do not touch files; renders are started by "
               "hand in Resolve."),
    },
    "output_path": {
        "fr": ("{name} laisse le script choisir où un fichier est écrit, et pourrait donc "
               "écraser du footage.",
               "Retirer cet appel. Faire l'export, ou choisir le dossier de rendu, à la main "
               "dans Resolve."),
        "en": ("{name} lets the script choose where a file is written, so it could overwrite "
               "footage.",
               "Remove this call. Export, or choose the render folder, by hand in Resolve."),
    },
    "media_path": {
        "fr": ("{name} reçoit un fichier qui ne vient pas d'un clip déjà dans le projet.",
               "Donner une liste de dicts écrits dans le script, avec seulement \"media\", "
               "\"startFrame\" et \"endFrame\". \"media\" doit être exactement "
               "clip.GetClipProperty(\"File Path\"), sans changer ce texte."),
        "en": ("{name} is given a file that does not come from a clip already in the project.",
               "Give a list of dicts written in the script, with only \"media\", \"startFrame\" "
               "and \"endFrame\". \"media\" must be exactly clip.GetClipProperty(\"File Path\"), "
               "without changing that text."),
    },
    "render": {
        "fr": ("{name} charge un preset de rendu, ajoute un render job ou lance un rendu.",
               "Retirer cet appel. Les rendus se préparent et se lancent à la main dans Resolve."),
        "en": ("{name} loads a render preset, adds a render job or starts a render.",
               "Remove this call. Renders are prepared and started by hand in Resolve."),
    },
    "setting_path": {
        "fr": ("{code} choisit un dossier où Resolve écrit ses fichiers.",
               "Retirer ce réglage. Les dossiers se choisissent à la main dans Resolve."),
        "en": ("{code} chooses a folder where Resolve writes its files.",
               "Remove this setting. Folders are chosen by hand in Resolve."),
    },
    "setting_unclear": {
        "fr": ("Impossible de vérifier que {code} ne change pas un dossier : {why}.", "{hint}"),
        "en": ("Cannot verify that {code} does not change a folder: {why}.", "{hint}"),
    },
    "network": {
        "fr": ("{name} utilise le réseau.", "Retirer cette opération. Les scripts restent locaux."),
        "en": ("{name} uses the network.", "Remove this operation. Scripts stay local."),
    },
    "shell": {
        "fr": ("{name} peut lancer des commandes ou d'autres programmes.",
               "Retirer cette opération et utiliser seulement l'API de Resolve."),
        "en": ("{name} can run commands or other programs.",
               "Remove this operation and use only the Resolve API."),
    },
    "eval_exec": {
        "fr": ("{name} exécute du code caché dans du texte.",
               "Écrire ce code directement dans le script."),
        "en": ("{name} runs code hidden in text.", "Write that code directly in the script."),
    },
    "hidden_call": {
        "fr": ("{code} peut cacher la fonction qui est vraiment appelée.",
               "Appeler la fonction directement, par son nom : objet.Fonction(...)."),
        "en": ("{code} can hide which function is really called.",
               "Call the function directly, by its name: object.Function(...)."),
    },
    "unchecked": {
        "fr": ("{name} change quelque chose sans vérifier que {code} existe.",
               "Mettre l'objet dans une variable et la tester avant, par exemple : "
               "if not timeline: sys.exit(\"Aucune timeline\")."),
        "en": ("{name} changes something without checking that {code} exists.",
               "Put the object in a variable and test it first, for example: "
               "if not timeline: sys.exit(\"No timeline\")."),
    },
    "undetermined": {
        "fr": ("Impossible de savoir ce qu'est {code} : {why}.", "{hint}"),
        "en": ("Cannot tell what {code} is: {why}.", "{hint}"),
    },
    "unsupported": {
        "fr": ("Le checker ne sait pas vérifier ceci : {code}.",
               "Écrire cette partie plus simplement, avec des fonctions, des boucles et des if."),
        "en": ("The checker cannot verify this: {code}.",
               "Write this part more simply, with functions, loops and ifs."),
    },
}

# Why an object cannot be determined
WHY = {
    "never_called": {
        "fr": "la fonction qui le reçoit n'est jamais appelée",
        "en": "the function that receives it is never called",
    },
    "undefined": {
        "fr": "ce nom n'est défini nulle part avant cette ligne",
        "en": "this name is not defined anywhere before this line",
    },
    "empty": {
        "fr": "il est toujours vide (None ou une liste vide) à cette ligne",
        "en": "it is always empty (None or an empty list) at this line",
    },
    "not_documented": {
        "fr": "la documentation ne dit pas ce que la fonction renvoie",
        "en": "the documentation does not say what the function returns",
    },
    "mixed": {
        "fr": "sa valeur vient d'une opération que le checker ne suit pas",
        "en": "its value comes from an operation the checker does not follow",
    },
    "deleted": {
        "fr": "le script l'a déjà supprimé",
        "en": "the script has already deleted it",
    },
    "unclear_setting": {
        "fr": "la documentation ne dit pas si ce réglage peut contenir un dossier",
        "en": "the documentation does not say if this setting can contain a folder",
    },
    "unknown_setting": {
        "fr": "ce nom n'est pas dans la liste des réglages vérifiés",
        "en": "this name is not in the list of reviewed settings",
    },
    "unwritten_setting": {
        "fr": "le nom de chaque réglage n'est pas écrit directement dans le script",
        "en": "the name of each setting is not written directly in the script",
    },
    "preset": {
        "fr": "un preset peut changer des dossiers sans les nommer",
        "en": "a preset can change folders without naming them",
    },
    "old_or_new": {
        "fr": "rien ne prouve que cet argument a la forme actuelle, et non l'ancienne",
        "en": "nothing proves that this argument has the current form, not the old one",
    },
    "no_functions": {
        "fr": "c'est un objet {owner}, dont la documentation ne liste aucune fonction",
        "en": "it is a {owner} object, and the documentation lists no functions for it",
    },
}

HINTS = {
    "exact_call": {
        "fr": "Écrire exactement : {call}",
        "en": "Write exactly: {call}",
    },
    "in_order": {
        "fr": "Donner les valeurs dans cet ordre, sans leur nom : {call}",
        "en": "Give the values in this order, without their names: {call}",
    },
    "determine": {
        "fr": "Donner à la variable un seul type d'objet, venant directement d'une fonction de Resolve.",
        "en": "Give the variable a single type of object, coming directly from a Resolve function.",
    },
    # These have the same name as the reason that they go with.
    "never_called": {
        "fr": "Appeler cette fonction dans le script, ou la retirer.",
        "en": "Call this function in the script, or remove it.",
    },
    "undefined": {
        "fr": "Définir ce nom plus haut dans le script, ou corriger son orthographe.",
        "en": "Define this name earlier in the script, or correct its spelling.",
    },
    "empty": {
        "fr": "Vérifier que la variable reçoit bien un objet avant cette ligne.",
        "en": "Make sure that the variable is given an object before this line.",
    },
    "deleted": {
        "fr": "Lire ce qu'il faut avant la suppression, par exemple name = {code}.GetName(), puis "
              "utiliser name après.",
        "en": "Read what you need before the deletion, for example name = {code}.GetName(), then "
              "use name after it.",
    },
    "unclear_setting": {
        "fr": "Retirer ce réglage. Le changer à la main dans Resolve.",
        "en": "Remove this setting. Change it by hand in Resolve.",
    },
    "unknown_setting": {
        "fr": "Vérifier l'orthographe du nom, majuscules comprises, ou retirer ce réglage.",
        "en": "Check the spelling of the name, including capitals, or remove this setting.",
    },
    "unwritten_setting": {
        "fr": "Écrire les noms dans un dict du script, par exemple : "
              "SetSettings({{\"timelineFrameRate\": \"24\"}}).",
        "en": "Write the names in a dict in the script, for example: "
              "SetSettings({{\"timelineFrameRate\": \"24\"}}).",
    },
    "preset": {
        "fr": "Charger ce preset à la main dans Resolve.",
        "en": "Load this preset by hand in Resolve.",
    },
    "current_form": {
        "fr": "Construire l'argument dans le script, sous cette forme : {signature}",
        "en": "Build the argument in the script, in this form: {signature}",
    },
    "no_functions": {
        "fr": "Retirer cet appel. Il ne peut pas être vérifié automatiquement.",
        "en": "Remove this call. It cannot be checked automatically.",
    },
    "replacement": {
        "fr": "Utiliser {names} à la place. Forme actuelle : {signature}",
        "en": "Use {names} instead. Current form: {signature}",
    },
    "no_replacement": {
        "fr": "Aucun remplacement connu. Chercher une autre fonction dans l'index de l'API.",
        "en": "No known replacement. Look for another function in the API index.",
    },
    "similar": {
        "fr": "Fonctions proches qui existent sur {owner} : {names}.",
        "en": "Similar functions that exist on {owner}: {names}.",
    },
    "look_up": {
        "fr": "Chercher la bonne fonction de {owner} dans l'index de l'API.",
        "en": "Look for the right {owner} function in the API index.",
    },
}

LANGUAGES = ("fr", "en")


def _in(value, language):
    return value[language] if isinstance(value, dict) else value


def phrase(table, key, **values):
    """A bilingual phrase from WHY or HINTS."""
    return {
        language: table[key][language].format(
            **{name: _in(value, language) for name, value in values.items()})
        for language in LANGUAGES
    }


def message(rule, **values):
    """Return (reason, fix), each {"fr": ..., "en": ...}."""
    filled = {
        language: [
            text.format(**{name: _in(value, language) for name, value in values.items()})
            for text in RULES[rule][language]
        ]
        for language in LANGUAGES
    }
    return tuple({language: filled[language][part] for language in LANGUAGES} for part in (0, 1))
