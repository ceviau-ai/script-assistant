# expect: output_path@12 output_path@13 output_path@14 output_path@17
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
item = timeline.GetCurrentVideoItem()
if not DRY_RUN:
    # Each of these could replace a camera file, whatever the export type is.
    timeline.Export("A001.mov", resolve.EXPORT_EDL, resolve.EXPORT_NONE)
    media_pool.ExportMetadata("A001.mov")
    project.SetRenderSettings({"TargetDir": "footage", "ReplaceExistingFilesInPlace": True})
    if item:
        name = "A001" + ".mov"
        item.ExportLUT(1, name)
