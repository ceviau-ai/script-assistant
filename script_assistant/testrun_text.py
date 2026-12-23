"""Text of the test runs. In French, technical terms stay in English."""

TEXT = {
    "fr": {
        "title": "Test sur une copie de la timeline",
        "phase": {
            "freeing": "Libération de la mémoire pour Resolve",
            "previewing": "Nouvelle preview, sans rien changer",
            "reading": "Lecture du projet, avant le test",
            "copying": "Copie de la timeline",
            "running": "Le script tourne sur la copie",
            "returning": "Retour à la timeline d'origine",
            "comparing": "Comparaison avec l'état d'avant",
        },
        "slow_copy": "Resolve travaille encore. La copie prend plus de temps que d'habitude. Ne "
                     "touchez pas à Resolve : le test continue tout seul.",
        "low_memory": "Il reste peu de mémoire libre sur cet ordinateur : {free} %",
        "low_memory_text": "L'outil a déjà demandé à Ollama de décharger son modèle. Resolve peut "
                           "quand même être très lent pendant le test. Vous pouvez fermer d'autres "
                           "programmes, puis continuer, ou arrêter ici. Rien n'a été changé dans "
                           "Resolve.",
        "step": "{done} sur {total}",
        "step_changes": "{done} changement(s) sur {total}",
        # How it ended
        "ok": "Test terminé : tout correspond à la preview",
        "doubt": "Test terminé, mais à vérifier",
        "bad": "ATTENTION : quelque chose a changé en dehors de la copie",
        "not_started": "Le test n'a pas eu lieu. Rien n'a été changé dans Resolve",
        "cancelled_before": "Vous avez annulé avant la copie. Rien n'a été changé dans Resolve",
        "cancelled": "Vous avez annulé pendant le test",
        "stopped": "Le script s'est arrêté avant la fin",
        "not_run": "La timeline a été copiée, mais le script n'a pas pu tourner jusqu'au bout",
        "not_back": "ATTENTION : Resolve n'est pas revenu à la timeline d'origine",
        "back": "Resolve est revenu à la timeline d'origine « {timeline} ».",
        "back_failed": "L'outil n'a pas pu rouvrir la timeline d'origine « {timeline} ». "
                       "Ouvrez-la à la main avant de continuer : la copie est peut-être encore "
                       "ouverte.",
        "playhead": "Le playhead a été remis à sa place.",
        "playhead_last": "Le playhead était après la dernière image ({old}). Il est maintenant sur "
                         "la dernière image ({new}) : c'est normal.",
        "playhead_lost": "Le playhead n'a pas pu être remis à sa place : il était à {old}, il est à "
                         "{new}.",
        "playhead_unknown": "La position du playhead n'a pas pu être vérifiée après la suppression.",
        "rest_same": "Rien d'autre n'a changé : {count} valeurs comparées dans les autres "
                     "timelines, les bins, les clips et les réglages.",
        "rest_changed": "{count} changement(s) en dehors de la copie. Vérifiez le projet avant de "
                        "l'enregistrer.",
        "rest_unknown": "La comparaison n'a pas pu se faire : l'outil ne sait pas si autre chose a "
                        "changé.",
        "matches": "Ce qui a été fait correspond à la preview.",
        "matches_nothing": "Le script n'a rien changé, comme la preview l'annonçait.",
        "differs": "Ce qui a été fait ne correspond pas à la preview.",
        "limits": "La comparaison ne voit que ce que Resolve permet de lire : pas le contenu des "
                  "grades ni des compositions Fusion.",
        "not_saved": "L'outil n'a pas enregistré le projet.",
        # Why
        "blocked": "Le script utilise des fonctions qui ne sont pas permises dans un test :",
        "blocked_line": "Ligne {line} : {name}. {why}",
        "why": {
            "shared": "Un grade, une version ou un flag peut être partagé avec la timeline "
                      "d'origine ou avec le clip dans le bin : une copie ne les protège pas.",
            "switches": "Un test ne peut pas ouvrir, créer, supprimer ou enregistrer un projet ou "
                        "une timeline.",
            "outside": "Cela change un bin, un clip dans un bin, un réglage ou le projet : une "
                       "copie de la timeline ne les protège pas.",
            "not_reviewed": "Cette fonction n'a pas été vérifiée pour les tests.",
            "not_proven": "Aucun essai n'a encore prouvé que cette fonction change seulement la "
                          "copie.",
            "other_timeline": "Cela change une autre timeline que celle qui est ouverte.",
            "ripple": "La suppression avec ripple (rippleDelete) déplace les clips suivants. Elle n'a "
                      "pas encore été testée dans Resolve, donc un test la refuse pour l'instant. "
                      "Sans ripple, la suppression est permise.",
        },
        "preview_incomplete": "La nouvelle preview est incomplète. Un test n'est permis qu'après "
                              "une preview complète :",
        "line": "Ligne {line} : ",
        "timed_out": "Trop long, arrêté pendant cette étape : {phase}.",
        "crash": "Ligne {line} : le script a échoué. {text}",
        "exit": "Ligne {line} : le script s'est arrêté lui-même. {text}",
        "moved": "Quelqu'un a ouvert une autre timeline ou un autre projet pendant le test.",
        "stop": {
            "cancelled": "Annulé.",
            "too_many": "Plus de {count} changements. Le script tournait peut-être sans fin.",
            "ripple": "La suppression avec ripple n'a pas encore été testée dans Resolve. Elle n'a "
                      "pas été faite.",
            "not_allowed": "{change} n'est pas permis dans un test. Il n'a pas été fait.",
            "other_timeline": "{change} visait quelque chose en dehors de la copie. Il n'a pas "
                              "été fait.",
            "place_changed": "Un autre projet ou une autre timeline a été ouvert pendant le test. "
                             "{change} n'a pas été fait.",
            "wrong_place": "{change} n'a pas mis les clips dans la copie. Vérifiez les autres "
                           "timelines.",
            "wrong_project": "Le projet ouvert est « {name} », pas « {expected} ».",
        },
        # What was done
        "done_title": "Ce qui a été fait : {count} changement(s)",
        "done_none": "Aucun changement n'a été fait.",
        "missing_title": "Annoncé par la preview, mais pas fait",
        "extra_title": "Fait, mais pas annoncé par la preview",
        "state": {"done": "", "refused": "REFUSÉ PAR RESOLVE", "error": "ERREUR",
                  "sent": "RÉSULTAT INCONNU"},
        "state_note": {
            "refused": "Resolve n'a pas fait ce changement.",
            "error": "Resolve a donné une erreur : {text}",
            "sent": "Ce changement a été demandé à Resolve, mais le test s'est arrêté avant la "
                    "réponse. Il a peut-être été fait : regardez la copie.",
        },
        "other_order": "Les mêmes changements ont été faits, mais dans un autre ordre.",
        "closed_only": "Le script n'est pas allé jusqu'au bout. Voice Isolation et Dialogue Leveler "
                       "n'ont pas pu être comparés : Resolve ne les donne que pour la timeline "
                       "ouverte.",
        "unseen": "Resolve dit que {name} a réussi, mais la comparaison ne voit aucun changement. "
                  "La valeur était peut-être déjà la même.",
        "unexplained": "La copie a aussi changé d'une façon que les fonctions du script "
                       "n'expliquent pas : {reads}.",
        "copy_title": "Ce qui a vraiment changé sur la copie",
        "copy_none": "La comparaison ne voit aucun changement sur la copie.",
        "more": "... et {count} de plus.",
        "added": "Ajouté : {clip}", "removed": "Supprimé : {clip}",
        "value": "{what}. {field} : {old} → {new}",
        "linked_title": "Clips liés (audio et vidéo)",
        "linked": "{clip} {did}. Son clip lié, {linked}, {linked_did}.",
        "linked_apart": "Ils ne sont plus synchronisés.",
        "linked_deleted_apart": "Un des deux reste seul.",
        "linked_together": "{count} autre(s) paire(s) de clips liés ont changé ensemble.",
        "did": {"deleted": "a été supprimé", "moved": "a été déplacé ({moves})",
                "trimmed": "a été coupé ou allongé ({moves})", "same": "n'a pas changé"},
        "frames": "{count} frame(s)", "ends": "début {start}, fin {end}",
        "track_only": "autre piste",
        "rest_title": "Changements en dehors de la copie",
        "usage_title": "Compteur d'utilisation",
        "usage": "Normal tant que la copie existe : Resolve compte plus d'utilisations pour "
                 "{count} clip(s) dans les bins. L'outil vérifie ces compteurs après la suppression.",
        "usage_back": "Les compteurs d'utilisation de {count} clip(s) sont revenus.",
        "usage_stuck": "Des compteurs d'utilisation ne sont pas revenus : {clips}. C'est normal "
                       "seulement si une autre timeline a été modifiée depuis le test.",
        "usage_unknown": "Les compteurs d'utilisation n'ont pas pu être vérifiés après la "
                         "suppression.",
        "usage_line": "{clip} : {old} → {new}",
        "said": "Ce que dit le script : NON VÉRIFIÉ",
        # The copy
        "copy": "Copie : « {name} »",
        "copy_there": "La copie est dans le projet. Elle y reste jusqu'à ce que vous la "
                      "supprimiez.",
        "copy_kept": "Vous avez gardé cette copie. Elle reste dans le projet.",
        "copy_deleted": "Copie supprimée le {time}.",
        "copy_gone": "La copie n'était plus dans le projet.",
        "copy_maybe": "Il y a peut-être une copie dans le projet : cherchez ce nom dans les bins.",
        "deleting": "Suppression de la copie",
        "edited": "La copie a été modifiée depuis le test. Supprimer aussi ces modifications ?",
        "edited_unknown": "L'outil ne sait pas si la copie a été modifiée depuis le test. La "
                          "supprimer quand même ?",
        "delete_failed": "La copie n'a pas été supprimée. {reason}",
        "others_missing": "ATTENTION : une autre timeline a disparu pendant la suppression. "
                          "Vérifiez le projet avant de l'enregistrer.",
        "interrupted": "L'outil a été arrêté pendant ce test",
        "interrupted_text": "La copie est peut-être encore ouverte dans Resolve. Cliquez sur le "
                            "bouton pour revenir à la timeline d'origine et comparer.",
        "nothing": "rien", "none": "aucun(e)", "yes": "oui", "no": "non", "unnamed": "sans nom",
        "marker": "{color} « {name} », durée {duration}",
        "marker_note": ", note « {} »", "marker_hidden": ", données cachées « {} »",
        "bin_clip": "le clip de bin « {name} » ({bin})", "clip": "le clip « {name} » ({track}, {time})",
        "the_timeline": "La timeline", "a_timeline": "la timeline « {name} »",
        "a_bin": "le bin « {name} »", "the_project": "le projet", "in": "{clip}, dans {timeline}",
        "track": {"video": "piste vidéo {number}", "audio": "piste audio {number}",
                  "subtitle": "piste de sous-titres {number}"},
        "tracks": {"video": "vidéo", "audio": "audio", "subtitle": "sous-titres"},
    },
    "en": {
        "title": "Test on a copy of the timeline",
        "phase": {
            "freeing": "Freeing memory for Resolve",
            "previewing": "New preview, without changing anything",
            "reading": "Reading the project, before the test",
            "copying": "Copying the timeline",
            "running": "The script is running on the copy",
            "returning": "Going back to the original timeline",
            "comparing": "Comparing with the state before",
        },
        "slow_copy": "Resolve is still working. The copy takes longer than usual. Do not touch "
                     "Resolve: the test continues by itself.",
        "low_memory": "Not much memory is free on this computer: {free} %",
        "low_memory_text": "The tool already asked Ollama to unload its model. Resolve can still be "
                           "very slow during the test. You can close other programs, then continue, "
                           "or stop here. Nothing was changed in Resolve.",
        "step": "{done} of {total}",
        "step_changes": "{done} change(s) of {total}",
        "ok": "Test finished: everything matches the preview",
        "doubt": "Test finished, but check it",
        "bad": "WARNING: something changed outside the copy",
        "not_started": "The test did not run. Nothing was changed in Resolve",
        "cancelled_before": "You cancelled before the copy. Nothing was changed in Resolve",
        "cancelled": "You cancelled during the test",
        "stopped": "The script stopped before its end",
        "not_run": "The timeline was copied, but the script could not run to its end",
        "not_back": "WARNING: Resolve did not go back to the original timeline",
        "back": "Resolve is back on the original timeline \"{timeline}\".",
        "back_failed": "The tool could not open the original timeline \"{timeline}\" again. Open "
                       "it by hand before you continue: the copy may still be open.",
        "playhead": "The playhead was put back in its place.",
        "playhead_last": "The playhead was after the last image ({old}). It is now on the last "
                         "image ({new}): this is normal.",
        "playhead_lost": "The playhead could not be put back: it was at {old}, it is at {new}.",
        "playhead_unknown": "The position of the playhead could not be checked after the deletion.",
        "rest_same": "Nothing else changed: {count} values compared in the other timelines, the "
                     "bins, the clips and the settings.",
        "rest_changed": "{count} change(s) outside the copy. Check the project before you save it.",
        "rest_unknown": "The comparison could not be made: the tool does not know if anything else "
                        "changed.",
        "matches": "What was done matches the preview.",
        "matches_nothing": "The script changed nothing, as the preview announced.",
        "differs": "What was done does not match the preview.",
        "limits": "The comparison only sees what Resolve lets it read: not the content of grades "
                  "or Fusion compositions.",
        "not_saved": "The tool did not save the project.",
        "blocked": "The script uses functions that are not allowed in a test:",
        "blocked_line": "Line {line}: {name}. {why}",
        "why": {
            "shared": "A grade, a version or a flag can be shared with the original timeline or "
                      "with the clip in the bin: a copy does not protect them.",
            "switches": "A test cannot open, create, delete or save a project or a timeline.",
            "outside": "This changes a bin, a clip in a bin, a setting or the project: a copy of "
                       "the timeline does not protect them.",
            "not_reviewed": "This function was not reviewed for test runs.",
            "not_proven": "No trial has proved yet that this function only changes the copy.",
            "other_timeline": "This changes another timeline than the one that is open.",
            "ripple": "A ripple deletion (rippleDelete) moves the clips that follow. It was not "
                      "tested in Resolve yet, so a test refuses it for now. Without ripple, the "
                      "deletion is allowed.",
        },
        "preview_incomplete": "The new preview is incomplete. A test is only allowed after a "
                              "complete preview:",
        "line": "Line {line}: ",
        "timed_out": "Too long, stopped during this step: {phase}.",
        "crash": "Line {line}: the script failed. {text}",
        "exit": "Line {line}: the script stopped itself. {text}",
        "moved": "Someone opened another timeline or project during the test.",
        "stop": {
            "cancelled": "Cancelled.",
            "too_many": "More than {count} changes. The script may have been running forever.",
            "ripple": "Ripple deletion was not tested in Resolve yet. It was not done.",
            "not_allowed": "{change} is not allowed in a test. It was not done.",
            "other_timeline": "{change} was about something outside the copy. It was not done.",
            "place_changed": "Another project or timeline was opened during the test. {change} was "
                             "not done.",
            "wrong_place": "{change} did not put the clips in the copy. Check the other timelines.",
            "wrong_project": "The open project is \"{name}\", not \"{expected}\".",
        },
        "done_title": "What was done: {count} change(s)",
        "done_none": "No change was made.",
        "missing_title": "Announced by the preview, but not done",
        "extra_title": "Done, but not announced by the preview",
        "state": {"done": "", "refused": "REFUSED BY RESOLVE", "error": "ERROR",
                  "sent": "RESULT UNKNOWN"},
        "state_note": {
            "refused": "Resolve did not make this change.",
            "error": "Resolve gave an error: {text}",
            "sent": "This change was sent to Resolve, but the test stopped before the answer. It "
                    "may have been made: look at the copy.",
        },
        "other_order": "The same changes were made, but in another order.",
        "closed_only": "The script did not reach its end. Voice Isolation and Dialogue Leveler could "
                       "not be compared: Resolve only gives them for the open timeline.",
        "unseen": "Resolve says that {name} succeeded, but the comparison sees no change. The "
                  "value may already have been the same.",
        "unexplained": "The copy also changed in a way that the functions of the script do not "
                       "explain: {reads}.",
        "copy_title": "What really changed on the copy",
        "copy_none": "The comparison sees no change on the copy.",
        "more": "... and {count} more.",
        "added": "Added: {clip}", "removed": "Deleted: {clip}",
        "value": "{what}. {field}: {old} → {new}",
        "linked_title": "Linked clips (audio and video)",
        "linked": "{clip} {did}. Its linked clip, {linked}, {linked_did}.",
        "linked_apart": "They are out of sync now.",
        "linked_deleted_apart": "One of the two is left alone.",
        "linked_together": "{count} other pair(s) of linked clips changed together.",
        "did": {"deleted": "was deleted", "moved": "was moved ({moves})",
                "trimmed": "was trimmed or extended ({moves})", "same": "did not change"},
        "frames": "{count} frame(s)", "ends": "start {start}, end {end}",
        "track_only": "another track",
        "rest_title": "Changes outside the copy",
        "usage_title": "Usage count",
        "usage": "Expected while the copy exists: Resolve counts more uses of {count} clip(s) in "
                 "the bins. The tool checks these counts after the deletion.",
        "usage_back": "The usage counts of {count} clip(s) went back.",
        "usage_stuck": "Some usage counts did not go back: {clips}. This is only normal if another "
                       "timeline was edited since the test.",
        "usage_unknown": "The usage counts could not be checked after the deletion.",
        "usage_line": "{clip}: {old} → {new}",
        "said": "What the script says: NOT VERIFIED",
        "copy": "Copy: \"{name}\"",
        "copy_there": "The copy is in the project. It stays there until you delete it.",
        "copy_kept": "You kept this copy. It stays in the project.",
        "copy_deleted": "Copy deleted on {time}.",
        "copy_gone": "The copy was not in the project any more.",
        "copy_maybe": "There may be a copy in the project: look for this name in the bins.",
        "deleting": "Deleting the copy",
        "edited": "The copy was edited since the test. Delete these edits too?",
        "edited_unknown": "The tool does not know if the copy was edited since the test. Delete it "
                          "anyway?",
        "delete_failed": "The copy was not deleted. {reason}",
        "others_missing": "WARNING: another timeline disappeared during the deletion. Check the "
                          "project before you save it.",
        "interrupted": "The tool was stopped during this test",
        "interrupted_text": "The copy may still be open in Resolve. Click the button to go back to "
                            "the original timeline and compare.",
        "nothing": "nothing", "none": "none", "yes": "yes", "no": "no", "unnamed": "without a name",
        "marker": "{color} \"{name}\", length {duration}",
        "marker_note": ", note \"{}\"", "marker_hidden": ", hidden data \"{}\"",
        "bin_clip": "the bin clip \"{name}\" ({bin})", "clip": "the clip \"{name}\" ({track}, {time})",
        "the_timeline": "The timeline", "a_timeline": "the timeline \"{name}\"",
        "a_bin": "the bin \"{name}\"", "the_project": "the project", "in": "{clip}, in {timeline}",
        "track": {"video": "video track {number}", "audio": "audio track {number}",
                  "subtitle": "subtitle track {number}"},
        "tracks": {"video": "video", "audio": "audio", "subtitle": "subtitle"},
    },
}

