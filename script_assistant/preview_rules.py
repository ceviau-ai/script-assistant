"""What the preview may send to Resolve, and how it presents the rest.

The lists were reviewed one function at a time against the documentation of Resolve
21.2.1. A function that is not in READ_ONLY is never sent, whatever its name. A test fails
when the API index has a function that is in no list.
"""

# The only functions that a preview sends to Resolve.
READ_ONLY = {owner: frozenset(names.split()) for owner, names in {
    "Resolve":
        "GetProjectManager GetMediaStorage Fusion GetCurrentProject GetCurrentTimeline "
        "GetMediaPool GetGallery GetCurrentPage GetVersion GetVersionString GetProductName "
        "IsStudio GetExtrasPackages GetLayoutPresetList GetEffectsList GetBurnInPresetList "
        "GetKeyboardPresetList GetCurrentKeyboardPreset GetKeyframeMode GetFairlightPresets "
        "GetUserPreferencesPresetList",
    "ProjectManager":
        "GetCurrentProject GetProjectListInCurrentFolder GetFolderListInCurrentFolder "
        "GetProjectLastModifiedTime GetProjectAttributesInCurrentFolder GetCurrentFolder "
        "GetCurrentProjectLibrary GetProjectLibraryList",
    "Project":
        "GetMediaPool GetCurrentTimeline GetTimelineCount GetTimelineByIndex "
        "GetPhotoAlbumCount GetPhotoAlbumByIndex GetCurrentPhotoAlbum GetGallery GetName "
        "GetProjectSettingsPresetList GetRenderJobList GetRenderPresetList "
        "IsRenderingInProgress GetRenderJobRemoteWorkstation GetRemoteRenderingWorkstations "
        "GetRenderResolutions GetSettings GetRenderJobStatus GetQuickExportRenderPresets "
        "GetRenderWithQuickExportStatus GetPhotoQuickExportRenderPresets GetRenderFormats "
        "GetAudioRenderFormats GetRenderCodecs GetAudioRenderCodecs "
        "GetCurrentRenderFormatAndCodec GetTimelineFromUniqueId GetCurrentRenderMode "
        "GetUniqueId GetColorGroupsList GetTranscribeAudioStatus GetAnalyzeForSlateStatus "
        "GetSmartReframeStatus GetDetectSceneCutsStatus GetCreateSubtitlesFromAudioStatus",
    "MediaPool":
        "GetCurrentFolder GetRootFolder GetClipMatteList GetTimelineMatteList GetUniqueId "
        "GetSelectedClips",
    "MediaPoolItem":
        "GetName GetTimeline GetPhotoAlbum GetParentFolder GetMetadata GetThirdPartyMetadata "
        "GetMediaId GetMarkers GetMarkerByCustomData GetMarkerCustomData GetFlagList "
        "GetClipColor GetClipProperty GetUniqueId GetAudioMapping GetMarkInOut "
        "GetTranscription",
    "Timeline":
        "GetName GetIsEnabled GetStartFrame GetEndFrame GetTrackCount GetItemListInTrack "
        "GetItemsByUniqueIds GetSelectedClips GetCurrentTimecode GetCurrentVideoItem "
        "GetMarkers GetMarkerByCustomData GetMarkerCustomData GetCurrentClipThumbnailImage "
        "GetTrackSubType GetIsTrackEnabled GetIsTrackLocked GetNormalizeAudioModes "
        "GetTrackName GetSettings GetStartTimecode GetUniqueId GetNodeGraph GetMediaPoolItem "
        "GetMarkInOut GetVoiceIsolationState GetOutputBlanking",
    "TimelineItem":
        "GetType GetName GetStart GetEnd GetSourceStartFrame GetSourceEndFrame "
        "GetSourceStartTime GetSourceEndTime GetDuration GetLeftOffset GetRightOffset "
        "GetFusionCompCount GetFusionCompNameList GetFusionCompByIndex GetFusionCompByName "
        "GetEffects GetMediaPoolItem GetMarkers GetMarkerByCustomData GetMarkerCustomData "
        "GetProperties GetSpeed GetFlagList GetStereoConvergenceValues "
        "GetStereoLeftFloatingWindowParams GetStereoRightFloatingWindowParams GetClipColor "
        "GetVersionNameList GetCDL GetSelectedTakeIndex GetTakesCount GetTakeByIndex "
        "GetAutoColorEnabled GetClipEnabled GetCurrentVersion GetUniqueId GetNodeGraph "
        "GetColorGroup GetLinkedItems GetTrackTypeAndIndex GetPosition "
        "GetSourceAudioChannelMapping GetIsColorOutputCacheEnabled "
        "GetIsFusionOutputCacheEnabled GetVoiceIsolationState GetOutputBlanking "
        "GetUseTimelineForOutputBlanking GetFades",
    "ColorGroup":
        "GetName GetClipsInTimeline GetPhotosInPhotoAlbum GetPreClipNodeGraph "
        "GetPostClipNodeGraph",
    "Effect":
        "GetInfo GetIsEnabled GetFusionComp GetIndex",
    "Folder":
        "GetName GetParentFolder GetSubFolderList GetClipList GetIsFolderStale GetUniqueId",
    "Gallery":
        "GetAlbumName GetCurrentStillAlbum GetGalleryStillAlbums GetGalleryPowerGradeAlbums",
    "GalleryStillAlbum":
        "GetStills GetLabel",
    "Graph":
        "GetNumNodes GetLUT GetNodeCacheMode GetNodeLabel GetNodeColor GetToolsInNode "
        "GetNodeEnabled",
    "MediaStorage":
        "GetMountedVolumeList GetSubFolderList GetFileList GetCloneStatus",
    "PhotoAlbum":
        "GetName GetUniqueId GetPhotoList GetCurrentItem GetNodeGraph GetMediaPoolItem",
    "PhotoAlbumItem":
        "GetName GetUniqueId GetFusionCompCount GetFusionCompNameList GetFusionCompByIndex "
        "GetFusionCompByName GetMediaPoolItem GetFlagList GetClipColor GetAutoColorEnabled "
        "GetCurrentVersion GetVersionNameList GetCDL GetNodeGraph GetColorGroup GetRatings "
        "GetEffects GetProperties",
}.items()}

