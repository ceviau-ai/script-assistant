"""Add a marker at the start of the current timeline."""
import sys

import DaVinciResolveScript as dvr_script

DRY_RUN = True

resolve = dvr_script.scriptapp("Resolve")
if not resolve:
    sys.exit("Resolve is not running")
project = resolve.GetProjectManager().GetCurrentProject()
if not project:
    sys.exit("No project is open")
timeline = project.GetCurrentTimeline()
if timeline is None:
    sys.exit("No timeline is open")

if DRY_RUN:
    print(f"Would add a marker to {timeline.GetName()}")
elif timeline.AddMarker(0, "Blue", "Start", "", 1):
    print("Marker added")
else:
    print("Resolve refused the marker")
