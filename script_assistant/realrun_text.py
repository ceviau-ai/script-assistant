"""Text of the real runs. In French, technical terms stay in English."""

TEXT = {
    "fr": {
        "title": "Lancement réel",
        "phase": {
            "freeing": "Libération de la mémoire pour Resolve",
            "previewing": "Nouvelle preview, sans rien changer",
            "reading": "Lecture du projet, avant le lancement",
            "running": "Le script ajoute au projet",
            "returning": "Retour au bin qui était ouvert",
            "comparing": "Comparaison avec l'état d'avant",
            "checking": "Vérification avant d'annuler les ajouts",
            "undoing": "Suppression de ce que ce lancement a ajouté",
        },
        "step": "{done} sur {total}", "step_reads": "{done} lectures",
        "step_changes": "{done} ajout(s) sur {total}",
        # Before the confirmation
        "confirm_title": "Vérifiez avant de lancer pour de vrai",
        "bin": "Nouveau bin",
        "low_memory": "Il reste peu de mémoire libre sur cet ordinateur ({free} %). Resolve peut "
                      "être très lent. Fermez d'autres programmes avant de lancer.",
        "old_version": "Ce n'est plus la version approuvée du script. Recommencez.",
        # How it ended
        "ok": "Terminé : tout correspond à ce que vous avez confirmé",
        "not_started": "Le lancement n'a pas eu lieu. Rien n'a été changé dans Resolve",
        "cancelled_before": "Vous avez annulé avant le début. Rien n'a été changé dans Resolve",
        "cancelled": "Vous avez annulé : {done} subclip(s) sur {total} ont été ajoutés",
        "stopped": "Arrêté avant la fin : {done} subclip(s) sur {total} ont été ajoutés",
        "bad": "ATTENTION : autre chose a changé dans le projet",
        "wrong": "ATTENTION : des subclips ne correspondent pas à la preview",
        "unknown": "ATTENTION : l'outil ne sait pas ce qui a été ajouté",
        "unknown_text": "Le lancement a commencé, mais la comparaison n'a pas pu se faire. Laissez "
                        "le même projet ouvert dans Resolve, puis cliquez sur le bouton.",
        "doubt": "Terminé, mais à vérifier",
        "added": "{count} subclip(s) ajoutés dans le bin « {bin} ».",
        "nothing_added": "Aucun subclip n'a été ajouté.",
        "made_ok": "Chaque subclip a le fichier, le timecode de début et la durée annoncés.",
        "made_wrong": "{count} subclip(s) n'ont pas le fichier, le timecode ou la durée annoncés.",
        "made_unknown": "L'outil n'a pas pu vérifier le timecode ou la durée de {count} subclip(s).",
        "rest_same": "Rien d'autre n'a changé : {count} valeurs comparées dans les timelines, les "
                     "bins, les clips et les réglages.",
        "rest_changed": "{count} autre(s) changement(s) dans le projet. Vérifiez-le avant de "
                        "l'enregistrer.",
        "back": "Le bin qui était ouvert avant est de nouveau ouvert.",
        "back_failed": "Le bin qui était ouvert avant n'a pas pu être rouvert.",
        "problem": {
            "path": "{name} : autre fichier. Attendu : {wanted}. Trouvé : {found}.",
            "tc": "{name} : commence à {found}, au lieu de {wanted}.",
            "frames": "{name} : dure {found} frames, au lieu de {wanted}.",
        },
        "problems_title": "Subclips différents de la preview",
        "rest_title": "Autres changements dans le projet",
        "place": "{clip} n'est pas dans le nouveau bin.",
        "usage": "Le compteur « Usage » de {count} clip(s) a changé.",
        "limits": "La comparaison ne voit que ce que Resolve permet de lire. L'outil n'a pas "
                  "enregistré le projet.",
        "said": "Ce que dit le script (non vérifié)",
        # Why
        "blocked": "Ce script ne peut pas être lancé pour de vrai :",
        "blocked_line": "Ligne {line} : {name}. {why}",
        "why": {
            "not_adds": "Un lancement réel ne permet que des fonctions qui ajoutent, sur une liste "
                        "vérifiée. Celle-ci n'y est pas.",
            "not_proven": "Aucun essai dans Resolve n'a encore prouvé que cette fonction ajoute "
                          "seulement.",
            "order": "Le script doit d'abord créer un seul nouveau bin, l'ouvrir, puis seulement y "
                     "ajouter des subclips.",
            "bin_name": "Le nouveau bin n'a pas de nom.",
            "other_bin": "Le script ne peut ouvrir que le bin qu'il vient de créer.",
            "one_by_one": "Le script doit ajouter les subclips un par un.",
            "no_frames": "Chaque subclip doit avoir une première et une dernière image. Sinon, "
                         "Resolve ajouterait le fichier complet.",
            "strange": "Un des subclips ne correspond à aucun clip entre In et Out.",
        },
        "preview_incomplete": "La preview est incomplète. Un lancement réel n'est permis qu'après "
                              "une preview complète :",
        "line": "Ligne {line} : ",
        "exit": "Le script s'est arrêté lui-même : {text}",
        "crash": "Ligne {line} : le script a échoué. {text}",
        "timed_out": "Trop long, arrêté pendant cette étape : {phase}.",
        "stop": {
            "cancelled": "Annulé.",
            "too_many": "Plus de {count} changements.",
            "media_path": "{change} a reçu un fichier qui ne vient pas d'un clip du projet. Il n'a "
                          "pas été fait.",
            "not_allowed": "{change} n'est pas permis dans un lancement réel. Il n'a pas été fait.",
            "bin_exists": "Un bin « {name} » existe déjà. Rien n'a été ajouté.",
            "other_bin": "{change} visait un autre bin que le nouveau, ou le nouveau bin n'était "
                         "plus ouvert. Il n'a pas été fait.",
            "not_confirmed": "{change} n'est pas ce que vous avez confirmé. Il n'a pas été fait.",
            "not_new": "{change} n'a pas donné ce qui était demandé. Le script a été arrêté.",
            "place_changed": "Un autre projet ou une autre timeline a été ouvert. {change} n'a pas "
                             "été fait.",
            "wrong_project": "Le projet ouvert est « {name} », pas « {expected} ».",
        },
        # Undo
        "undo_there": "« Annuler les ajouts » supprime seulement les subclips de ce lancement, puis "
                      "le bin s'il est vide. Les fichiers sur le disque ne sont jamais touchés.",
        "undone": "Ajouts annulés le {time} par {name}.",
        "undone_kept": "Le bin est resté, car il contient autre chose.",
        "undone_same": "Rien d'autre n'a changé.",
        "undone_changed": "{count} autre(s) changement(s) pendant l'annulation. Vérifiez le projet.",
        "gone": "Ces subclips et ce bin ne sont plus dans le projet.",
        "used": "Rien n'a été supprimé : {count} subclip(s) sont utilisés. Retirez-les d'abord des "
                "timelines.",
        "used_line": "{name} ({timelines})", "used_unknown": "utilisé quelque part",
        "edited": "Des choses ont été modifiées depuis le lancement. Elles seraient perdues :",
        "undo_failed": "L'annulation n'a pas pu se faire. {reason}",
        "undo_left": "Resolve n'a pas supprimé {count} élément(s). Vous pouvez réessayer.",
        "interrupted": "L'outil s'est arrêté pendant ce lancement",
        "more": "... et {count} de plus.",
    },
    "en": {
        "title": "Real run",
        "phase": {
            "freeing": "Freeing memory for Resolve",
            "previewing": "New preview, without changing anything",
            "reading": "Reading the project, before the run",
            "running": "The script is adding to the project",
            "returning": "Going back to the bin that was open",
            "comparing": "Comparing with the state before",
            "checking": "Checking before the undo",
            "undoing": "Removing what this run added",
        },
        "step": "{done} of {total}", "step_reads": "{done} reads",
        "step_changes": "{done} addition(s) of {total}",
        "confirm_title": "Check this before you run it for real",
        "bin": "New bin",
        "low_memory": "Little memory is free on this computer ({free}%). Resolve can be very slow. "
                      "Close other programs before you run it.",
        "old_version": "This is no longer the approved version of the script. Start again.",
        "ok": "Finished: everything is as you confirmed",
        "not_started": "The run did not take place. Nothing was changed in Resolve",
        "cancelled_before": "You cancelled before it started. Nothing was changed in Resolve",
        "cancelled": "You cancelled: {done} of {total} subclip(s) were added",
        "stopped": "Stopped before the end: {done} of {total} subclip(s) were added",
        "bad": "WARNING: something else changed in the project",
        "wrong": "WARNING: some subclips are not as in the preview",
        "unknown": "WARNING: the tool does not know what was added",
        "unknown_text": "The run had started, but the comparison could not be made. Keep the same "
                        "project open in Resolve, then click the button.",
        "doubt": "Finished, but to be checked",
        "added": "{count} subclip(s) added to the bin \"{bin}\".",
        "nothing_added": "No subclip was added.",
        "made_ok": "Each subclip has the file, the start timecode and the length that were "
                   "announced.",
        "made_wrong": "{count} subclip(s) do not have the file, timecode or length that were "
                      "announced.",
        "made_unknown": "The tool could not check the timecode or the length of {count} subclip(s).",
        "rest_same": "Nothing else changed: {count} values compared in the timelines, bins, clips "
                     "and settings.",
        "rest_changed": "{count} other change(s) in the project. Check it before you save it.",
        "back": "The bin that was open before is open again.",
        "back_failed": "The bin that was open before could not be opened again.",
        "problem": {
            "path": "{name}: another file. Expected: {wanted}. Found: {found}.",
            "tc": "{name}: starts at {found}, instead of {wanted}.",
            "frames": "{name}: is {found} frames long, instead of {wanted}.",
        },
        "problems_title": "Subclips that are not as in the preview",
        "rest_title": "Other changes in the project",
        "place": "{clip} is not in the new bin.",
        "usage": "The \"Usage\" count of {count} clip(s) changed.",
        "limits": "The comparison only sees what Resolve lets the tool read. The tool did not save "
                  "the project.",
        "said": "What the script says (not verified)",
        "blocked": "This script cannot be run for real:",
        "blocked_line": "Line {line}: {name}. {why}",
        "why": {
            "not_adds": "A real run only allows functions that add something, on a reviewed list. "
                        "This one is not on it.",
            "not_proven": "No test in Resolve has proven yet that this function only adds.",
            "order": "The script must first create one new bin, open it, then only add subclips to "
                     "it.",
            "bin_name": "The new bin has no name.",
            "other_bin": "The script can only open the bin that it has just created.",
            "one_by_one": "The script must add the subclips one by one.",
            "no_frames": "Each subclip needs a first and a last frame. Without them, Resolve would "
                         "add the whole file.",
            "strange": "One of the subclips does not match any clip between In and Out.",
        },
        "preview_incomplete": "The preview is incomplete. A real run is only allowed after a "
                              "complete preview:",
        "line": "Line {line}: ",
        "exit": "The script stopped itself: {text}",
        "crash": "Line {line}: the script failed. {text}",
        "timed_out": "Too long, stopped during this step: {phase}.",
        "stop": {
            "cancelled": "Cancelled.",
            "too_many": "More than {count} changes.",
            "media_path": "{change} was given a file that does not come from a clip of the project. "
                          "It was not made.",
            "not_allowed": "{change} is not allowed in a real run. It was not made.",
            "bin_exists": "A bin \"{name}\" already exists. Nothing was added.",
            "other_bin": "{change} was about another bin than the new one, or the new bin was not "
                         "open any more. It was not made.",
            "not_confirmed": "{change} is not what you confirmed. It was not made.",
            "not_new": "{change} did not give what was asked. The script was stopped.",
            "place_changed": "Another project or timeline was opened. {change} was not made.",
            "wrong_project": "The open project is \"{name}\", not \"{expected}\".",
        },
        "undo_there": "Undo only removes the subclips of this run, then the bin if it is empty. The "
                      "files on the disk are never touched.",
        "undone": "Undone on {time} by {name}.",
        "undone_kept": "The bin stayed, because it contains something else.",
        "undone_same": "Nothing else changed.",
        "undone_changed": "{count} other change(s) during the undo. Check the project.",
        "gone": "These subclips and this bin are not in the project any more.",
        "used": "Nothing was removed: {count} subclip(s) are in use. Take them out of the timelines "
                "first.",
        "used_line": "{name} ({timelines})", "used_unknown": "used somewhere",
        "edited": "Some things were edited since the run. They would be lost:",
        "undo_failed": "The undo could not be made. {reason}",
        "undo_left": "Resolve did not remove {count} item(s). You can try again.",
        "interrupted": "The tool stopped during this run",
        "more": "... and {count} more.",
    },
}

