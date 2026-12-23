"""One plain sentence for each change of a preview, for people who do not read code.

A sentence is written from the recorded call and its real values, never from what the script
says. Nothing may be hidden: a value that the sentence does not use is added at its end, and a
function without a reviewed sentence says so.

In a template, {on} is what is changed, {0} the first value and {into} where it goes.
    {0}        a text in quotes, a number, an object, or a list of objects
    {0:raw}    a text without quotes: a color, a timecode
    {0:track}  uses this value and the next one: "video track 1"
    {0:pairs}  a dict: "Opacity = 50"
    {0:text}   a text in quotes, or "nothing" if it is empty
    {old}      the hidden data that a marker has now
In French, objects come with "le" or "la": templates avoid "de {on}" and "à {on}", which
would need "du" and "au", unless {on} is always a timeline.
"""

import string

TRACKS = {"fr": {"video": "vidéo", "audio": "audio", "subtitle": "de sous-titres"},
          "en": {"video": "video", "audio": "audio", "subtitle": "subtitle"}}

# {type: (one, several)}
NOUNS = {
    "fr": {
        "MediaPoolItem": ("le clip de bin {name}", "{count} clips de bin"),
        "TimelineItem": ("le clip de timeline {name}", "{count} clips de timeline"),
        "Timeline": ("la timeline {name}", "{count} timelines"),
        "Folder": ("le bin {name}", "{count} bins"),
        "Project": ("le projet {name}", "{count} projets"),
        "ColorGroup": ("le color group {name}", "{count} color groups"),
        "Graph": ("les nodes", "les nodes de {count} éléments"),
        "Effect": ("l'effet", "{count} effets"),
        "PhotoAlbum": ("l'album photo {name}", "{count} albums photo"),
        "PhotoAlbumItem": ("la photo {name}", "{count} photos"),
        "GalleryStillAlbum": ("l'album de stills", "{count} albums de stills"),
        "GalleryStill": ("le still", "{count} stills"),
    },
    "en": {
        "MediaPoolItem": ("the bin clip {name}", "{count} bin clips"),
        "TimelineItem": ("the timeline clip {name}", "{count} timeline clips"),
        "Timeline": ("the timeline {name}", "{count} timelines"),
        "Folder": ("the bin {name}", "{count} bins"),
        "Project": ("the project {name}", "{count} projects"),
        "ColorGroup": ("the color group {name}", "{count} color groups"),
        "Graph": ("the nodes", "the nodes of {count} items"),
        "Effect": ("the effect", "{count} effects"),
        "PhotoAlbum": ("the photo album {name}", "{count} photo albums"),
        "PhotoAlbumItem": ("the photo {name}", "{count} photos"),
        "GalleryStillAlbum": ("the still album", "{count} still albums"),
        "GalleryStill": ("the still", "{count} stills"),
    },
}

WORDS = {
    "fr": {
        "new": "(nouveau)", "of": "sur", "unknown": "une valeur inconnue",
        "unnamed": "sans nom", "nothing": "rien", "quote": "« {} »", "true": "oui",
        "false": "non", "also": "Autres valeurs : {values}",
        "current timeline": "la timeline courante", "current bin": "le bin courant",
        "current": "l'élément courant", "no marker": "(aucun marker à cette frame)",
        "other": "Fait un autre changement : {name}. L'outil n'a pas de phrase simple pour cette "
                 "fonction : lire les détails, ou demander au TD.",
    },
    "en": {
        "new": "(new)", "of": "on", "unknown": "an unknown value",
        "unnamed": "without a name", "nothing": "nothing", "quote": "\"{}\"", "true": "yes",
        "false": "no", "also": "Other values: {values}",
        "current timeline": "the current timeline", "current bin": "the current bin",
        "current": "the current item", "no marker": "(no marker at this frame)",
        "other": "Makes another change: {name}. The tool has no plain sentence for this function: "
                 "read the details, or ask the TD.",
    },
}

