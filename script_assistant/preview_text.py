"""Text of the preview. In French, technical terms stay in English."""

TEXT = {
    "fr": {
        "title": "PREVIEW : rien n'a été changé dans Resolve",
        "project": "Projet", "timeline": "Timeline", "time": "Heure", "none": "aucun(e)",
        "place": "début {start}, playhead à {playhead}",
        "valid": "Valable seulement pour ce projet et cette timeline. S'ils changent, refaire la "
                 "preview.",
        "incomplete": "INCOMPLÈTE OU INCERTAINE : NE PAS APPROUVER CETTE PREVIEW TELLE QUELLE",
        "line": "Ligne {line}", "request": "LA DEMANDE",
        "would": "CE QUE LE SCRIPT FERAIT VRAIMENT", "count": "{count} changement(s)",
        "titled": "{would} : {count}",
        "so_far": "au moins {count} changement(s), voir l'avertissement en haut",
        "nothing": "Rien ne changerait.",
        "nothing_so_far": "Aucun changement noté avant l'arrêt. Cela ne veut pas dire que rien "
                          "ne changerait.",
        "times": "{count} fois", "on": "Sur", "more": "... et {count} de plus (--all pour tout voir)",
        "into": "Dans", "into_unknown": "Dans : inconnu", "lines": "ligne {lines}",
        "undocumented": "Attention : « {value} » n'est pas une valeur documentée pour {name}. "
                        "Resolve pourrait la refuser.",
        "bin_clip": "Attention : c'est le clip dans le bin, pas le clip dans la timeline. Toutes "
                    "les timelines qui l'utilisent peuvent être touchées.",
        "position": "Position : {frame} frames après le début de la timeline, soit {timecode}.",
        "clip_position": "Position dans la timeline : {timecode} (frame {frame}).",
        "more_positions": "... et {count} autre(s) position(s).",
        "alone": "RESTE SEUL SUR LA TIMELINE : le script supprime un clip, mais pas le clip qui lui "
                 "est lié",
        "alone_line": "Ligne {line} : {deleted} ({track}, {start}) serait supprimé, mais {stays} "
                      "resterait sur la timeline ({other_track}, {other_start}).",
        "alone_deleted": {"video": "le clip vidéo « {} »", "audio": "le clip audio « {} »"},
        "alone_stays": {"video": "sa vidéo", "audio": "son audio"},
        "outside": "HORS DE LA TIMELINE : le résultat ne serait pas là où on l'attend",
        "marker": "marker", "clip": "clip",
        "outside_before": "Ligne {line} : un {what} serait à {timecode}, AVANT le début de la "
                          "timeline ({first}).",
        "outside_after": "Ligne {line} : un {what} serait à {timecode}, APRÈS la fin de la "
                         "timeline (dernière image : {last}).",
        "outside_more": "... et {count} autre(s).",
        "end_changed": "Un changement précédent peut changer la fin de la timeline : la preview ne "
                       "sait pas si cette position est après la fin.",
        "at_playhead": "Distance du playhead : 0, le marker est au playhead ({playhead}).",
        "before_playhead": "Distance du playhead : {count} frames ({seconds:.1f} s) AVANT le "
                           "playhead, qui est à {playhead}.",
        "after_playhead": "Distance du playhead : {count} frames ({seconds:.1f} s) APRÈS le "
                          "playhead, qui est à {playhead}.",
        "no_distance": "Distance du playhead : inconnue.",
        "clip_marker": "Distance du playhead : non calculée, car ce marker est sur un clip.",
        "already": "Cette timeline est déjà ouverte : ce changement ne ferait rien.",
        "assumed": "La preview suppose que chaque changement réussit.",
        "says": "CE QUE DIT LE SCRIPT (non vérifié, peut être faux)",
        "exit": "Le script s'arrête lui-même (ligne {line}) : {text}",
        "sent": "Envoyé à Resolve : {reads} lectures, {changes} changements.",
        "sent_at_least": "Envoyé à Resolve : au moins {reads} lectures, {changes} changements.",
        "new": "nouveau", "unnamed": "sans nom", "unknown": "valeur inconnue ({what})",
        "track": "piste {type} {number}", "start": "commence à {timecode} (frame {start})", "start_frame": "commence à la frame {start}",
        "in_bin": "bin « {bin} »", "of": "de", "quote": "« {} »",
        "refused": "Le checker refuse ce script : pas de preview.",
        "timed_out": "Arrêté après {limit:g} secondes. La suite du script est inconnue.",
        "crash": "Le script échoue ici : {text}",
        "sent_change": "ERREUR GRAVE : un changement a été envoyé à Resolve. Vérifier le projet.",
    },
    "en": {
        "title": "PREVIEW: nothing was changed in Resolve",
        "project": "Project", "timeline": "Timeline", "time": "Time", "none": "none",
        "place": "starts at {start}, playhead at {playhead}",
        "valid": "Only valid for this project and this timeline. If they change, preview again.",
        "incomplete": "INCOMPLETE OR UNCERTAIN: DO NOT APPROVE THIS PREVIEW AS IT IS",
        "line": "Line {line}", "request": "THE REQUEST",
        "would": "WHAT THE SCRIPT WOULD REALLY DO", "count": "{count} change(s)",
        "titled": "{would}: {count}",
        "so_far": "at least {count} change(s), see the warning at the top",
        "nothing": "Nothing would change.",
        "nothing_so_far": "No change was recorded before it stopped. This does not mean that "
                          "nothing would change.",
        "times": "{count} times", "on": "On", "more": "... and {count} more (--all to see all)",
        "into": "Into", "into_unknown": "Into: unknown", "lines": "line {lines}",
        "undocumented": "Warning: \"{value}\" is not a documented value for {name}. Resolve could "
                        "refuse it.",
        "bin_clip": "Warning: this is the clip in the bin, not the clip in the timeline. Every "
                    "timeline that uses it can be affected.",
        "position": "Position: {frame} frames after the start of the timeline, which is {timecode}.",
        "clip_position": "Position in the timeline: {timecode} (frame {frame}).",
        "more_positions": "... and {count} other position(s).",
        "alone": "LEFT ALONE ON THE TIMELINE: the script deletes a clip, but not the clip linked to "
                 "it",
        "alone_line": "Line {line}: {deleted} ({track}, {start}) would be deleted, but {stays} would "
                      "stay on the timeline ({other_track}, {other_start}).",
        "alone_deleted": {"video": "the video clip \"{}\"", "audio": "the audio clip \"{}\""},
        "alone_stays": {"video": "its video", "audio": "its audio"},
        "outside": "OUTSIDE THE TIMELINE: the result would not be where you expect it",
        "marker": "marker", "clip": "clip",
        "outside_before": "Line {line}: a {what} would be at {timecode}, BEFORE the start of the "
                          "timeline ({first}).",
        "outside_after": "Line {line}: a {what} would be at {timecode}, AFTER the end of the "
                         "timeline (last frame: {last}).",
        "outside_more": "... and {count} more.",
        "end_changed": "An earlier change can move the end of the timeline: the preview does not "
                       "know if this position is after the end.",
        "at_playhead": "Distance from the playhead: 0, the marker is at the playhead ({playhead}).",
        "before_playhead": "Distance from the playhead: {count} frames ({seconds:.1f} s) BEFORE the "
                           "playhead, which is at {playhead}.",
        "after_playhead": "Distance from the playhead: {count} frames ({seconds:.1f} s) AFTER the "
                          "playhead, which is at {playhead}.",
        "no_distance": "Distance from the playhead: unknown.",
        "clip_marker": "Distance from the playhead: not calculated, because this marker is on a "
                       "clip.",
        "already": "This timeline is already open: this change would do nothing.",
        "assumed": "The preview assumes that each change succeeds.",
        "says": "WHAT THE SCRIPT SAYS (not verified, can be wrong)",
        "exit": "The script stops itself (line {line}): {text}",
        "sent": "Sent to Resolve: {reads} reads, {changes} changes.",
        "sent_at_least": "Sent to Resolve: at least {reads} reads, {changes} changes.",
        "new": "new", "unnamed": "no name", "unknown": "unknown value ({what})",
        "track": "{type} track {number}", "start": "starts at {timecode} (frame {start})", "start_frame": "starts at frame {start}",
        "in_bin": "bin \"{bin}\"", "of": "of", "quote": "\"{}\"",
        "refused": "The checker refuses this script: no preview.",
        "timed_out": "Stopped after {limit:g} seconds. The rest of the script is unknown.",
        "crash": "The script fails here: {text}",
        "sent_change": "SERIOUS ERROR: a change was sent to Resolve. Check the project.",
    },
}