FAILED = {
    "fr": {
        "refused": "Le checker refuse ce script.",
        "no_timeline": "Aucune timeline n'est ouverte.",
        "nothing": "Ce script n'ajoute rien au projet.",
        "different": "La timeline ou le projet a changé depuis la preview que vous avez confirmée. "
                     "Recommencez pour voir la nouvelle.",
        "place_changed": "Un autre projet ou une autre timeline a été ouvert depuis la preview.",
        "unexpected": "Erreur inattendue de l'outil.",
        "ended": "Le travail s'est arrêté sans explication.",
        "timed_out": "Resolve n'a pas répondu à temps.",
        "other_project": "Un autre projet est ouvert. Ouvrez celui du lancement, puis réessayez.",
        "not_ours": "Ces éléments étaient déjà là avant ce lancement. L'outil refuse de les "
                    "supprimer.",
        "undo_unknown": "L'annulation s'est arrêtée pendant la suppression : une partie est "
                        "peut-être déjà supprimée. Vous pouvez réessayer.",
        "old_version": "Ce n'est plus la version approuvée du script. Rien n'a été lancé.",
    },
    "en": {
        "refused": "The checker refuses this script.",
        "no_timeline": "No timeline is open.",
        "nothing": "This script does not add anything to the project.",
        "different": "The timeline or the project changed since the preview that you confirmed. "
                     "Start again to see the new one.",
        "place_changed": "Another project or timeline was opened since the preview.",
        "unexpected": "Unexpected error in the tool.",
        "ended": "The work ended without an explanation.",
        "timed_out": "Resolve did not answer in time.",
        "other_project": "Another project is open. Open the one of the run, then try again.",
        "not_ours": "These items were already there before this run. The tool refuses to remove "
                    "them.",
        "undo_unknown": "The undo stopped during the removal: a part may already be removed. You "
                        "can try again.",
        "old_version": "This is no longer the approved version of the script. Nothing was run.",
    },
}

