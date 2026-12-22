# expect: argument_object@11
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
item = timeline.GetCurrentVideoItem()
if item and not DRY_RUN:
    media_pool.DeleteClips([item])
