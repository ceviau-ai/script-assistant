"""The style limits given to the model, in one place.

Each limit has a short script that breaks it. A test gives these scripts to the checker
and confirms that each one is refused, so the model is never told something that the
checker does not enforce. Lists come straight from the checker's own rules.
"""

from .checker_rules import MODULES, RESOLVE_MODULE

_START = '''import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
if not timeline:
    sys.exit("No timeline is open")
'''


def _allowed_modules():
    parts = []
    for module, names in MODULES.items():
        if module == RESOLVE_MODULE:
            parts.append(f"{module} (scriptapp only)")
        elif len(names) == 1:
            parts.append(f"{module} ({next(iter(names))} only)")
        else:
            parts.append(module)
    return ", ".join(parts)


# (what the model is told, a script that breaks it)
STYLE_LIMITS = (
    ("Write the line DRY_RUN = True exactly once, near the top, outside any function. "
     "Never change its value.",
     _START.replace("DRY_RUN = True", "DRY_RUN = False")),
    ("Put every Resolve call that changes something under \"if not DRY_RUN:\". "
     "When DRY_RUN is on, print what would change.",
     _START + 'timeline.SetName("A")\n'),
    ("Put each Resolve object in a variable and test it before using it: "
     "if not timeline: sys.exit(\"No timeline is open\"). An assert does not count.",
     'DRY_RUN = True\nproject = resolve.GetCurrentProject()\ntimeline = '
     'project.GetCurrentTimeline()\nassert timeline\nif not DRY_RUN:\n'
     '    timeline.SetName("A")\n'),
    (f"Import only these modules: {_allowed_modules()}.",
     _START + "import random\n"),
    ("Call only the Resolve functions listed in the request, on the object that has them, "
     "with the arguments shown. Never invent a function.",
     _START + "timeline.GetFirstClip()\n"),
    ("Give the arguments of Resolve functions by position, never by name.",
     _START + 'timeline.GetTrackCount(trackType="video")\n'),
    ("No classes.", _START + "class Tool:\n    pass\n"),
    ("No \"with\" blocks.", _START + "with timeline:\n    pass\n"),
    ("No \"global\".",
     _START + "count = 0\ndef add():\n    global count\n    count = 1\nadd()\n"),
    ("No function inside another function.",
     _START + "def outer():\n    def inner():\n        return 1\n    return inner()\nouter()\n"),
    ("No function that calls itself. Use a loop with a list of things left to do.",
     _START + "def again(n):\n    return again(n - 1)\nagain(3)\n"),
    ("No lambda, except as the key of sorted, sort, min or max.",
     _START + "double = lambda n: n * 2\nprint(double(2))\n"),
    ("A variable holds one type of object from start to end.",
     _START + "thing = timeline\nif timeline.GetTrackCount(\"video\") > 1:\n"
              "    thing = project\nprint(thing.GetTrackCount(\"video\"))\n"),
    ("Write the names of settings directly in a dict given to SetSettings.",
     _START + 'name = "timeline" + "FrameRate"\nif not DRY_RUN:\n'
              '    timeline.SetSettings({name: "24"})\n'),
    ("No getattr, hasattr, type, map, filter, eval or exec.",
     _START + 'getattr(timeline, "GetName")()\n'),
    ("No files, network, shell commands, exports or renders.",
     _START + 'open("list.txt", "w")\n'),
    ("No calls on Fusion compositions.",
     _START + "fusion = resolve.Fusion()\nfusion.GetCurrentComp()\n"),
)


def limits_text():
    return "\n".join(f"- {text}" for text, _ in STYLE_LIMITS)
