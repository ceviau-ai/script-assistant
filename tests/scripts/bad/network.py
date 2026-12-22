# expect: network@9 network@11
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not project or not timeline:
    sys.exit("Nothing is open")
media_pool = project.GetMediaPool()
import urllib.request
if not DRY_RUN:
    resolve.InstallExtrasPackage("Name")
