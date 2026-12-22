# expect: dry_run_ignored@9 dry_run_ignored@11 dry_run_ignored@14
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
timeline.SetName("New")
if DRY_RUN:
    timeline.SetName("Preview")
if DRY_RUN:
    print("Preview")
timeline.SetName("After")