# {function, or object.function when the name has several meanings: (French, English)}
SENTENCES = {
    # Markers, flags, colors, names
    "AddMarker": ("Ajoute un marker {1:raw} nommé {2} sur {on}, à la frame {0}. Note : {3}. "
                  "Durée : {4} frame(s)",
                  "Adds a {1:raw} marker named {2} on {on}, at frame {0}. Note: {3}. "
                  "Length: {4} frame(s)"),
    "DeleteMarkersByColor": ("Supprime les markers de cette couleur sur {on} : {0:raw}",
                             "Deletes the markers of this color on {on}: {0:raw}"),
    "DeleteMarkerAtFrame": ("Supprime le marker à la frame {0} sur {on}",
                            "Deletes the marker at frame {0} on {on}"),
    "DeleteMarkerByCustomData": (
        "Supprime le premier marker qui a ces données cachées sur {on} : {0:text}",
        "Deletes the first marker with this hidden data on {on}: {0:text}"),
    "UpdateMarkerCustomData": (
        "Change les données cachées du marker à la frame {0} sur {on} : {old} → {1:text}",
        "Changes the hidden data of the marker at frame {0} on {on}: {old} → {1:text}"),
    "AddFlag": ("Ajoute un flag {0:raw} sur {on}", "Adds a {0:raw} flag on {on}"),
    "ClearFlags": ("Enlève les flags de cette couleur sur {on} : {0:raw}",
                   "Removes the flags of this color on {on}: {0:raw}"),
    "SetClipColor": ("Met la couleur {0:raw} sur {on}", "Sets the color {0:raw} on {on}"),
    "ClearClipColor": ("Enlève la couleur sur {on}", "Removes the color on {on}"),
    "SetName": ("Renomme {on} en {0}", "Renames {on} to {0}"),
    "SetClipProperty": ("Change la propriété {0} sur {on}. Nouvelle valeur : {1}",
                        "Changes the property {0} on {on}. New value: {1}"),
    "SetMetadata": ("Change des métadonnées sur {on} : {0:pairs}",
                    "Changes metadata on {on}: {0:pairs}"),
    "SetProperties": ("Change des propriétés sur {on} : {0:pairs}",
                      "Changes properties on {on}: {0:pairs}"),
    "SetSettings": ("Change des réglages sur {on} : {0:pairs}",
                    "Changes settings on {on}: {0:pairs}"),
    "SetMarkInOut": ("Place les points in et out sur {on} : in {0}, out {1}",
                     "Sets the in and out points on {on}: in {0}, out {1}"),
    "ClearMarkInOut": ("Enlève les points in et out sur {on}",
                       "Removes the in and out points on {on}"),
    # Timeline and tracks
    "AddTrack": ("Ajoute une piste dans {on}. Type : {0:kind}",
                 "Adds a track to {on}. Type: {0:kind}"),
    "DeleteTrack": ("Supprime la piste {0:track} dans {on}", "Deletes {0:track} in {on}"),
    "SetTrackName": ("Renomme la piste {0:track} en {2}, dans {on}",
                     "Renames {0:track} to {2}, in {on}"),
    "SetStartTimecode": ("Change le timecode de début sur {on} : {0:raw}",
                         "Changes the start timecode on {on}: {0:raw}"),
    "SetCurrentTimecode": ("Déplace le playhead dans {on}, à {0:raw}",
                           "Moves the playhead in {on}, to {0:raw}"),
    "SetCurrentTimeline": ("Ouvre {0}", "Opens {0}"),
    "DuplicateTimeline": ("Duplique {on}. Nom de la copie : {0}",
                          "Duplicates {on}. Name of the copy: {0}"),
    "DetectSceneCuts": ("Détecte les changements de plan et coupe les clips dans {on}",
                        "Detects scene changes and cuts the clips in {on}"),
    "DeleteGaps": ("Supprime les espaces vides dans {on}", "Deletes the gaps in {on}"),
    "Timeline.DeleteClips": ("Supprime {0} dans {on}", "Deletes {0} in {on}"),
    "CreateCompoundClip": ("Remplace {0} par un compound clip dans {on}",
                           "Replaces {0} with a compound clip in {on}"),
    "CreateFusionClip": ("Remplace {0} par un Fusion clip dans {on}",
                         "Replaces {0} with a Fusion clip in {on}"),
    "MoveItems": ("Déplace {0} dans {on}. Position : {1:pairs}",
                  "Moves {0} in {on}. Position: {1:pairs}"),
    "InsertGeneratorIntoTimeline": ("Insère le generator {0} dans {on}",
                                    "Inserts the generator {0} into {on}"),
    "InsertTitleIntoTimeline": ("Insère le titre {0} dans {on}", "Inserts the title {0} into {on}"),
    "InsertFusionTitleIntoTimeline": ("Insère le titre Fusion {0} dans {on}",
                                      "Inserts the Fusion title {0} into {on}"),
    "GrabStill": ("Prend un still dans {on}", "Grabs a still in {on}"),
    # Timeline clips
    "SetStart": ("Change le début sur {on} : frame {0}. Peut couper ce clip et écraser son voisin",
                 "Changes the start on {on}: frame {0}. Can trim this clip and overwrite its "
                 "neighbor"),
    "SetEnd": ("Change la fin sur {on} : frame {0}. Peut couper ce clip et écraser son voisin",
               "Changes the end on {on}: frame {0}. Can trim this clip and overwrite its neighbor"),
    "SetLeftOffset": (
        "Change le début sur {on}, pour garder {0} frame(s) de média avant. Peut couper ce clip et "
        "écraser son voisin",
        "Changes the start on {on}, to keep {0} frame(s) of media before it. Can trim this clip and "
        "overwrite its neighbor"),
    "SetRightOffset": (
        "Change la fin sur {on}, pour garder {0} frame(s) de média après. Peut couper ce clip et "
        "écraser son voisin",
        "Changes the end on {on}, to keep {0} frame(s) of media after it. Can trim this clip and "
        "overwrite its neighbor"),
    "SetPosition": ("Déplace {on}. Position : {0:pairs}", "Moves {on}. Position: {0:pairs}"),
    "SetSpeed": ("Change la vitesse sur {on} : {0:pairs}", "Changes the speed on {on}: {0:pairs}"),
    "SetFades": ("Change les fades sur {on} : {0:pairs}", "Changes the fades on {on}: {0:pairs}"),
    "AddTransition": ("Ajoute une transition sur {on} : {0:pairs}",
                      "Adds a transition on {on}: {0:pairs}"),
    "SetCDL": ("Change la CDL sur {on} : {0:pairs}", "Changes the CDL on {on}: {0:pairs}"),
    "CopyGrades": ("Copie le grade depuis {on} vers {0}, et remplace leur grade",
                   "Copies the grade from {on} to {0}, and replaces their grade"),
    "AddVersion": ("Ajoute la version de couleur {0} sur {on}",
                   "Adds the color version {0} on {on}"),
    "LoadVersionByName": ("Charge la version de couleur {0} sur {on}",
                          "Loads the color version {0} on {on}"),
    "DeleteVersionByName": ("Supprime la version de couleur {0} sur {on}",
                            "Deletes the color version {0} on {on}"),
    "Stabilize": ("Stabilise {on}", "Stabilizes {on}"),
    "SmartReframe": ("Applique Smart Reframe sur {on}", "Applies Smart Reframe on {on}"),
    "SetLUT": ("Met la LUT {1} sur {on}, node {0}", "Sets the LUT {1} on {on}, node {0}"),
    "SetNodeLabel": ("Change le nom du node {0} sur {on} : {1}",
                     "Changes the label of node {0} on {on}: {1}"),
    "SetNodeColor": ("Change la couleur du node {0} sur {on} : {1:raw}",
                     "Changes the color of node {0} on {on}: {1:raw}"),
    "ResetAllGrades": ("Efface tous les grades sur {on}", "Resets all the grades on {on}"),
    "AssignToColorGroup": ("Met {on} dans {0}", "Puts {on} in {0}"),
    "RemoveFromColorGroup": ("Enlève {on} de son color group", "Removes {on} from its color group"),
    # Media Pool
    "AddSubFolder": ("Crée le bin {1} dans {0}", "Creates the bin {1} in {0}"),
    "AddItemListToMediaPool": ("Ajoute des médias dans le bin ouvert",
                               "Adds media to the open bin"),
    "SetCurrentFolder": ("Ouvre {0}", "Opens {0}"),
    "DeleteFolders": ("Supprime {0}, avec leur contenu", "Deletes {0}, with their contents"),
    "MoveFolders": ("Déplace {0} vers {1}", "Moves {0} to {1}"),
    "MoveClips": ("Déplace {0} vers {1}", "Moves {0} to {1}"),
    "MediaPool.DeleteClips": ("Supprime {0} dans le Media Pool", "Deletes {0} from the Media Pool"),
    "DeleteTimelines": ("Supprime {0}", "Deletes {0}"),
    "CreateEmptyTimeline": ("Crée la timeline vide {0} dans {into}",
                            "Creates the empty timeline {0} in {into}"),
    "CreateTimelineFromClips": ("Crée la timeline {0} dans {into}, avec : {1}",
                                "Creates the timeline {0} in {into}, with: {1}"),
    "AppendToTimeline": ("Ajoute dans {into} : {0}", "Adds to {into}: {0}"),
    "ImportMedia": ("Importe dans {into} : {0}", "Imports into {into}: {0}"),
    "RelinkClips": ("Relie {0} aux fichiers de ce dossier : {1}",
                    "Relinks {0} to the files of this folder: {1}"),
    "UnlinkClips": ("Délie {0} de leurs fichiers", "Unlinks {0} from their files"),
    "SetSelectedClip": ("Sélectionne {0}", "Selects {0}"),
    "ReplaceClip": ("Remplace le média sur {on}. Nouveau fichier : {0}",
                    "Replaces the media of {on}. New file: {0}"),
    "TranscribeAudio": ("Transcrit l'audio sur {on}", "Transcribes the audio of {on}"),
    "ClearTranscription": ("Efface la transcription sur {on}",
                           "Clears the transcription of {on}"),
    # Project and program
    "AddColorGroup": ("Crée le color group {0}", "Creates the color group {0}"),
    "DeleteColorGroup": ("Supprime {0}", "Deletes {0}"),
    "OpenPage": ("Ouvre la page {0:raw}", "Opens the {0:raw} page"),
    "SaveProject": ("Enregistre le projet", "Saves the project"),
    "LoadProject": ("Ouvre un autre projet : {0}", "Opens another project: {0}"),
    "CreateProject": ("Crée et ouvre le projet {0}", "Creates and opens the project {0}"),
    "DeleteProject": ("Supprime le projet {0}", "Deletes the project {0}"),
    "CloseProject": ("Ferme {0}", "Closes {0}"),
    "Quit": ("Ferme DaVinci Resolve", "Quits DaVinci Resolve"),
}

