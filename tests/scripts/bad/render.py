# expect: render@8 render@9 render@10 render@11 render@12
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline or DRY_RUN:
    sys.exit("Nothing to do")
project.LoadRenderPreset("Preset")
resolve.ImportRenderPreset("preset.xml")
job = project.AddRenderJob()
project.StartRendering([job])
project.RenderWithQuickExport("Preset", {})
