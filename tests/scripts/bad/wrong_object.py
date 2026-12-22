# expect: wrong_object@9 wrong_object@11
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
print(media_pool.GetClipList())
for item in timeline.GetItemListInTrack("video", 1) or []:
    print(item.GetClipProperty("FPS"))
