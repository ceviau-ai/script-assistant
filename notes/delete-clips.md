# Deleting clips from the timeline
Problem: Resolve ignores a value given by name, such as rippleDelete=False, without saying so. A deleted clip can no longer be used, not even to print its name.
Correct approach: give the values by position, and read the name before deleting. False leaves a gap, True closes it. Linked audio is not deleted with its video: delete it too only when the request asks for it.
Example:
    name = clip.GetName()
    if DRY_RUN:
        print(f"Would delete {name}")
    elif timeline.DeleteClips([clip], False):
        print(f"Deleted {name}")
