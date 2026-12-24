"""Text of the assistant page. In French, technical terms stay in English.

The text of the TD inbox and the library is in td_text.py, that of the test runs in
testrun_text.py, and that of the real runs in realrun_text.py. They are added at the end.
"""

from .realrun_text import REAL_PAGE_TEXT
from .td_text import TD_TEXT
from .testrun_text import PAGE_TEXT

PAGE = {
    "fr": {
        "notice": "Version de développement. Le modèle fait souvent des erreurs.",
        "roles": {"assistant": "Assistant", "td": "TD"},
        "settings": "Configuration",
        "my_requests": "Mes demandes",
        "none_yet": "Aucune demande pour l'instant.",
        "new_request": "Nouvelle demande",
        "ask": "Que voulez-vous faire dans Resolve ?",
        "hint": "Une seule tâche à la fois. Par exemple : « Mettre un marker bleu au playhead ».",
        "write": "Écrire le script",
        "try_again": "Essayer avec ce texte",
        "keep_text": "Garder la demande",
        "changing": "Changer la demande. Le script actuel sera remplacé.",
        "again_after_sent": "Nouvelle demande à partir de celle-ci. Ce qui a été envoyé au TD ne "
                            "change pas.",
        "request": "Votre demande",
        "change": "Changer ma demande",
        "cancel": "Annuler",
        "cancelling": "Annulation…",
        "clip_question": "Dans cette demande, que veut dire « clip » ?",
        "clip_bin": "Un clip dans un bin",
        "clip_bin_note": "Le média source, dans le Media Pool",
        "clip_timeline": "Un clip dans la timeline",
        "clip_timeline_note": "Seulement cette utilisation du clip",
        "clip_answer": "« Clip » veut dire",
        "progress": {
            "queued": "En attente : une autre demande est en cours",
            "searching": "Recherche des fonctions de Resolve",
            "writing": "Le modèle écrit le script, tentative {attempt} sur {limit}",
            "previewing": "Preview dans Resolve, sans rien changer",
        },
        "progress_note": "Souvent moins d'une minute, parfois plusieurs.",
        "seconds": "s",
        "status": {
            "question": "Question à répondre", "several": "Plusieurs tâches",
            "not_possible": "Toujours refusée", "queued": "En attente", "writing": "En cours",
            "previewing": "Preview en cours", "refused": "Pas de script",
            "ready": "Preview à vérifier", "no_preview": "Pas de preview", "error": "Erreur",
            "cancelled": "Annulée", "interrupted": "Interrompue", "replaced": "Remplacée",
            "sent": "Envoyée au TD",
        },
        "flags": {"no": "ne correspond pas", "unsure": "correspondance incertaine",
                  "none": "sans script", "incomplete": "preview incomplète",
                  "no_preview": "preview à faire"},
        "several_title": "Cette demande contient plusieurs tâches",
        "several_text": "Envoyez-les une à la fois : le modèle réussit mieux, et chaque preview est "
                        "plus facile à vérifier. Cette liste reste ici pour les suivantes.",
        "one_part": "Écrire ce script",
        "one_task": "C'est une seule tâche : essayer quand même",
        "refused_early_title": "L'outil ne peut pas faire cela",
        "refused_early": "Le modèle n'a pas été lancé. Vous pouvez changer votre demande, ou "
                         "l'envoyer au TD sans script.",
        "not_that": "Ce n'est pas ma demande : essayer quand même",
        "refused_title": "L'outil n'a pas réussi à écrire un script sûr",
        "refused_text": "Le checker a refusé les {limit} tentatives. Rien n'a été lancé. Vous "
                        "pouvez changer votre demande, ou l'envoyer au TD sans script.",
        "reasons": "Raisons du dernier refus",
        "line": "Ligne",
        "no_preview_title": "Le script est écrit, mais la preview n'a pas pu se faire",
        "no_preview_text": "Un script ne peut pas être envoyé sans preview. Corrigez le problème, "
                           "puis refaites la preview. Vous pouvez aussi envoyer la demande sans "
                           "script.",
        "unpreviewed_title": "Le script est écrit, sans preview",
        "unpreviewed_text": "Vous pouvez envoyer le script au TD sans preview : ce sera indiqué "
                            "clairement. Il ne pourra pas être approuvé avant une preview complète.",
        "send_unpreviewed": "Envoyer au TD sans preview",
        "stopped_title": "Aucun script n'a été écrit",
        "stopped_text": "Votre demande est gardée. Vous pouvez la changer et essayer de nouveau, "
                        "ou l'envoyer au TD sans script.",
        "replaced_text": "Vous avez changé cette demande. Voir la nouvelle dans la liste.",
        "words_only": "La recherche par le sens était indisponible : le script peut être moins bon.",
        "errors": {
            "cancelled": "Vous avez annulé.",
            "export": "Un script ne peut jamais exporter un fichier : il pourrait écraser un média. "
                      "Faites l'export à la main dans Resolve.",
            "render": "Un script ne peut jamais préparer ou lancer un render. Faites-le à la main "
                      "dans Resolve, dans la page Deliver.",
            "interrupted": "L'outil a été arrêté pendant le travail.",
            "station_none": "Pas disponible : il n'y a pas de Resolve sur l'ordinateur de cet outil. "
                            "Une preview, une approbation et un lancement en ont besoin.",
            "station_remote": "Pas disponible sur cet ordinateur : Resolve est sur l'ordinateur du "
                              "site. Ouvrez cette page là-bas pour faire ou envoyer une preview, "
                              "ou pour lancer un script.",
            "not_approved": "Seul un script approuvé, dans sa version actuelle, peut être testé ou "
                            "lancé.",
            "unexpected": "Erreur inattendue de l'outil",
            "index_missing": "L'index de l'API n'est pas encore créé. Ouvrir la page Configuration.",
            "checker_changed": "Le checker refuse maintenant ce script. Changez la demande pour en "
                               "écrire un nouveau.",
            "timed_out": "Resolve n'a pas répondu à temps.",
            "no_project": "Aucun projet n'est ouvert dans Resolve.",
        },
        "health_title": "À corriger",
        "health_again": "Vérifier de nouveau",
        "health_outdated": "Resolve ou sa documentation a changé. Refaire l'index dans la page "
                           "Configuration.",
        "you_asked": "Vous avez demandé",
        "preview_again": "Refaire la preview",
        "on": "Éléments touchés",
        "details": "Détails",
        "said": "Ce que dit le script : NON VÉRIFIÉ",
        "said_note": "Ces messages viennent du script. Ils peuvent être faux.",
        "show_code": "Voir le code",
        "hide_code": "Cacher le code",
        "code_note": "Accepté par le checker. Cela ne prouve pas qu'il fait ce qui est demandé.",
        "match_question": "La preview correspond-elle à votre demande ?",
        "match": {"yes": "Oui", "no": "Non", "unsure": "Pas sûr"},
        "match_flag": {
            "no": "Vous pouvez envoyer quand même. Le TD verra que la preview ne correspond pas.",
            "unsure": "Vous pouvez envoyer quand même. Le TD verra que vous n'êtes pas sûr.",
        },
        "comment": "Commentaire pour le TD (facultatif)",
        "send": "Envoyer au TD",
        "sending": "Vérification du projet…",
        "send_without": "Envoyer au TD sans script",
        "answer_first": "Répondez d'abord à la question.",
        "sent_title": "Envoyée au TD",
        "sent_script": "Envoyée le {time}, avec le script et la preview ci-dessous.",
        "sent_no_preview": "Envoyée le {time}, avec le script ci-dessous, SANS preview.",
        "sent_no_script": "Envoyée le {time}, sans script.",
        "sent_note": "Le TD n'a pas encore répondu. Sa décision et son commentaire seront "
                     "affichés ici.",
        "your_answer": "Correspond à la demande",
        "your_comment": "Commentaire",
        "lost": "L'outil ne répond pas. Vérifier qu'il est lancé dans le Terminal.",
        "place_changed": "Resolve a changé depuis la preview. La preview était pour le projet "
                         "« {old_project} », timeline « {old_timeline} ». Maintenant : projet "
                         "« {project} », timeline « {timeline} ». Refaites la preview avant "
                         "d'envoyer.",
        "place_unknown": "Impossible de vérifier que le projet est toujours le même. Rien n'a été "
                         "envoyé. {reason}",
        "none": "aucun(e)",
        "bad_text": "Écrivez une demande de 1 à {limit} caractères.",
        "bad_comment": "Le commentaire dépasse {limit} caractères.",
        "bad_state": "La demande a changé entre-temps. Voici son état actuel.",
        "not_found": "Demande introuvable.",
        "bad_request": "Demande refusée par le serveur.",
        "not_signed": "Cette adresse s'ouvre seulement à partir de postflow.",
        "back_to_postflow": "Retour à postflow",
        "theme": "Page claire ou sombre",
        "light": "Clair",
        "dark": "Sombre",
        "language": "Langue",
        "session": "Votre session est terminée. Connectez-vous de nouveau.",
        "not_for_you": "Votre rôle ne donne pas accès à cette page.",
        "approved_title": "Scripts approuvés",
        "approved_note": "Un script approuvé peut être faux pour votre projet : faites toujours une "
                         "preview, et comparez-la avec ce que vous voulez.",
        "approved_no_run": "Ce script ne peut pas être lancé d'ici : seuls les scripts qui ajoutent "
                           "au projet, sans rien changer d'autre, peuvent l'être.",
    },
    "en": {
        "notice": "Development version. The model often makes mistakes.",
        "roles": {"assistant": "Assistant", "td": "TD"},
        "settings": "Configuration",
        "my_requests": "My requests",
        "none_yet": "No requests yet.",
        "new_request": "New request",
        "ask": "What do you want to do in Resolve?",
        "hint": "One task at a time. For example: \"Add a blue marker at the playhead\".",
        "write": "Write the script",
        "try_again": "Try with this text",
        "keep_text": "Keep the request",
        "changing": "Change the request. The current script will be replaced.",
        "again_after_sent": "New request based on this one. What was sent to the TD does not "
                            "change.",
        "request": "Your request",
        "change": "Change my request",
        "cancel": "Cancel",
        "cancelling": "Cancelling…",
        "clip_question": "In this request, what does \"clip\" mean?",
        "clip_bin": "A clip in a bin",
        "clip_bin_note": "The source media, in the Media Pool",
        "clip_timeline": "A clip in the timeline",
        "clip_timeline_note": "Only this use of the clip",
        "clip_answer": "\"Clip\" means",
        "progress": {
            "queued": "Waiting: another request is in progress",
            "searching": "Searching for Resolve functions",
            "writing": "The model is writing the script, attempt {attempt} of {limit}",
            "previewing": "Previewing in Resolve, without changing anything",
        },
        "progress_note": "Often less than a minute, sometimes several.",
        "seconds": "s",
        "status": {
            "question": "Question to answer", "several": "Several tasks",
            "not_possible": "Always refused", "queued": "Waiting", "writing": "In progress",
            "previewing": "Previewing", "refused": "No script", "ready": "Preview to check",
            "no_preview": "No preview", "error": "Error", "cancelled": "Cancelled",
            "interrupted": "Interrupted", "replaced": "Replaced", "sent": "Sent to TD",
        },
        "flags": {"no": "does not match", "unsure": "not sure it matches",
                  "none": "without a script", "incomplete": "incomplete preview",
                  "no_preview": "needs a preview"},
        "several_title": "This request has several tasks",
        "several_text": "Send them one at a time: the model does better, and each preview is easier "
                        "to check. This list stays here for the next ones.",
        "one_part": "Write this script",
        "one_task": "It is one task: try anyway",
        "refused_early_title": "The tool cannot do this",
        "refused_early": "The model was not started. You can change your request, or send it to the "
                         "TD without a script.",
        "not_that": "This is not what I asked: try anyway",
        "refused_title": "The tool could not write a safe script",
        "refused_text": "The checker refused all {limit} attempts. Nothing was run. You can change "
                        "your request, or send it to the TD without a script.",
        "reasons": "Reasons for the last refusal",
        "line": "Line",
        "no_preview_title": "The script is written, but the preview could not run",
        "no_preview_text": "A script cannot be sent without a preview. Fix the problem, then "
                           "preview again. You can also send the request without a script.",
        "unpreviewed_title": "The script is written, without a preview",
        "unpreviewed_text": "You can send the script to the TD without a preview: this will be "
                            "clearly marked. It cannot be approved before a complete preview.",
        "send_unpreviewed": "Send to TD without a preview",
        "stopped_title": "No script was written",
        "stopped_text": "Your request is saved. You can change it and try again, or send it to the "
                        "TD without a script.",
        "replaced_text": "You changed this request. See the new one in the list.",
        "words_only": "Search by meaning was unavailable: the script may be less good.",
        "errors": {
            "cancelled": "You cancelled.",
            "export": "A script can never export a file: it could overwrite media. Do the export by "
                      "hand in Resolve.",
            "render": "A script can never prepare or start a render. Do it by hand in Resolve, on "
                      "the Deliver page.",
            "station_none": "Not available: there is no Resolve on the computer of this tool. A "
                            "preview, an approval and a run need it.",
            "station_remote": "Not available on this computer: Resolve is on the computer of the "
                              "site. Open this page there to make or send a preview, or to run "
                              "a script.",
            "not_approved": "Only an approved script, in its current version, can be tested or run.",
            "interrupted": "The tool was stopped during the work.",
            "unexpected": "Unexpected error in the tool",
            "index_missing": "The API index is not built yet. Open the Configuration page.",
            "checker_changed": "The checker now refuses this script. Change the request to write a "
                               "new one.",
            "timed_out": "Resolve did not answer in time.",
            "no_project": "No project is open in Resolve.",
        },
        "health_title": "To fix",
        "health_again": "Check again",
        "health_outdated": "Resolve or its documentation has changed. Rebuild the index on the "
                           "Configuration page.",
        "you_asked": "You asked",
        "preview_again": "Preview again",
        "on": "Affected items",
        "details": "Details",
        "said": "What the script says: NOT VERIFIED",
        "said_note": "These messages come from the script. They can be wrong.",
        "show_code": "Show code",
        "hide_code": "Hide code",
        "code_note": "Accepted by the checker. This does not prove that it does what was asked.",
        "match_question": "Does the preview match your request?",
        "match": {"yes": "Yes", "no": "No", "unsure": "Not sure"},
        "match_flag": {
            "no": "You can still send it. The TD will see that the preview does not match.",
            "unsure": "You can still send it. The TD will see that you are not sure.",
        },
        "comment": "Comment for the TD (optional)",
        "send": "Send to TD",
        "sending": "Checking the project…",
        "send_without": "Send to TD without a script",
        "answer_first": "Answer the question first.",
        "sent_title": "Sent to TD",
        "sent_script": "Sent on {time}, with the script and the preview below.",
        "sent_no_preview": "Sent on {time}, with the script below, WITHOUT a preview.",
        "sent_no_script": "Sent on {time}, without a script.",
        "sent_note": "The TD has not answered yet. The decision and the comment will be shown "
                     "here.",
        "your_answer": "Matches the request",
        "your_comment": "Comment",
        "lost": "The tool does not answer. Check that it is running in the Terminal.",
        "place_changed": "Resolve has changed since the preview. The preview was for project "
                         "\"{old_project}\", timeline \"{old_timeline}\". Now: project "
                         "\"{project}\", timeline \"{timeline}\". Preview again before sending.",
        "place_unknown": "The tool cannot confirm that the project is still the same. Nothing was "
                         "sent. {reason}",
        "none": "none",
        "bad_text": "Write a request of 1 to {limit} characters.",
        "bad_comment": "The comment is longer than {limit} characters.",
        "bad_state": "The request has changed in the meantime. Here is its current state.",
        "not_found": "Request not found.",
        "bad_request": "The server refused this request.",
        "not_signed": "This address can only be opened from postflow.",
        "back_to_postflow": "Back to postflow",
        "theme": "Light or dark page",
        "light": "Light",
        "dark": "Dark",
        "language": "Language",
        "session": "Your session has ended. Log in again.",
        "not_for_you": "Your role does not give access to this page.",
        "approved_title": "Approved scripts",
        "approved_note": "An approved script can be wrong for your project: always make a preview, "
                         "and compare it with what you want.",
        "approved_no_run": "This script cannot be run from here: only scripts that add to the "
                           "project, and change nothing else, can be.",
    },
}

for _texts in (TD_TEXT, PAGE_TEXT, REAL_PAGE_TEXT):
    for _language, _text in _texts.items():
        PAGE[_language].update(_text)
