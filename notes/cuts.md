# "At every cut" means where each clip starts
Problem: scripts use DetectSceneCuts, which cuts the timeline.
Correct approach: a cut that already exists is the start of a clip on a track. Read the clips with GetItemListInTrack and use their start. Use DetectSceneCuts only when the request asks to find and cut scenes.
