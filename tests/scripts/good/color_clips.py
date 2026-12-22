"""Colour long clips on every video track, using several helper functions."""
import re
import sys
from datetime import datetime

DRY_RUN = True
MINIMUM = 100


def stop(text):
    print(text)
    sys.exit(1)


def open_timeline():
    project = resolve.GetProjectManager().GetCurrentProject()
    if project is None:
        stop("No project is open")
    timeline = project.GetCurrentTimeline()
    if timeline is None:
        stop("No timeline is open")
    return project, timeline


def long_clips(timeline):
    found = {}
    for track in range(1, timeline.GetTrackCount("video") + 1):
        items = timeline.GetItemListInTrack("video", track)
        if not items:
            continue
        found[track] = [item for item in items if item.GetDuration() > MINIMUM]
    return found


def colour(items, dry_run):
    count = 0
    for number, item in enumerate(items, start=1):
        if re.match(r"title", item.GetName()):
            continue
        print(number, item.GetName())
        count += 1
        if dry_run:
            continue
        item.SetClipColor("Orange")
    return count


project, timeline = open_timeline()
total = 0
try:
    for track, items in long_clips(timeline).items():
        total += colour(items, DRY_RUN)
except Exception as error:
    print("Stopped:", error)
print(datetime.now().strftime("%H:%M"), project.GetName(), total)