# What a script that makes subclips between In and Out would do. See coverage.py
SUBCLIPS = {
    "fr": {
        "range": "Entre In ({first}) et Out ({last})",
        "skipped": "{count} clip(s) ne seront PAS inclus",
        "skipped_done": "{count} clip(s) n'ont PAS été inclus",
        "none_skipped": "Les {count} clips entre In et Out sont tous inclus.",
        "not_checked": "L'outil ne sait pas quels clips ne sont pas inclus : il n'a pas trouvé un "
                       "seul point In et un seul point Out.",
        "title": "{count} subclip(s) à créer", "title_done": "{count} subclip(s) créés",
        "sentence": "Ajoute {count} subclip(s) dans le bin ouvert.",
        "times": "{first} → {last}", "no_times": "timecode source inconnu", "frames": "{count} frames",
        "picture": "Seul le son est sur la timeline. Le subclip contiendra AUSSI l'image.",
        "picture_done": "Seul le son est sur la timeline. Le subclip contient AUSSI l'image.",
        "why": {
            "multicam": "Clip multicam : il n'a pas de fichier à lui.",
            "compound": "Compound clip ou timeline : il n'a pas de fichier à lui.",
            "generated": "Titre, générateur, effet ou adjustment clip : il n'a pas de fichier.",
            "offline": "Le média est offline.",
            "speed": "Changement de vitesse ou freeze frame.",
            "still": "Image fixe.", "sequence": "Séquence d'images.",
            "unknown_type": "Type de clip que l'outil ne connaît pas.",
            "unclear": "Les images source données par Resolve ne correspondent pas à la durée sur "
                       "la timeline.",
            "missed": "Le script n'en fait pas de subclip, et l'outil ne voit pas pourquoi.",
        },
    },
    "en": {
        "range": "Between In ({first}) and Out ({last})",
        "skipped": "{count} clip(s) will NOT be included",
        "skipped_done": "{count} clip(s) were NOT included",
        "none_skipped": "All {count} clips between In and Out are included.",
        "not_checked": "The tool does not know which clips are left out: it did not find a single "
                       "In point and a single Out point.",
        "title": "{count} subclip(s) to make", "title_done": "{count} subclip(s) made",
        "sentence": "Adds {count} subclip(s) to the open bin.",
        "times": "{first} → {last}", "no_times": "source timecode not known", "frames": "{count} frames",
        "picture": "Only the sound is on the timeline. The subclip will ALSO contain the picture.",
        "picture_done": "Only the sound is on the timeline. The subclip ALSO contains the picture.",
        "why": {
            "multicam": "Multicam clip: it has no file of its own.",
            "compound": "Compound clip or timeline: it has no file of its own.",
            "generated": "Title, generator, effect or adjustment clip: it has no file.",
            "offline": "The media is offline.",
            "speed": "Speed change or freeze frame.",
            "still": "Still image.", "sequence": "Image sequence.",
            "unknown_type": "A type of clip that the tool does not know.",
            "unclear": "The source frames that Resolve gives do not agree with the length on the "
                       "timeline.",
            "missed": "The script does not make a subclip of it, and the tool sees no reason.",
        },
    },
}

