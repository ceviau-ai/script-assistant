"""What scripts may use. These lists are the checker's policy: edit them here."""

DRY_RUN = "DRY_RUN"
RESOLVE_MODULE = "DaVinciResolveScript"

# Allowed imports, and the only names allowed from each. The Resolve module's own
# functions come from the API index.
MODULES = {
    RESOLVE_MODULE: set(),
    "math": set(
        "ceil floor trunc sqrt pow fabs fmod gcd log log2 log10 exp sin cos tan atan atan2 "
        "degrees radians hypot isclose isnan isfinite pi e tau inf".split()),
    "re": set(
        "compile search match fullmatch findall finditer split sub escape "
        "IGNORECASE I MULTILINE M DOTALL S".split()),
    "datetime": set("datetime date time timedelta timezone".split()),
    "time": set("time sleep strftime localtime gmtime monotonic perf_counter".split()),
    "sys": {"exit"},
}
CLASS_METHODS = {  # datetime.datetime.now()
    "datetime": set("now today strptime fromtimestamp combine fromisoformat".split()),
    "date": set("today fromtimestamp fromisoformat".split()),
}

# Other modules, to give a precise reason. Anything unlisted is refused as "import".
REFUSED_MODULES = {
    "files": "os shutil pathlib io tempfile glob fileinput zipfile tarfile sqlite3 shelve "
             "posix nt mmap logging codecs",
    "shell": "subprocess pty multiprocessing signal webbrowser runpy code",
    "network": "socket ssl urllib http ftplib smtplib poplib imaplib telnetlib xmlrpc "
               "socketserver asyncio requests httpx aiohttp paramiko",
    "hidden_call": "importlib builtins inspect ctypes operator functools types pickle marshal gc "
                   "pkgutil imp",
}
REFUSED_MODULES = {
    module: rule for rule, modules in REFUSED_MODULES.items() for module in modules.split()
}
REFUSED_BUILTINS = {
    "open": "files", "eval": "eval_exec", "exec": "eval_exec", "compile": "eval_exec",
    "breakpoint": "eval_exec",
}
REFUSED_BUILTINS.update(dict.fromkeys(
    "getattr setattr delattr hasattr globals locals vars dir type super object classmethod "
    "staticmethod property callable map filter memoryview".split(), "hidden_call"))

EXCEPTIONS = set(
    "BaseException Exception ArithmeticError AttributeError ImportError IndexError KeyError "
    "KeyboardInterrupt LookupError ModuleNotFoundError NameError RuntimeError StopIteration "
    "SystemExit TypeError ValueError ZeroDivisionError".split())

# Methods of ordinary Python values. None of them can reach Resolve or a file.
DATA_METHODS = set(
    # text
    "lower upper strip lstrip rstrip split rsplit splitlines join replace startswith endswith "
    "find rfind index rindex count isdigit isalpha isalnum isnumeric isdecimal isspace isupper "
    "islower title capitalize casefold swapcase zfill ljust rjust center partition rpartition "
    "removeprefix removesuffix "
    # lists, dicts, sets
    "append extend insert pop remove clear copy sort reverse get items keys values update "
    "setdefault add discard union intersection difference issubset issuperset "
    # re results, dates
    "group groups groupdict start end span search match fullmatch findall finditer sub "
    "strftime isoformat total_seconds date time timestamp weekday is_integer".split())
DATA_ATTRIBUTES = set(
    "year month day hour minute second microsecond days seconds microseconds "
    "tm_year tm_mon tm_mday tm_hour tm_min tm_sec pattern code args".split())

# --- Resolve API ---------------------------------------------------------------

# Functions that write media files themselves, on any object that has them
WRITES_MEDIA = {"StartCloneMedia", "UpdateSidecar", "RemoveMotionBlur", "GenerateSpeech"}
# Renders are prepared and started by hand in Resolve.
RENDERS = set(
    "LoadRenderPreset ImportRenderPreset AddRenderJob StartRendering RenderWithQuickExport "
    "RenderPhotosWithQuickExport".split())