# Reviewed functions that change something. They are recorded, never sent. A function that
# is in neither list is also recorded, and shown as not reviewed.
CHANGES = frozenset((
    "AddClipMattesToMediaPool AddColorGroup AddEffect AddFlag AddFusionComp "
    "AddItemListToMediaPool AddMarker AddRenderJob AddSubFolder AddTake "
    "AddTimelineMattesToMediaPool AddToPhotoAlbum AddTrack AddTransition AddVersion "
    "AnalyzeAudioLevels AnalyzeDolbyVision AnalyzeForIntellisearch AnalyzeForSlate "
    "AppendToTimeline ApplyArriCdlLut ApplyAutoColor ApplyFairlightPresetToCurrentTimeline "
    "ApplyGradeFromDRX ArchiveProject AssignToColorGroup AutoAlignClips AutoSyncAudio "
    "ClearAudioClassification ClearAutoColor ClearClipColor ClearFlags ClearMarkInOut "
    "ClearTranscription CloseProject ConvertTimelineToStereo CopyAttributes CopyGrades "
    "CreateCloudProject CreateCompoundClip CreateEmptyPhotoAlbum CreateEmptyTimeline "
    "CreateFolder CreateFusionClip CreateGalleryPowerGradeAlbum CreateGalleryStillAlbum "
    "CreateMagicMask CreateMulticamClip CreatePhotoAlbumFromPhotos CreateProject "
    "CreateStereoClip CreateSubtitlesFromAudio CreateTimelineFromClips DecomposeInPlace "
    "DeleteAllRenderJobs DeleteBurnInPreset DeleteClipMattes DeleteClips DeleteColorGroup "
    "DeleteEffects DeleteFolder DeleteFolders DeleteFusionCompByName DeleteGaps "
    "DeleteKeyboardPreset DeleteLayoutPreset DeleteMarkerAtFrame DeleteMarkerByCustomData "
    "DeleteMarkersByColor DeletePhotoAlbums DeletePhotos DeleteProject "
    "DeleteProjectSettingsPreset DeleteRenderJob DeleteRenderPreset DeleteStills "
    "DeleteTakeByIndex DeleteTimelines DeleteTrack DeleteUserPreferencesPreset "
    "DeleteVersionByName DetectSceneCuts DisableBackgroundTasksForCurrentResolveSession "
    "DuplicateTimeline EncryptDCTL Export ExportBurnInPreset ExportCurrentFrameAsStill "
    "ExportFrame ExportFusionComp ExportKeyboardPreset ExportLUT ExportLayoutPreset "
    "ExportMetadata ExportProject ExportProjectSettingsPreset ExportRenderPreset ExportStills "
    "ExportThumbnails ExportUserPreferencesPreset FinalizeTake FlattenMulticam GenerateSpeech "
    "GotoParentFolder GotoRootFolder GrabAllStills GrabStill ImportBurnInPreset "
    "ImportCloudProject ImportFolderFromFile ImportFusionComp ImportIntoTimeline "
    "ImportKeyboardPreset ImportLayoutPreset ImportMedia ImportProject "
    "ImportProjectSettingsPreset ImportRenderPreset ImportStills ImportTimelineFromFile "
    "ImportUserPreferencesPreset InsertAudioToCurrentTrackAtPlayhead "
    "InsertFusionCompositionIntoTimeline InsertFusionGeneratorIntoTimeline "
    "InsertFusionTitleIntoTimeline InsertGeneratorIntoTimeline InsertOFXGeneratorIntoTimeline "
    "InsertTitleIntoTimeline InstallExtrasPackage LinkFullResolutionMedia LinkProxyMedia "
    "LoadBurnInPreset LoadCloudProject LoadFusionCompByName LoadKeyboardPreset "
    "LoadLayoutPreset LoadProject LoadRenderPreset LoadUserPreferencesPreset "
    "LoadVersionByName MonitorGrowingFile MoveClips MoveFolders MoveItems NormalizeAudioLevel "
    "OpenFolder OpenPage PerformAudioClassification PerformMulticamSmartSwitch Quit "
    "RefreshFolders RefreshLUTList RegenerateMagicMask RelinkClips RemoveFromColorGroup "
    "RemoveMotionBlur RenameFusionCompByName RenameVersionByName RenderPhotosWithQuickExport "
    "RenderWithQuickExport ReplaceClip ReplaceClipPreserveSubClip ResetAllGrades "
    "ResetAllNodeColors ResetIntellisearchAnalysis RestoreCloudProject RestoreProject "
    "RevealInStorage RippleDeleteSilence SaveAsNewRenderPreset "
    "SaveCurrentProjectSettingsAsNewPreset SaveLayoutPreset SaveProject "
    "SaveUserPreferencesPreset SelectTakeByIndex SetAlbumName SetAudioMapping "
    "SetAutoColorEnabled SetCDL SetClipColor SetClipEnabled SetClipProperty SetClipsLinked "
    "SetCloneToolSettings SetColorOutputCache SetCurrentFolder SetCurrentPhotoAlbum "
    "SetCurrentProjectLibrary SetCurrentRenderFormatAndCodec SetCurrentRenderMode "
    "SetCurrentStillAlbum SetCurrentTimecode SetCurrentTimeline SetEnd SetFades "
    "SetFusionOutputCache SetHighPriority SetIndex SetIsEnabled SetKeyframeMode SetLUT "
    "SetLabel SetLeftOffset SetMarkInOut SetMetadata SetName SetNodeCacheMode SetNodeColor "
    "SetNodeEnabled SetNodeLabel SetOutputBlanking SetPhotoRenderSettings SetPosition "
    "SetProjectSettingsPreset SetProperties SetQuickExportEnabledForRenderPreset SetRatings "
    "SetRenderJobRemoteWorkstation SetRenderSettings SetRightOffset SetSelectedClip "
    "SetSettings SetSourceAudioChannelMapping SetSpeed SetStart SetStartTimecode "
    "SetThirdPartyMetadata SetTrackEnable SetTrackLock SetTrackName SetTranscription "
    "SetUseTimelineForOutputBlanking SetVoiceIsolationState SmartReframe Stabilize "
    "StartCloneMedia StartRendering StopCloneMedia StopRendering TranscribeAudio "
    "UninstallExtrasPackage UnlinkClips UnlinkProxyMedia UpdateLayoutPreset "
    "UpdateMarkerCustomData UpdateProjectSettingsPreset UpdateRenderPreset UpdateSidecar "
    "ValidateDCTL").split())

