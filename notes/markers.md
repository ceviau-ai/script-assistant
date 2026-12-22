# Timeline markers: position and duration
Problem: a marker with a duration of 0, or placed at the wrong frame.
Correct approach: use a duration of at least 1. For Timeline.AddMarker, frame 0 is the start of the timeline. GetStart() on a clip includes the timeline's start timecode, so subtract timeline.GetStartFrame().
Example:
    frame = int(clip.GetStart() - timeline.GetStartFrame())
    timeline.AddMarker(frame, "Red", "Name", "", 1)