# Functions that let the script choose where a file is written, so they could overwrite
# footage: every name that starts with "Export", and these. The render settings write
# nothing themselves, but choose the folder of a later render, and can make it replace
# existing files.
EXPORT_PREFIX = "Export"
CHOOSES_OUTPUT = {"ArchiveProject", "EncryptDCTL", "SetRenderSettings", "SetPhotoRenderSettings"}
# Any other function that takes a path is refused too, unless it was reviewed and only
# reads that path. This way, a function added by a Resolve update fails safe.
PATH_ARGUMENT = r"(?i)(path|paths|dir|dirs|filename|outputfolder)$"
READS_PATH = set(
    "ImportLayoutPreset ImportRenderPreset ImportBurnInPreset ImportKeyboardPreset "
    "ImportUserPreferencesPreset ImportProject ImportProjectSettingsPreset "
    "ImportTimelineFromFile ImportFolderFromFile ImportIntoTimeline ImportFusionComp "
    "ImportMedia ImportStills RestoreProject CreateProject "
    "InsertAudioToCurrentTrackAtPlayhead DeleteClipMattes RelinkClips "
    "LinkFullResolutionMedia LinkProxyMedia ReplaceClip ReplaceClipPreserveSubClip SetLUT "
    "ApplyGradeFromDRX RevealInStorage AddClipMattesToMediaPool "
    "AddTimelineMattesToMediaPool".split())

# Adds files to the Media Pool by their path. The path must be the "File Path" of a clip that is
# already in the project, never text of the script: see check_media() in checker.py, and
# FootagePath in preview_gate.py, which checks the real value.
ADDS_MEDIA = {"AddItemListToMediaPool"}
MEDIA_ITEM_KEYS = {"media", "startFrame", "endFrame"}

# Project and timeline settings. The name of each setting must be written in the script.
SETS_SETTINGS = {"SetSettings"}
PATH_SETTINGS = set(  # choose a folder
    "perfCacheClipsLocation colorGalleryStillsLocation projectMediaLocation "
    "cloudProjectMediaLocation".split())
UNCLEAR_SETTINGS = set(  # the documentation does not say if these can contain a folder
    "colorGalleryStillsNamingPattern colorGalleryStillsNamingCustomPattern".split())
