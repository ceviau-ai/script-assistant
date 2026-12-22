"""Append every clip of the current bin to the timeline, with the current call form."""
import sys

DRY_RUN = True


def find_clips(folder):
    result = []
    for clip in folder.GetClipList() or []:
        if clip.GetClipProperty("Type").lower() != "timeline":
            result.append(clip)
    return sorted(result, key=lambda item: item.GetName())


def main():
    project = resolve.GetProjectManager().GetCurrentProject()
    if not project:
        sys.exit("No project is open")
    media_pool = project.GetMediaPool()
    folder = media_pool.GetCurrentFolder()
    timeline = project.GetCurrentTimeline()
    if not folder or not timeline:
        sys.exit("No bin or no timeline is open")
    infos = [{"mediaPoolItem": clip} for clip in find_clips(folder)]
    print("{} clips to append".format(len(infos)))
    if not DRY_RUN:
        media_pool.AppendToTimeline(infos)


if __name__ == "__main__":
    main()
