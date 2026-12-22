# Track numbers start at 1
Problem: scripts count tracks from 0 and change the wrong track.
Correct approach: the first track is 1, so video track 2 is 2. Go through every track only when the request asks for all of them: then count from 1 to the number of tracks, included.
Example for one single track, here video track 2:
    if timeline.GetTrackCount("video") >= 2:
        clips = timeline.GetItemListInTrack("video", 2)
Example for every track, only if the request asks for all of them:
    for index in range(1, timeline.GetTrackCount("video") + 1):
        clips = timeline.GetItemListInTrack("video", index)