# What each read means, in plain words
FIELDS = {
    "fr": {
        "GetName": "Nom", "GetStart": "Début", "GetEnd": "Fin", "GetTrackTypeAndIndex": "Piste",
        "GetClipEnabled": "Actif", "GetClipColor": "Couleur", "GetFlagList": "Flags",
        "GetMarkers": "Marker", "GetProperties": "Propriété", "GetFades": "Fade",
        "GetSpeed": "Vitesse", "GetLeftOffset": "Marge au début", "GetRightOffset": "Marge à la fin",
        "GetSourceStartFrame": "Première image source", "GetSourceEndFrame": "Dernière image source",
        "GetCurrentVersion": "Version de couleur", "GetLinkedItems": "Clips liés",
        "GetMediaPoolItem": "Clip source", "GetIsEnabled": "Active", "GetSettings": "Réglage",
        "GetStartTimecode": "Timecode de début", "GetStartFrame": "Première image",
        "GetEndFrame": "Fin de la timeline", "GetMarkInOut": "Points in et out",
        "GetOutputBlanking": "Blanking", "GetTrackCount": "Nombre de pistes",
        "GetTrackName": "Nom de la piste", "GetIsTrackEnabled": "Piste active",
        "GetIsTrackLocked": "Piste verrouillée", "GetTrackSubType": "Type de piste",
        "GetItemListInTrack": "Clips de la piste", "GetTimelineCount": "Nombre de timelines",
        "GetRenderJobList": "Render jobs", "GetColorGroupsList": "Color groups",
        "GetCurrentTimeline": "Timeline ouverte", "GetCurrentTimecode": "Playhead",
        "GetCurrentFolder": "Bin ouvert", "GetRootFolder": "Bin principal",
        "GetClipList": "Contenu du bin", "GetSubFolderList": "Sous-bins",
        "GetMetadata": "Métadonnée", "GetThirdPartyMetadata": "Métadonnée",
        "GetAudioMapping": "Canaux audio", "GetClipProperty": "Propriété",
        "GetMediaPool": "Media Pool", "items": "Clips",
    },
    "en": {
        "GetName": "Name", "GetStart": "Start", "GetEnd": "End", "GetTrackTypeAndIndex": "Track",
        "GetClipEnabled": "Enabled", "GetClipColor": "Color", "GetFlagList": "Flags",
        "GetMarkers": "Marker", "GetProperties": "Property", "GetFades": "Fade",
        "GetSpeed": "Speed", "GetLeftOffset": "Handle at the start",
        "GetRightOffset": "Handle at the end", "GetSourceStartFrame": "First source frame",
        "GetSourceEndFrame": "Last source frame", "GetCurrentVersion": "Color version",
        "GetLinkedItems": "Linked clips", "GetMediaPoolItem": "Source clip",
        "GetIsEnabled": "Enabled", "GetSettings": "Setting", "GetStartTimecode": "Start timecode",
        "GetStartFrame": "First frame", "GetEndFrame": "End of the timeline",
        "GetMarkInOut": "In and out points", "GetOutputBlanking": "Blanking",
        "GetTrackCount": "Number of tracks", "GetTrackName": "Track name",
        "GetIsTrackEnabled": "Track enabled", "GetIsTrackLocked": "Track locked",
        "GetTrackSubType": "Track type", "GetItemListInTrack": "Clips of the track",
        "GetTimelineCount": "Number of timelines", "GetRenderJobList": "Render jobs",
        "GetColorGroupsList": "Color groups", "GetCurrentTimeline": "Open timeline",
        "GetCurrentTimecode": "Playhead", "GetCurrentFolder": "Open bin",
        "GetRootFolder": "Main bin", "GetClipList": "Content of the bin",
        "GetSubFolderList": "Sub-bins", "GetMetadata": "Metadata",
        "GetThirdPartyMetadata": "Metadata", "GetAudioMapping": "Audio channels",
        "GetClipProperty": "Property", "GetMediaPool": "Media Pool", "items": "Clips",
    },
}

