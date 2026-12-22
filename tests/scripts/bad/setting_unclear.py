# expect: setting_unclear@9 setting_unclear@10 setting_unclear@11 setting_unclear@12 setting_unclear@13 setting_unclear@14 setting_unclear@15
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline or DRY_RUN:
    sys.exit("Nothing to do")
name = "timelineFrameRate"
project.SetSettings({name: "24"})
project.SetSettings({"perfCache" + "ClipsLocation": "footage"})
project.SetSettings(project.GetSettings())
project.SetSettings({"colorGalleryStillsNamingPattern": "a"})
project.SetSettings({"captureLocation": "footage"})
project.SetProjectSettingsPreset("Preset")
resolve.LoadUserPreferencesPreset("Preset")