# Changes that put something at a frame of the timeline
PLACES_AT = frozenset("AddMarker AppendToTimeline MoveItems SetPosition SetStart SetEnd".split())

# --- Highlighting ----------------------------------------------------------------

DELETE_PREFIXES = ("Delete", "Clear", "Remove", "Reset", "Unlink", "Uninstall", "RippleDelete")
# Removing the color label of a clip loses nothing that matters: it is like changing it.
HARMLESS = frozenset(("ClearClipColor",))
CUTS = frozenset("DetectSceneCuts SetStart SetEnd SetLeftOffset SetRightOffset".split())
# These can overwrite or replace something that is already there.
REPLACES = frozenset((
    "ReplaceClip ReplaceClipPreserveSubClip FinalizeTake FlattenMulticam DecomposeInPlace "
    "CreateStereoClip CreateCompoundClip CreateFusionClip MoveItems SetPosition CopyGrades "
    "CopyAttributes ApplyGradeFromDRX ApplyArriCdlLut ApplyAutoColor SetTranscription "
    "PerformMulticamSmartSwitch RelinkClips UpdateLayoutPreset UpdateProjectSettingsPreset "
    "UpdateRenderPreset").split())
STOPS = frozenset((
    "Quit CloseProject StopRendering StopCloneMedia "
    "DisableBackgroundTasksForCurrentResolveSession").split())