FAILED = {
    "fr": {
        "refused": "Le checker refuse ce script.",
        "no_timeline": "Aucune timeline n'est ouverte.",
        "place_changed": "Un autre projet ou une autre timeline a été ouvert depuis la preview. "
                         "Rien n'a été copié.",
        "name_used": "Une timeline porte déjà le nom prévu pour la copie. Essayez de nouveau.",
        "not_duplicated": "Resolve n'a pas copié la timeline. Le script n'a pas été lancé.",
        "copy_not_new": "Resolve n'a pas donné une nouvelle timeline avec le bon nom. Le script "
                        "n'a pas été lancé.",
        "copy_not_current": "La copie n'est pas devenue la timeline ouverte. Le script n'a pas été "
                            "lancé.",
        "copy_playhead": "Le playhead de la copie n'a pas pu être mis au même endroit. Le script "
                         "n'a pas été lancé.",
        "copy_differs": "La copie n'a pas les mêmes clips que la timeline d'origine. Le script n'a "
                        "pas été lancé.",
        "unexpected": "Erreur inattendue de l'outil.",
        "ended": "Le test s'est arrêté sans explication.",
        "timed_out": "Resolve n'a pas répondu à temps.",
        "other_project": "Un autre projet est ouvert. Ouvrez celui du test, puis réessayez.",
        "not_a_copy": "Cette timeline n'est pas la copie de ce test. L'outil refuse de la "
                      "supprimer.",
        "no_original": "La copie est ouverte, et la timeline d'origine n'a pas pu être rouverte.",
        "not_deleted": "Resolve n'a pas supprimé la copie.",
    },
    "en": {
        "refused": "The checker refuses this script.",
        "no_timeline": "No timeline is open.",
        "place_changed": "Another project or timeline was opened since the preview. Nothing was "
                         "copied.",
        "name_used": "A timeline already has the name planned for the copy. Try again.",
        "not_duplicated": "Resolve did not copy the timeline. The script was not run.",
        "copy_not_new": "Resolve did not give a new timeline with the right name. The script was "
                        "not run.",
        "copy_not_current": "The copy did not become the open timeline. The script was not run.",
        "copy_playhead": "The playhead of the copy could not be put in the same place. The script "
                         "was not run.",
        "copy_differs": "The copy does not have the same clips as the original timeline. The "
                        "script was not run.",
        "unexpected": "Unexpected error in the tool.",
        "ended": "The test ended without an explanation.",
        "timed_out": "Resolve did not answer in time.",
        "other_project": "Another project is open. Open the one of the test, then try again.",
        "not_a_copy": "This timeline is not the copy of this test. The tool refuses to delete it.",
        "no_original": "The copy is open, and the original timeline could not be opened again.",
        "not_deleted": "Resolve did not delete the copy.",
    },
}

