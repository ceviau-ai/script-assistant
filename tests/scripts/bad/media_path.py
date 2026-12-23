# expect: media_path@10
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
storage = resolve.GetMediaStorage()
if not project or not timeline:
    sys.exit("Nothing is open")
if not DRY_RUN:
    storage.AddItemListToMediaPool([{"media": "/Volumes/Footage/A_001.mov"}])