# Functions that disable or unlink when this argument is off: {name: its position}
SWITCHES = {
    "SetClipEnabled": 0, "SetIsEnabled": 0, "SetTrackEnable": 2, "SetNodeEnabled": 1,
    "SetAutoColorEnabled": 0, "SetQuickExportEnabledForRenderPreset": 1, "SetClipsLinked": 1,
}


def danger(name, args):
    """Why a change is highlighted: cut, delete, replace, disable, unreviewed, or ""."""
    if name not in CHANGES:
        return "unreviewed"
    if name in CUTS:
        return "cut"
    if name.startswith(DELETE_PREFIXES) and name not in HARMLESS:
        return "delete"
    if name in REPLACES:
        return "replace"
    if name in STOPS:
        return "disable"
    if name in SWITCHES:
        value = args[SWITCHES[name]] if len(args) > SWITCHES[name] else None
        if value is not True and not (type(value) in (int, float) and value):
            return "disable"  # also when the value is not known
    return ""


# --- Results of changes that were not made ---------------------------------------

# Functions that create something with a name: {name: position of the name}
NEW_NAME = {
    "AddSubFolder": 1, "CreateEmptyTimeline": 0, "CreateTimelineFromClips": 0,
    "DuplicateTimeline": 0, "AddColorGroup": 0, "CreateProject": 0, "LoadProject": 0,
    "CreateEmptyPhotoAlbum": 0, "CreatePhotoAlbumFromPhotos": 0,
}
# What is "current" is followed when the script chooses it: {change: what it sets}
SETS_CURRENT = {
    "SetCurrentTimeline": "timeline", "SetCurrentFolder": "bin",
    "SetCurrentPhotoAlbum": "photo album", "SetCurrentStillAlbum": "still album",
    "OpenPage": "page",
}
GETS_CURRENT = {
    "GetCurrentTimeline": "timeline", "GetCurrentPhotoAlbum": "photo album",
    "GetCurrentStillAlbum": "still album", "GetCurrentPage": "page",
}  # and MediaPool.GetCurrentFolder: ProjectManager has a function with the same name
# The documentation does not say if these also change what is current, so it is not known
# afterwards.
MAY_CHANGE_CURRENT = {
    "AddSubFolder": "bin", "DeleteFolders": "bin", "ImportFolderFromFile": "bin",
    "CreateEmptyTimeline": "timeline", "CreateTimelineFromClips": "timeline",
    "DuplicateTimeline": "timeline", "ImportTimelineFromFile": "timeline",
    "DeleteTimelines": "timeline", "CreateEmptyPhotoAlbum": "photo album",
    "CreatePhotoAlbumFromPhotos": "photo album", "DeletePhotoAlbums": "photo album",
    "CreateGalleryStillAlbum": "still album", "CreateGalleryPowerGradeAlbum": "still album",
}
# These act on what is current, without naming it.
USES_CURRENT = {
    "AppendToTimeline": "timeline", "InsertAudioToCurrentTrackAtPlayhead": "timeline",
    "ApplyFairlightPresetToCurrentTimeline": "timeline", "AddToPhotoAlbum": "photo album",
    "ImportMedia": "bin", "AddItemListToMediaPool": "bin", "AddTimelineMattesToMediaPool": "bin",
    "CreateEmptyTimeline": "bin", "CreateTimelineFromClips": "bin",
}
# After these, Resolve would be in another project, or none: nothing more can be read.
LEAVES_PROJECT = frozenset((
    "LoadProject CreateProject CloseProject ImportProject RestoreProject Quit "
    "SetCurrentProjectLibrary LoadCloudProject CreateCloudProject ImportCloudProject "
    "RestoreCloudProject").split())