# Buttons and notes of the pages
PAGE_TEXT = {
    "fr": {
        "test_title": "Tester sur une copie",
        "test_note": "L'outil copie la timeline ouverte et lance le script sur la copie. La "
                     "timeline d'origine ne change pas.",
        "test_start": "Tester sur une copie",
        "test_again": "Tester de nouveau",
        "test_older": "Tests précédents",
        "test_remind": "Avant de commencer",
        "test_remind_save": "Enregistrez votre projet dans Resolve (Cmd+S). L'outil ne l'enregistre "
                            "jamais lui-même. Si Live Save est activé, Resolve enregistre tout seul.",
        "test_remind_copy": "La copie reste dans le projet jusqu'à ce que vous la supprimiez.",
        "test_remind_hands": "Ne touchez pas à Resolve pendant le test.",
        "test_low_go": "Continuer quand même",
        "test_low_stop": "Arrêter ici",
        "test_go": "Commencer le test",
        "test_not_now": "Pas maintenant",
        "test_cancelling": "Annulation : retour à la timeline d'origine…",
        "test_recover": "Revenir à l'origine et comparer",
        "test_busy": "Un test ou un lancement réel est en cours dans Resolve. Attendez qu'il soit "
                     "terminé.",
        "copy_keep": "Garder la copie",
        "copy_delete": "Supprimer la copie",
        "copy_sure": "Supprimer cette copie du projet ? L'outil ne peut pas la remettre. Il ne voit "
                     "pas les changements de grade ou de Fusion faits à la main.",
        "copy_delete_yes": "Oui, supprimer",
        "copy_delete_edited": "Supprimer avec ces modifications",
    },
    "en": {
        "test_title": "Test on a copy",
        "test_note": "The tool copies the open timeline and runs the script on the copy. The "
                     "original timeline does not change.",
        "test_start": "Test on a copy",
        "test_again": "Test again",
        "test_older": "Earlier tests",
        "test_remind": "Before you start",
        "test_remind_save": "Save your project in Resolve (Cmd+S). The tool never saves it itself. "
                            "If Live Save is on, Resolve saves by itself.",
        "test_remind_copy": "The copy stays in the project until you delete it.",
        "test_remind_hands": "Do not touch Resolve during the test.",
        "test_low_go": "Continue anyway",
        "test_low_stop": "Stop here",
        "test_go": "Start the test",
        "test_not_now": "Not now",
        "test_cancelling": "Cancelling: going back to the original timeline…",
        "test_recover": "Go back to the original and compare",
        "test_busy": "A test or a real run is in progress in Resolve. Wait until it is finished.",
        "copy_keep": "Keep the copy",
        "copy_delete": "Delete the copy",
        "copy_sure": "Delete this copy from the project? The tool cannot bring it back. It does not "
                     "see grade or Fusion changes made by hand.",
        "copy_delete_yes": "Yes, delete",
        "copy_delete_edited": "Delete with these edits",
    },
}
