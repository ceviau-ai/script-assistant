# expect: old_call_style@11 old_call_style@13 old_call_style@14 old_call_style@15
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
clips = media_pool.GetCurrentFolder().GetClipList()
if clips and not DRY_RUN:
    media_pool.AppendToTimeline(clips)
    for clip in clips:
        clip.SetMetadata("Scene", "1")
        media_pool.AppendToTimeline(clip, clip)
    media_pool.ImportMedia(["a.mov"])
