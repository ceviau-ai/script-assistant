# Timeline markers: position and duration
Problem: a marker with a duration of 0, or placed at the wrong frame.
Correct approach: use a duration of at least 1. For Timeline.AddMarker, frame 0 is the start of the timeline. GetStart() on a clip includes the timeline's start timecode, so subtract timeline.GetStartFrame().
Example:
    frame = int(clip.GetStart() - timeline.GetStartFrame())
    timeline.AddMarker(frame, "Red", "Name", "", 1)

# Marker at the playhead
Problem: a marker at frame 0 or at timeline.GetStartFrame() is not at the playhead.
Correct approach: read the playhead with timeline.GetCurrentTimecode(). Convert it and timeline.GetStartTimecode() to frames, then subtract the start. Copy the function to_frames below exactly, do not write another conversion. The frame rate is timelineFrameRate in timeline.GetSettings(), rounded (23.976 counts 24 frames). This is wrong for drop frame timecode, written with ";": stop the script in that case.
Example:
    def to_frames(timecode, rate):
        hours, minutes, seconds, frames = [int(part) for part in timecode.split(":")]
        return (hours * 3600 + minutes * 60 + seconds) * rate + frames

    playhead = timeline.GetCurrentTimecode()
    start = timeline.GetStartTimecode()
    if ";" in playhead or ";" in start:
        sys.exit("Drop frame timecode is not supported")
    rate = round(float(timeline.GetSettings()["timelineFrameRate"]))
    frame = to_frames(playhead, rate) - to_frames(start, rate)
    timeline.AddMarker(frame, "Yellow", "Name", "Note", 1)

# Marker at the end of the timeline
Problem: a marker at timeline.GetEndFrame() is far outside the timeline. GetEndFrame() includes the start timecode, and is the frame after the last image.
Correct approach: subtract timeline.GetStartFrame(), then 1, to be on the last image. An empty timeline has no last image: stop the script.
Example:
    frame = timeline.GetEndFrame() - timeline.GetStartFrame() - 1
    if frame < 0:
        sys.exit("The timeline is empty")
    timeline.AddMarker(frame, "Red", "Name", "", 1)
