"""Mets le premier clip de la piste vidéo 1 de la timeline en bleu."""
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

clips = timeline.GetItemListInTrack("video", 1)
if not clips:
    if DRY_RUN:
        print("No clips found in video track 1")
    else:
        sys.exit("No clips found in video track 1")
else:
    first_clip = clips[0]
    clip_color = first_clip.GetClipColor()
    if clip_color == "Blue":
        if DRY_RUN:
            print(f"Clip '{first_clip.GetName()}' is already blue, no change.")
        else:
            print(f"Clip '{first_clip.GetName()}' is already blue, no change.")
    else:
        if DRY_RUN:
            print(f"Would set clip '{first_clip.GetName()}' to blue")
        else:
            if first_clip.SetClipColor("Blue"):
                print(f"Clip '{first_clip.GetName()}' set to blue")
            else:
                print(f"Failed to set clip '{first_clip.GetName()}' to blue")