# Reviewed: none of these is a path. A setting that is in no list is refused.
SAFE_SETTINGS = set(
    "timelineResolutionWidth timelineResolutionHeight timelinePixelAspectRatio "
    "timelineFrameRate timelineDropFrameTimecode timelineInterlaceProcessing "
    "timelinePlaybackFrameRate timelineOutputResMatchTimelineRes "
    "timelineOutputResolutionWidth timelineOutputResolutionHeight "
    "timelineOutputPixelAspectRatio timelineInputResMismatchBehavior "
    "timelineOutputResMismatchBehavior timelineFrameRateMismatchBehavior "
    "timelineInputResMismatchUseCustomPreset timelineInputResMismatchCustomPreset "
    "timelineOutputResMismatchUseCustomPreset timelineOutputResMismatchCustomPreset "
    "timelineSampleRate timelineSaveThumbsInProject imageRetimeInterpolation "
    "imageMotionEstimationMode imageMotionEstimationRange imageResizeMode "
    "imageDeinterlaceQuality imageEnableFieldProcessing perfOptimisedMediaOn "
    "perfProxyMediaMode perfRenderCacheMode perfOptimizedResolutionRatio "
    "perfAutoRenderCacheEnable perfAutoRenderCacheAfterTime perfAutoRenderCacheTransition "
    "perfAutoRenderCacheComposite perfAutoRenderCacheFuEffect perfOptimisedCodec "
    "perfProxyResolutionRatio perfRenderCacheCodec isAutoColorManage rcmPresetMode "
    "separateColorSpaceAndGamma colorScienceMode colorSpaceTimeline colorSpaceTimelineGamma "
    "colorSpaceInput colorSpaceInputGamma colorSpaceOutput colorSpaceOutputGamma "
    "colorSpaceOutputToneMapping inputDRT outputDRT useInverseDRT "
    "timelineWorkingLuminanceMode timelineWorkingLuminance inputDRTSatRolloffStart "
    "inputDRTSatRolloffLimit outputDRTSatRolloffStart outputDRTSatRolloffLimit "
    "colorSpaceOutputGamutMapping imageResizingGamma graphicsWhiteLevel useCATransform "
    "disableFusionToneMapping useColorSpaceAwareGradingTools colorAcesIDT "
    "colorAcesGamutCompressType colorAcesODT colorAcesNodeLUTProcessingSpace "
    "colorSpaceOutputToneLuminanceMax colorSpaceOutputGamutSaturationKnee "
    "colorSpaceOutputGamutSaturationMax colorKeyframeDynamicsStartProfile "
    "colorKeyframeDynamicsEndProfile colorLuminanceMixerDefaultZero colorUseLegacyLogGrades "
    "colorUseContrastSCurve colorUseStereoConvergenceForEffects "
    "colorUseLocalVersionsAsDefault colorUseBGRPixelOrderForDPX "
    "colorGalleryStillsNamingEnabled colorGalleryStillsNamingWithStillNumber "
    "colorVersion1Name colorVersion2Name colorVersion3Name colorVersion4Name "
    "colorVersion5Name colorVersion6Name colorVersion7Name colorVersion8Name "
    "colorVersion9Name colorVersion10Name hdrMasteringOn hdrMasteringLuminanceMax "
    "hdrDolbyControlsOn hdrDolbyVersion hdrDolbyAnalysisTuning hdrDolbyMasterDisplay "
    "hdr10PlusControlsOn audioOutputHasTimecode videoMonitorFormat videoMonitorUseStereoSDI "
    "videoMonitorUse444SDI videoMonitorSDIConfiguration videoDataLevels "
    "videoDataLevelsRetainSubblockAndSuperWhiteData videoMonitorBitDepth videoMonitorScaling "
    "videoMonitorUseHDROverHDMI videoMonitorUseMatrixOverrideFor422SDI "
    "videoMonitorMatrixOverrideFor422SDI videoDeckFormat videoDeckUseStereoSDI "
    "videoMonitorUseLevelA videoDeckUse444SDI videoDeckSDIConfiguration videoDeckBitDepth "
    "videoDeckUseAudoEdit videoDeckNonAutoEditFrames videoDeckPrerollSec "
    "videoDeckOutputSyncSource videoDeckAdd32Pulldown videoCaptureMode videoCaptureFormat "
    "videoCaptureCodec videoCaptureIngestHandles audioCaptureNumChannels videoPlayoutMode "
    "videoPlayoutShowSourceTimecode videoPlayoutShowLTC videoPlayoutLTCFramesOffset "
    "videoPlayoutAudioFramesOffset audioPlayoutNumChannels videoPlayoutBatchHeadDuration "
    "videoPlayoutBatchTailDuration limitBroadcastSafeOn limitBroadcastSafeLevels "
    "limitAudioMeterLUFS limitAudioMeterLoudnessScale limitAudioMeterAlignLevel "
    "limitAudioMeterHighLevel limitAudioMeterLowLevel limitAudioMeterDisplayMode "
    "limitSubtitleCPL limitSubtitleCaptionDurationSec superScale superScaleSharpness "
    "superScaleNoiseReduction superScaleSharpnessStrength superScaleNoiseReductionStrength "
    "transcriptionLanguage transcriptionExtendedLanguageSupport speakerDetection "
    "nodeStackLayers useCustomSettings acesVersion colorAcesMidGray use203NitsReference "
    "colorSpaceOutputGamutLimit hdrDolbyUseExternalCMU hdrVividControlsOn "
    "hdrVividMasterDisplay".split())
