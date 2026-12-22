# expect: unchecked@6 unchecked@9
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline()
if not DRY_RUN:
    timeline.SetName("New")
clip = resolve.GetCurrentTimeline().GetCurrentVideoItem()
if not DRY_RUN:
    clip.SetName("New")
