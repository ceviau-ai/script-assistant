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
    # Get the last clip (by end frame, which is the last in the list)
    last_clip = clips[-1]
    start_frame = last_clip.GetStart()
    end_frame = last_clip.GetEnd()
    duration = last_clip.GetDuration()

    if DRY_RUN:
        print(f"Would delete the last clip '{last_clip.GetName()}' at frame {start_frame} to {end_frame} (duration: {duration})")
    else:
        if timeline.DeleteClips([last_clip], rippleDelete=False):
            print(f"Deleted the last clip '{last_clip.GetName()}' from video track 1")
        else:
            print(f"Failed to delete the last clip '{last_clip.GetName()}' from video track 1")
