"""Change project and timeline settings that are not folders."""
import sys

DRY_RUN = True

project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("No timeline is open")
settings = {"timelineResolutionWidth": "1920"}
settings["timelineResolutionHeight"] = "1080"
settings.update({"superScale": 1})
print("Now:", project.GetSettings()["timelineResolutionWidth"])
if DRY_RUN:
    print("Would set", ", ".join(sorted(settings)))
else:
    project.SetSettings(settings)
    timeline.SetSettings({"useCustomSettings": "1", **settings})
