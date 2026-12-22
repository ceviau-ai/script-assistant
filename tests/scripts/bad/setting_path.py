# expect: setting_path@8 setting_path@11 setting_path@12 setting_path@13
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline or DRY_RUN:
    sys.exit("Nothing to do")
project.SetSettings({"timelineFrameRate": "24", "perfCacheClipsLocation": "footage"})
settings = {}
settings["colorGalleryStillsLocation"] = "footage"
project.SetSettings(settings)
timeline.SetSettings(dict(projectMediaLocation="footage"))
resolve.GetProjectManager().CreateProject("New", "footage")