# Presets that change settings without naming them, folders included
LOADS_SETTINGS = set(
    "SetProjectSettingsPreset ImportProjectSettingsPreset LoadUserPreferencesPreset "
    "ImportUserPreferencesPreset".split())
# Functions with an optional argument that chooses a folder: {name: its position}
FOLDER_ARGUMENT = {"CreateProject": 2}

USES_NETWORK = set(
    "LoadCloudProject CreateCloudProject ImportCloudProject RestoreCloudProject "
    "InstallExtrasPackage".split())

# Everything else is treated as changing something, so new functions fail safe.
READ_PREFIXES = ("Get", "Is")
READ_FUNCTIONS = {"Fusion", "scriptapp"}

# Always there once the object they come from is there. Any other object that a
# function returns can be missing, whatever the documentation says.
ALWAYS_THERE = {"Resolve", "ProjectManager", "MediaStorage", "MediaPool", "Gallery", "Fusion"}
# Shortcuts on Resolve that depend on the current project
NEEDS_PROJECT = {"MediaPool", "Gallery"}

# Replacements of old functions, matched by name and purpose. The README does not list
# them. One is only shown if the index says that it exists and is current.
REPLACEMENTS = {
    "ProjectManager.GetProjectsInCurrentFolder": "ProjectManager.GetProjectListInCurrentFolder",
    "ProjectManager.GetFoldersInCurrentFolder": "ProjectManager.GetFolderListInCurrentFolder",
    "ProjectManager.GetCurrentDatabase": "ProjectManager.GetCurrentProjectLibrary",
    "ProjectManager.GetDatabaseList": "ProjectManager.GetProjectLibraryList",
    "ProjectManager.SetCurrentDatabase": "ProjectManager.SetCurrentProjectLibrary",
    "Project.GetPresets": "Project.GetProjectSettingsPresetList",
    "Project.GetPresetList": "Project.GetProjectSettingsPresetList",
    "Project.SetPreset": "Project.SetProjectSettingsPreset",
    "Project.GetRenderJobs": "Project.GetRenderJobList",
    "Project.GetRenderPresets": "Project.GetRenderPresetList",
    "Project.DeleteRenderJobByIndex": "Project.DeleteRenderJob",
    "Project.GetSetting": "Project.GetSettings",
    "Project.SetSetting": "Project.SetSettings",
    "Timeline.GetSetting": "Timeline.GetSettings",
    "Timeline.SetSetting": "Timeline.SetSettings",
    "Timeline.GetItemsInTrack": "Timeline.GetItemListInTrack",
    "MediaStorage.GetMountedVolumes": "MediaStorage.GetMountedVolumeList",
    "MediaStorage.GetSubFolders": "MediaStorage.GetSubFolderList",
    "MediaStorage.GetFiles": "MediaStorage.GetFileList",
    "MediaStorage.AddItemsToMediaPool": "MediaStorage.AddItemListToMediaPool",
    "Folder.GetClips": "Folder.GetClipList",
    "Folder.GetSubFolders": "Folder.GetSubFolderList",
    "MediaPoolItem.GetFlags": "MediaPoolItem.GetFlagList",
    "TimelineItem.GetFlags": "TimelineItem.GetFlagList",
    "TimelineItem.GetFusionCompNames": "TimelineItem.GetFusionCompNameList",
    "TimelineItem.GetVersionNames": "TimelineItem.GetVersionNameList",
    "TimelineItem.GetNumNodes": "Graph.GetNumNodes",
    "TimelineItem.SetLUT": "Graph.SetLUT",
    "TimelineItem.GetLUT": "Graph.GetLUT",
    "TimelineItem.GetNodeLabel": "Graph.GetNodeLabel",
    "TimelineItem.GetProperty": "TimelineItem.GetProperties",
    "TimelineItem.SetProperty": "TimelineItem.SetProperties",
}