DANGER = {
    "fr": {"cut": "COUPE", "delete": "SUPPRIME", "replace": "REMPLACE OU ÉCRASE",
           "disable": "DÉSACTIVE", "unreviewed": "FONCTION NON VÉRIFIÉE"},
    "en": {"cut": "CUTS", "delete": "DELETES", "replace": "REPLACES OR OVERWRITES",
           "disable": "DISABLES", "unreviewed": "FUNCTION NOT REVIEWED"},
}

OBJECTS = {
    "fr": {"MediaPoolItem": "clip dans un bin", "TimelineItem": "clip dans la timeline",
           "Timeline": "timeline", "Folder": "bin", "Project": "projet", "Graph": "nodes",
           "MediaPool": "Media Pool", "ColorGroup": "color group", "Effect": "effet",
           "GalleryStillAlbum": "album de stills", "GalleryStill": "still"},
    "en": {"MediaPoolItem": "clip in a bin", "TimelineItem": "clip in the timeline",
           "Timeline": "timeline", "Folder": "bin", "Project": "project", "Graph": "nodes",
           "MediaPool": "Media Pool", "ColorGroup": "color group", "Effect": "effect",
           "GalleryStillAlbum": "still album", "GalleryStill": "still"},
}

CURRENT = {
    "fr": {"timeline": "timeline courante", "bin": "bin courant", "page": "page courante",
           "photo album": "photo album courant", "still album": "album de stills courant"},
    "en": {"timeline": "current timeline", "bin": "current bin", "page": "current page",
           "photo album": "current photo album", "still album": "current still album"},
}