# Buttons and notes of the library page
REAL_PAGE_TEXT = {
    "fr": {
        "real_title": "Lancer pour de vrai",
        "real_note": "Le script ajoute au projet ouvert, sur la vraie timeline. Vous voyez d'abord "
                     "une nouvelle preview, puis vous confirmez.",
        "real_start": "Lancer pour de vrai…", "real_again": "Lancer de nouveau…",
        "real_older": "Lancements précédents",
        "real_save": "Enregistrez votre projet dans Resolve (Cmd+S) avant de lancer. L'outil ne "
                     "l'enregistre jamais lui-même. Si Live Save est activé, Resolve enregistre "
                     "tout seul.",
        "real_hands": "Ne touchez pas à Resolve pendant le lancement.",
        "real_saved": "J'ai enregistré le projet et vérifié la liste",
        "real_go": "Confirmer et lancer", "real_stop": "Ne pas lancer",
        "real_cancelling": "Annulation…",
        "real_recover": "Comparer le projet maintenant",
        "undo": "Annuler les ajouts", "undo_yes": "Oui, supprimer ces ajouts",
        "undo_edited": "Supprimer avec ces modifications",
        "undo_sure": "Supprimer du projet {count} subclip(s) et leur bin ?",
    },
    "en": {
        "real_title": "Run for real",
        "real_note": "The script adds to the open project, on the real timeline. You first see a "
                     "new preview, then you confirm.",
        "real_start": "Run for real…", "real_again": "Run again…",
        "real_older": "Earlier runs",
        "real_save": "Save your project in Resolve (Cmd+S) before you run it. The tool never saves "
                     "it itself. If Live Save is on, Resolve saves by itself.",
        "real_hands": "Do not touch Resolve during the run.",
        "real_saved": "I saved the project and checked the list",
        "real_go": "Confirm and run", "real_stop": "Do not run",
        "real_cancelling": "Cancelling…",
        "real_recover": "Compare the project now",
        "undo": "Undo", "undo_yes": "Yes, remove these additions",
        "undo_edited": "Remove with these edits",
        "undo_sure": "Remove {count} subclip(s) and their bin from the project?",
    },
}
