# expect: undetermined@10 undetermined@11 undetermined@14
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
def never_called(clip):
    print(clip.GetName())
print(mystery.GetName())
composition = timeline.GetCurrentVideoItem()
if composition:
    print(resolve.Fusion().GetCurrentComp())
