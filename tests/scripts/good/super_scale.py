"""The one accepted use of Project.SetSetting, named in SPEC.md."""
import sys

DRY_RUN = True

project = resolve.GetCurrentProject()
if not project:
    sys.exit("No project is open")
if DRY_RUN:
    print("Would set super scale to 2x Enhanced")
    sys.exit()
project.SetSetting("superScale", 2, 0.5, 0.5)