# Functions that turn something on or off: {name: (position of the value, on, off)}
SWITCHES = {
    "SetClipEnabled": (0, ("Active {on}", "Enables {on}"), ("Désactive {on}", "Disables {on}")),
    "SetIsEnabled": (0, ("Active {on}", "Enables {on}"), ("Désactive {on}", "Disables {on}")),
    "SetTrackEnable": (2, ("Active la piste {0:track} dans {on}", "Enables {0:track} in {on}"),
                       ("Désactive la piste {0:track} dans {on}", "Disables {0:track} in {on}")),
    "SetTrackLock": (2, ("Verrouille la piste {0:track} dans {on}", "Locks {0:track} in {on}"),
                     ("Déverrouille la piste {0:track} dans {on}", "Unlocks {0:track} in {on}")),
    "SetNodeEnabled": (1, ("Active le node {0} sur {on}", "Enables node {0} on {on}"),
                       ("Désactive le node {0} sur {on}", "Disables node {0} on {on}")),
    "SetClipsLinked": (1, ("Lie {0} dans {on}", "Links {0} in {on}"),
                       ("Délie {0} dans {on}", "Unlinks {0} in {on}")),
}


def templates(owner, name, args):
    """((French, English), positions already said), or (None, ()) without a sentence."""
    if name in SWITCHES:
        position, on, off = SWITCHES[name]
        value = args[position].get("value") if len(args) > position else None
        if type(value) is not bool:  # it is not clear what Resolve would do
            return None, ()
        return on if value else off, (position,)
    return SENTENCES.get(f"{owner}.{name}") or SENTENCES.get(name), ()


