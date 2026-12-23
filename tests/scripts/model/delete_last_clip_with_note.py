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

# Get the video tracks count
video_track_count = timeline.GetTrackCount("video")
if video_track_count < 1:
    sys.exit("No video tracks in the timeline")

# Get clips in video track 1
clips_in_track_1 = timeline.GetItemListInTrack("video", 1)
if not clips_in_track_1:
    print("No clips found in video track 1")
else:
    # Get the last clip (by order in the track)
    last_clip = clips_in_track_1[-1]
    name = last_clip.GetName()
    
    if DRY_RUN:
        print(f"Would delete the last clip '{name}' from video track 1")
    else:
        if timeline.DeleteClips([last_clip], False):
            print(f"Deleted the last clip '{name}' from video track 1")
        else:
            print(f"Failed to delete the last clip '{name}' from video track 1")