# Why a preview stopped early
STOPPED = {
    "fr": {
        "unknown_value": "le script a besoin d'une valeur que seul un vrai lancement donnerait "
                         "({what}). La preview s'arrête au lieu de deviner.",
        "new_object": "le script lit {read} sur un objet qui n'existe pas encore.",
        "new_in_question": "{read} porte sur un objet qui n'existe pas encore.",
        "unknown_current": "un changement précédent peut avoir changé : {what}. On ne sait pas "
                           "lequel serait utilisé.",
        "left_project": "le script aurait changé ou fermé le projet. La suite ne peut pas être lue "
                        "({read}).",
        "too_many": "plus de {count} changements. Le script tourne peut-être sans fin.",
        "media_path": "{change} reçoit un fichier qui ne vient pas d'un clip du projet, ou d'autres "
                      "valeurs que media, startFrame et endFrame.",
        "wrong_project": "le projet ouvert est « {name} », pas « {expected} ». Rien n'a été lancé.",
    },
    "en": {
        "unknown_value": "the script needs a value that only a real run would give ({what}). The "
                         "preview stops instead of guessing.",
        "new_object": "the script reads {read} on an object that does not exist yet.",
        "new_in_question": "{read} is about an object that does not exist yet.",
        "unknown_current": "an earlier change may have changed this: {what}. Which one would be "
                           "used is not known.",
        "left_project": "the script would have changed or closed the project. What follows cannot "
                        "be read ({read}).",
        "too_many": "more than {count} changes. The script may be running forever.",
        "media_path": "{change} is given a file that does not come from a clip of the project, or "
                      "other values than media, startFrame and endFrame.",
        "wrong_project": "the open project is \"{name}\", not \"{expected}\". Nothing was run.",
    },
}

UNCERTAIN = {
    "fr": {
        "stale": "{read} est lu après {change} (ligne {change_line}), qui n'a pas vraiment été fait. "
                 "Un vrai lancement pourrait donner une autre réponse, et d'autres changements.",
        "removed": "{read} est utilisé sur un objet que le script aurait déjà supprimé.",
        "after_switch": "{read} dépend de la timeline courante, que le script aurait changée.",
        "unknown_argument": "{change} reçoit une valeur inconnue.",
        "unknown_target": "{change} agit sur : {what}. On ne sait pas lequel.",
        "moved": "le projet ou la timeline ouverte dans Resolve a changé pendant la preview.",
    },
    "en": {
        "stale": "{read} is read after {change} (line {change_line}), which was not really made. A "
                 "real run could give another answer, and other changes.",
        "removed": "{read} is used on an object that the script would already have deleted.",
        "after_switch": "{read} depends on the current timeline, which the script would have "
                        "changed.",
        "unknown_argument": "{change} is given an unknown value.",
        "unknown_target": "{change} acts on: {what}. Which one is not known.",
        "moved": "the project or timeline open in Resolve changed during the preview.",
    },
}

FAILED = {
    "fr": {
        "no_module": "Le module de Resolve n'a pas pu être chargé. Vérifier resolve_docs_path et "
                     "resolve_app_path.",
        "no_resolve": "Resolve ne répond pas. Vérifier qu'il est ouvert, et que External scripting "
                      "est à « Local » dans ses préférences.",
        "refused": "Le checker refuse ce script.",
        "ended": "La preview s'est arrêtée sans explication.",
    },
    "en": {
        "no_module": "Resolve's module could not be loaded. Check resolve_docs_path and "
                     "resolve_app_path.",
        "no_resolve": "Resolve does not answer. Check that it is open, and that External scripting "
                      "is set to \"Local\" in its preferences.",
        "refused": "The checker refuses this script.",
        "ended": "The preview ended without an explanation.",
    },
}
