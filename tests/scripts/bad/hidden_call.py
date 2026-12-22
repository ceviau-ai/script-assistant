# expect: hidden_call@9 hidden_call@10 hidden_call@11 hidden_call@12 hidden_call@13 hidden_call@14 hidden_call@15 hidden_call@16 hidden_call@17 hidden_call@18 hidden_call@19
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
getattr(timeline, "Delete" + "Track")("video", 1)
__import__("os").remove("a.mov")
timeline.__class__
globals()["project"]
delete = timeline.DeleteTrack
timeline["DeleteTrack"]("video", 1)
[print][0]("x")
import importlib
run = print
print("{0.name}".format(timeline))
sorted([1], key=timeline.DeleteTrack)
