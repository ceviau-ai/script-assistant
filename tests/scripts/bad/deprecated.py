# expect: deprecated@9 deprecated@11 deprecated@12 deprecated@13
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
print(timeline.GetItemsInTrack("video", 1))
if not DRY_RUN:
    project.SetSetting("timelineFrameRate", "24")
    project.SetSetting("superScale", 3, 0.5, 0.5)
    timeline.SetSetting("superScale", 2, 0.5, 0.5)