# Answers that depend on the current timeline, so they are wrong after a switch
NEEDS_CURRENT_TIMELINE = frozenset((
    "GetCurrentVideoItem GetCurrentTimecode GetSelectedClips "
    "GetCurrentClipThumbnailImage").split())

# --- Reading back something that was not really changed ----------------------------

# (changes, reads that they affect, arguments that must match, only on the same object)
TOPICS = tuple((frozenset(c.split()), frozenset(r.split()), count, same) for c, r, count, same in (
    ("SetName SetClipProperty", "GetName", 0, True),
    ("AddMarker DeleteMarkersByColor DeleteMarkerAtFrame DeleteMarkerByCustomData "
     "UpdateMarkerCustomData", "GetMarkers GetMarkerByCustomData GetMarkerCustomData", 0, True),
    ("AddFlag ClearFlags SetClipProperty", "GetFlagList", 0, True),
    ("SetClipColor ClearClipColor SetClipProperty", "GetClipColor", 0, True),
    ("SetClipProperty SetName SetClipColor ClearClipColor AddFlag ClearFlags SetMetadata",
     "GetClipProperty", 0, True),
    ("SetClipEnabled SetIsEnabled", "GetClipEnabled GetIsEnabled", 0, True),
    ("SetTrackName", "GetTrackName", 2, True),
    ("SetTrackEnable", "GetIsTrackEnabled", 2, True),
    ("SetTrackLock", "GetIsTrackLocked", 2, True),
    ("SetSettings", "GetSettings GetStartFrame GetEndFrame GetStartTimecode GetRenderResolutions",
     0, False),
    ("SetProperties", "GetProperties", 0, True),
    ("SetMetadata SetThirdPartyMetadata SetClipProperty", "GetMetadata GetThirdPartyMetadata",
     0, True),
    ("SetMarkInOut ClearMarkInOut", "GetMarkInOut", 0, True),
    ("SetCDL", "GetCDL", 0, True),
    ("SetFades", "GetFades", 0, True),
    ("SetVoiceIsolationState", "GetVoiceIsolationState", 0, True),
    ("SetOutputBlanking SetUseTimelineForOutputBlanking",
     "GetOutputBlanking GetUseTimelineForOutputBlanking", 0, False),
    ("SetNodeLabel", "GetNodeLabel", 1, True),
    ("SetNodeColor ResetAllNodeColors", "GetNodeColor", 0, False),
    ("SetNodeEnabled", "GetNodeEnabled", 1, True),
    ("SetNodeCacheMode", "GetNodeCacheMode", 1, True),
    ("SetLUT", "GetLUT GetToolsInNode", 1, True),
    ("ResetAllGrades ApplyGradeFromDRX ApplyArriCdlLut CopyGrades ApplyAutoColor ClearAutoColor "
     "SetAutoColorEnabled AddVersion LoadVersionByName DeleteVersionByName RenameVersionByName",
     "GetNumNodes GetLUT GetNodeLabel GetNodeColor GetToolsInNode GetNodeEnabled "
     "GetNodeCacheMode GetCDL GetAutoColorEnabled GetVersionNameList GetCurrentVersion", 0, False),
    ("AddColorGroup DeleteColorGroup AssignToColorGroup RemoveFromColorGroup",
     "GetColorGroup GetColorGroupsList GetClipsInTimeline GetPhotosInPhotoAlbum", 0, False),
    ("TranscribeAudio ClearTranscription SetTranscription",
     "GetTranscription GetTranscribeAudioStatus", 0, False),
    ("AnalyzeForSlate", "GetMarkers GetAnalyzeForSlateStatus", 0, False),
    ("SetClipsLinked", "GetLinkedItems", 0, False),
    ("SetCurrentTimecode",
     "GetCurrentTimecode GetCurrentVideoItem GetCurrentClipThumbnailImage", 0, True),
    ("SetCurrentTimeline SetCurrentFolder SetCurrentPhotoAlbum SetCurrentStillAlbum OpenPage", "",
     0, True),  # followed, see SETS_CURRENT
    ("SetSelectedClip", "GetSelectedClips", 0, False),
    ("SaveProject RevealInStorage RefreshLUTList", "", 0, True),
))
SIMPLE_CHANGES = frozenset().union(*(changes for changes, *_ in TOPICS))
# Any other change may affect every read on the same object, except these:
STABLE = frozenset((
    "GetName GetUniqueId GetMediaId GetType GetProjectManager GetMediaStorage GetMediaPool "
    "GetGallery GetRootFolder GetVersion GetVersionString GetProductName IsStudio "
    "GetClipColor GetFlagList GetTrackName").split())
