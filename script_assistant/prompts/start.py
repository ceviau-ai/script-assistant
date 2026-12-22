"""Describe here what the script does."""
import sys

import DaVinciResolveScript as dvr_script

DRY_RUN = True
VIDEO_TRACK = 1

resolve = dvr_script.scriptapp("Resolve")
if not resolve:
    sys.exit("Resolve is not running")
project = resolve.GetCurrentProject()
if not project:
    sys.exit("No project is open")
timeline = project.GetCurrentTimeline()
if not timeline:
    sys.exit("No timeline is open")

if DRY_RUN:
    print(f"Would change video track {VIDEO_TRACK}")
else:
    pass
