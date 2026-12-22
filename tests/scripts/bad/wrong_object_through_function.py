# expect: wrong_object@10
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
def show(thing):
    print(thing.GetTrackCount("video"))
show(timeline)
show(project)
