"""Supprime le dernier clip de la piste vidéo 1 de la timeline."""
import sys

import DaVinciResolveScript as dvr_script

DRY_RUN = True

resolve = dvr_script.scriptapp("Resolve")
if not resolve:
    sys.exit("Resolve is not running")
project = resolve.GetCurrentProject()
if not project:
    sys.exit("No project is open")
timeline = project.GetCurrentTimeline()
if not timeline:
    sys.exit("No timeline is open")

video_track_count = timeline.GetTrackCount("video")
if video_track_count < 1:
    sys.exit("No video tracks in the timeline")

clips = timeline.GetItemListInTrack("video", 1)
if not clips:
    if DRY_RUN:
        print("No clips found in video track 1")
    else:
        print("No clips found in video track 1")
else:
    # Read the last clip before deletion
    last_clip = clips[-1]
    name = last_clip.GetName()
    start_frame = last_clip.GetStart()
    end_frame = last_clip.GetEnd()
    duration = last_clip.GetDuration()

    if DRY_RUN:
        print(f"Would delete the last clip '{name}' at frame {start_frame} to {end_frame} (duration: {duration})")
    else:
        if timeline.DeleteClips([last_clip], False):
            print(f"Deleted the last clip '{name}' from video track 1")
        else:
            print(f"Failed to delete the last clip '{name}' from video track 1")
