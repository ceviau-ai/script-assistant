"""Make a subclip of every clip between the In and Out points of the open timeline.

The subclips go in a new bin named after the timeline. A clip that crosses In or Out is cut there.
The picture and sound of one source that are linked make one subclip, which covers both.
"""
import math
import re
import sys

DRY_RUN = True
with_file = ("video", "audio", "video + audio", "vidéo", "vidéo + audio")
exact = 0.000001  # so that 47.9999999 counts as 48


def rate_of(value):
    found = re.match(r"\s*\d+(\.\d+)?", str(value))
    return float(found.group(0)) if found else 0.0


project = resolve.GetCurrentProject()
if not project:
    sys.exit("No project is open")
timeline = project.GetCurrentTimeline()
if not timeline:
    sys.exit("No timeline is open")
storage = resolve.GetMediaStorage()
pool = project.GetMediaPool()
root = pool.GetRootFolder()
if not root:
    sys.exit("The first bin of the project was not found.")

# In and Out, in frames from the start of the timeline
marks = timeline.GetMarkInOut() or {}
ranges = []
for kind in ("video", "audio"):
    mark = marks.get(kind) or {}
    if mark.get("in") is not None and mark.get("out") is not None:
        ranges.append((mark["in"], mark["out"]))
if not ranges:
    sys.exit("This timeline has no In point or no Out point. Set both, then try again.")
if ranges[0] != ranges[-1]:
    sys.exit("The In and Out points of the picture and of the sound are different.")
first = timeline.GetStartFrame() + ranges[0][0]
after = timeline.GetStartFrame() + ranges[0][1] + 1  # the first frame that is not included
timeline_rate = rate_of(timeline.GetSettings().get("timelineFrameRate"))
if not timeline_rate:
    sys.exit("The frame rate of this timeline is not known.")

parts = {}  # what a person sees as one clip: (file, first source frame, last one) of each track
skipped = {}  # the same, with the reason
for kind in ("video", "audio"):
    for track in range(1, timeline.GetTrackCount(kind) + 1):
        for item in timeline.GetItemListInTrack(kind, track) or []:
            start, end = item.GetStart(), item.GetEnd()
            shape = item.GetType()
            if start >= after or end <= first or shape == "transition":
                continue
            clip = item.GetMediaPoolItem()
            linked = [other.GetUniqueId() for other in item.GetLinkedItems() or []]
            group = min(linked + [item.GetUniqueId()])
            if not clip or shape == "generator":
                skipped[("", group)] = f"{item.GetName()}: title, generator or effect"
                continue
            key = (clip.GetUniqueId(), group)
            path = clip.GetClipProperty("File Path")
            sort = str(clip.GetClipProperty("Type")).lower()
            status = str(clip.GetClipProperty("Online Status")).lower()
            speed = item.GetSpeed().get("Percentage", 100)
            if sort not in with_file:
                skipped[key] = f"{item.GetName()}: {sort or 'unknown type'}"
                continue
            if not path or "offline" in status or "hors ligne" in status:
                skipped[key] = f"{item.GetName()}: offline"
                continue
            if re.search(r"\[\d+-\d+\]", str(path)):
                skipped[key] = f"{item.GetName()}: image sequence"
                continue
            if speed is None or abs(speed - 100) > 0.001:
                skipped[key] = f"{item.GetName()}: speed change or freeze frame"
                continue
            # From timeline frames to source frames, rounded outward by one frame at most
            source_start, source_end = item.GetSourceStartFrame(), item.GetSourceEndFrame()
            ratio = (rate_of(clip.GetClipProperty("FPS")) or timeline_rate) / timeline_rate
            if source_end <= source_start \
                    or abs((end - start) * ratio - (source_end - source_start)) > 1.5:
                skipped[key] = f"{item.GetName()}: the source frames do not agree"
                continue
            head = math.floor(max(first - start, 0) * ratio + exact)
            last = source_end - 1
            if end > after:
                last = min(last, source_start + math.ceil((after - start) * ratio - exact) - 1)
            begin = int(source_start + head)
            last = int(max(last, begin))
            parts.setdefault(key, []).append((path, begin, last))

subclips = []
seen = set()
for key, ranges_used in parts.items():
    if key in skipped:
        continue
    path = ranges_used[0][0]
    begin = min([part[1] for part in ranges_used])
    last = max([part[2] for part in ranges_used])
    same = (str(path), begin, last)
    if same not in seen:  # the same part of the same file, used twice, makes one subclip
        seen.add(same)
        subclips.append((path, begin, last))

for reason in skipped.values():
    print(f"Skipped: {reason}")
if not subclips:
    sys.exit("There is no clip to make a subclip of between In and Out.")

names = [folder.GetName() for folder in root.GetSubFolderList() or []]
base = f"{timeline.GetName()} subclips"
name = base
number = 2
while name in names:
    name = f"{base} {number}"
    number += 1

print(f"{len(subclips)} subclips in the bin {name}")
if not DRY_RUN:
    new_bin = pool.AddSubFolder(root, name)
    if not new_bin:
        sys.exit("The bin could not be created.")
    if not pool.SetCurrentFolder(new_bin):
        sys.exit("The new bin could not be opened.")
    for path, begin, last in subclips:
        made = storage.AddItemListToMediaPool(
            [{"media": path, "startFrame": begin, "endFrame": last}])
        if not made:
            sys.exit("Resolve could not make a subclip.")
