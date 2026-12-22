# expect: files@9 files@10 files@11 render@13
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
import os
from pathlib import Path
open("list.txt", "w")
if not DRY_RUN:
    project.StartRendering(["1"])
