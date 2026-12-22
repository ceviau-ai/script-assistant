# expect: argument_count@9 argument_count@11
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
print(timeline.GetTrackCount())
if not DRY_RUN:
    timeline.AddMarker(0, "Blue", "Name")