# and these reads on any object, because it can add, remove or move things:
LISTS = frozenset((
    "GetTimelineCount GetTimelineByIndex GetPhotoAlbumCount GetPhotoAlbumByIndex "
    "GetColorGroupsList GetClipList GetSubFolderList GetSelectedClips GetTrackCount "
    "GetItemListInTrack GetCurrentVideoItem GetStart GetEnd GetDuration GetEndFrame "
    "GetPosition GetTrackTypeAndIndex GetLeftOffset GetRightOffset GetSourceStartFrame "
    "GetSourceEndFrame GetSourceStartTime GetSourceEndTime GetLinkedItems GetClipsInTimeline "
    "GetPhotosInPhotoAlbum GetPhotoList GetParentFolder GetMediaPoolItem GetTimeline "
    "GetItemsByUniqueIds GetTimelineMatteList GetClipMatteList GetIsTrackEnabled "
    "GetIsTrackLocked GetTrackSubType GetStills GetGalleryStillAlbums "
    "GetGalleryPowerGradeAlbums GetProjectListInCurrentFolder GetFolderListInCurrentFolder "
    "GetProjectAttributesInCurrentFolder GetCurrentFolder").split())
# Status of work that was not started: the script could wait for it forever.
JOB_STATUS = frozenset((
    "GetTranscribeAudioStatus GetAnalyzeForSlateStatus GetSmartReframeStatus "
    "GetDetectSceneCutsStatus GetCreateSubtitlesFromAudioStatus GetCloneStatus "
    "IsRenderingInProgress GetExtrasPackages").split())

# Reads that MediaPoolItem.SetClipProperty only affects through these properties
RENAMED_BY = {
    "GetName": ("Clip Name", "File Name"), "GetClipColor": ("Clip Color",),
    "GetFlagList": ("Flags",),
}


def stale_after(change, change_args, read, read_args, same_object):
    """True if a real run could have given this read another answer after that change.

    The arguments are only compared on the same object.
    """
    if change == "SetClipProperty" and read in RENAMED_BY:
        # A property name that is not known could be any of them.
        return same_object and change_args[0].get("value", RENAMED_BY[read][0]) in RENAMED_BY[read]
    for changes, reads, count, only_same in TOPICS:
        if change in changes and read in reads and (same_object or not only_same) and (
                change_args[:count] == read_args[:count]):
            return True
    if change in SIMPLE_CHANGES:
        return False
    if change.startswith("ReplaceClip") and read == "GetName":
        return same_object
    if read in LISTS or read in JOB_STATUS:
        return True
    return same_object and read not in STABLE
