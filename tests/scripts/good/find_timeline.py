"""Find a timeline by name, and make it current."""
DRY_RUN = True
NAME = "Final"

project = resolve.GetCurrentProject()
if project:
    timelines = [project.GetTimelineByIndex(n + 1) for n in range(project.GetTimelineCount())]
    timeline = next((t for t in timelines if t and t.GetName() == NAME), None)
    if timeline and not DRY_RUN:
        project.SetCurrentTimeline(timeline)
    else:
        print("Timeline found:", timeline is not None)
