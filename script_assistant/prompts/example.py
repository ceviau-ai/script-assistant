"""Add a blue flag to the clips of the current bin whose name contains "interview"."""
import sys

import DaVinciResolveScript as dvr_script

DRY_RUN = True
WORD = "interview"

resolve = dvr_script.scriptapp("Resolve")
if not resolve:
    sys.exit("Resolve is not running")
project = resolve.GetCurrentProject()
if not project:
    sys.exit("No project is open")
media_pool = project.GetMediaPool()
folder = media_pool.GetCurrentFolder()
if not folder:
    sys.exit("No bin is open")

count = 0
for clip in folder.GetClipList() or []:
    name = clip.GetName()
    if WORD not in name.lower():
        continue
    count += 1
    if DRY_RUN:
        print(f"Would add a blue flag to {name}")
    elif clip.AddFlag("Blue"):
        print(f"Flag added to {name}")
    else:
        print(f"Resolve refused the flag on {name}")
print(f"{count} clips found")