def sentence(group, names, language):
    """group: the same call on one or several objects. names: those of the arguments."""
    first = group[0]
    words = WORDS[language]
    found, said = templates(first["owner"], first["name"], first["args"])
    if found is None:
        return words["other"].format(name=first["name"])
    writer = _Writer(group, language)
    try:
        text = writer.format(found[0 if language == "fr" else 1])
    except IndexError:  # fewer values than the documentation gives
        return words["other"].format(name=first["name"])
    others = [f"{names[position] if position < len(names) else position + 1} = "
              f"{writer.value(arg)}"
              for position, arg in enumerate(first["args"])
              if position not in writer.used and position not in said
              and arg.get("value", "") is not None]
    text = text[0].upper() + text[1:] + "."
    return text + (" " + words["also"].format(values=", ".join(others)) + "." if others else "")


class _Writer(string.Formatter):
    def __init__(self, group, language):
        self.group = group
        self.args = group[0]["args"]
        self.language = language
        self.words = WORDS[language]
        self.used = set()

    def get_field(self, field_name, args, kwargs):
        return field_name, field_name

    def format_field(self, field, kind):
        if field == "on":
            return self.objects([change["object"] for change in self.group])
        if field == "into":
            return self.into()
        if field == "old":
            return self.old()
        position = int(field)
        arg = self.args[position]
        self.used.add(position)
        if kind == "track":
            self.used.add(position + 1)
            place = f"{self.track(arg)} track" if self.language == "en" else self.track(arg)
            return f"{place} {self.value(self.args[position + 1])}"
        if kind == "kind":
            return self.track(arg)
        if kind == "text" and arg.get("value") == "":
            return self.words["nothing"]
        if kind == "raw" and isinstance(arg.get("value"), str) and arg["value"]:
            return arg["value"]
        if kind == "pairs" and "dict" in arg:
            return ", ".join(f"{key} = {self.value(item)}" for key, item in arg["dict"]) \
                or self.words["nothing"]
        return self.value(arg)

    def track(self, arg):
        value = arg.get("value")
        return TRACKS[self.language].get(value) or self.value(arg)

    def old(self):
        """The hidden data of the marker before the change."""
        hidden = self.group[0].get("hidden") or {"found": None}
        if not hidden["found"]:
            return self.words["unknown" if hidden["found"] is None else "no marker"]
        return self.words["quote"].format(hidden["old"]) if hidden["old"] else self.words["nothing"]

    def into(self):
        first = self.group[0]
        if first.get("into"):
            return self.objects([first["into"]])
        kind = "bin" if first["name"].startswith(("Import", "Create")) else "timeline"
        return self.words[f"current {kind}"]

    def value(self, arg):
        if "object" in arg:
            return self.objects([arg["object"]])
        if "unknown" in arg:
            return self.words["unknown"]
        if "list" in arg:
            items = arg["list"]
            if not items:
                return self.words["nothing"]
            if all("object" in item for item in items):
                return self.objects([item["object"] for item in items])
            return ", ".join(self.value(item) for item in items)
        if "dict" in arg:
            return "(" + ", ".join(f"{key} = {self.value(item)}"
                                   for key, item in arg["dict"]) + ")"
        value = arg["value"]
        if isinstance(value, bool):
            return self.words["true" if value else "false"]
        if value is None:
            return self.words["nothing"]
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return self.words["quote"].format(value) if isinstance(value, str) else str(value)

    def objects(self, labels):
        kinds = {label["type"] for label in labels}
        nouns = NOUNS[self.language].get(labels[0]["type"])
        if len(kinds) > 1 or nouns is None:
            return ", ".join(sorted(kinds))
        if len(labels) > 1:
            return nouns[1].format(count=len(labels))
        label = labels[0]
        name = label.get("name")
        text = nouns[0].replace("{name}", self.words["quote"].format(name) if name
                                else self.words["unnamed"])
        if label["new"]:
            text += f" {self.words['new']}"
        if "of" in label and label["of"]["type"] in NOUNS[self.language]:
            text += f" {self.words['of']} {self.objects([label['of']])}"
        return text


def listed_objects(group):
    """The labels behind a sentence that only counts them, or that names a clip."""
    labels = [change["object"] for change in group]
    labels = labels if len(labels) > 1 or labels[0]["type"] in (
        "MediaPoolItem", "TimelineItem") else []
    for arg in group[0]["args"]:
        labels = labels + _inside(arg)
    return labels


def _inside(arg):
    if "object" in arg:
        return [arg["object"]] if arg["object"]["type"] in ("MediaPoolItem", "TimelineItem") else []
    if "list" in arg:
        return [label for item in arg["list"] for label in (
            [item["object"]] if "object" in item else _inside(item))]
    if "dict" in arg:
        return [label for _, item in arg["dict"] for label in _inside(item)]
    return []
