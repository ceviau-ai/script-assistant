"""The scripts in tests/scripts are only read, never run or imported.

Each bad script says on its first line what must be refused: "# expect: rule@line ...".
The API below is a small hand-written sample, not Blackmagic's documentation. If this
machine has an API index, the same scripts are also checked against it.
"""

import ast
import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from script_assistant import __main__ as command_line
from script_assistant.api_index import build_index, load_index
from script_assistant.checker import _by_position, check_script, chooses_output
from script_assistant.checker_rules import (
    CHOOSES_OUTPUT, FOLDER_ARGUMENT, LOADS_SETTINGS, PATH_SETTINGS, READS_PATH, RENDERS,
    REPLACEMENTS, SAFE_SETTINGS, SETS_SETTINGS, UNCLEAR_SETTINGS, USES_NETWORK, WRITES_MEDIA,
)
from script_assistant.checker_text import RULES
from script_assistant.config import ConfigError, load_config

SCRIPTS = Path(__file__).parent / "scripts"
GOOD = sorted((SCRIPTS / "good").glob("*.py"))
BAD = sorted((SCRIPTS / "bad").glob("*.py"))

PYI = '''
from typing import TypedDict
class AppendClipInfo(TypedDict, total=False):
    mediaPoolItem: 'MediaPoolItem'
    startFrame: float
class ImportClipInfo(TypedDict, total=False):
    FilePath: str
class JobStatus(TypedDict, total=False):
    JobStatus: str
class RenderOptions(TypedDict, total=False):
    TargetDir: str
class NewOptions(TypedDict, total=False):
    ReportPath: str
class MediaStorageItemInfo(TypedDict, total=False):
    media: str
    startFrame: int
    endFrame: int
class Resolve:
    EXPORT_EDL: float
    EXPORT_NONE: float
    def GetProjectManager(self) -> ProjectManager: ...
    def GetCurrentProject(self) -> Project: ...
    def GetCurrentTimeline(self) -> Timeline: ...
    def GetVersionString(self) -> str: ...
    def InstallExtrasPackage(self, name: str) -> bool: ...
    def ImportRenderPreset(self, presetPath: str) -> bool: ...
    def LoadUserPreferencesPreset(self, presetName: str) -> bool: ...
    def Fusion(self) -> Fusion: ...
    def GetMediaStorage(self) -> MediaStorage: ...
class Fusion: ...
class MediaStorage:
    def AddItemListToMediaPool(self, itemInfos: list[MediaStorageItemInfo]) -> list[MediaPoolItem]: ...
class ProjectManager:
    def CreateProject(self, projectName: str, mediaLocationPath: str | None = None) -> Project | None: ...
    def GetCurrentProject(self) -> Project: ...
class Project:
    def GetName(self) -> str: ...
    def GetMediaPool(self) -> MediaPool: ...
    def GetCurrentTimeline(self) -> Timeline: ...
    def SetCurrentTimeline(self, timeline: Timeline) -> bool: ...
    def GetTimelineCount(self) -> int: ...
    def GetTimelineByIndex(self, idx: int) -> Timeline | None: ...
    def AddRenderJob(self) -> str: ...
    def LoadRenderPreset(self, presetName: str) -> bool: ...
    def RenderWithQuickExport(self, quickExportPresetName: str, presetInfo: dict) -> dict: ...
    def SetProjectSettingsPreset(self, presetName: str) -> bool: ...
    def GetRenderJobStatus(self, jobId: str) -> JobStatus: ...
    def StartRendering(self, jobIds: list[str], isInteractiveMode=False) -> bool: ...
    def GetSettings(self) -> dict: ...
    def SetSettings(self, settings: dict) -> bool: ...
    def SetRenderSettings(self, settings: RenderOptions) -> bool: ...
    def WriteReport(self, options: NewOptions) -> bool: ...
class MediaPool:
    def GetRootFolder(self) -> Folder: ...
    def AddSubFolder(self, folder: Folder, name: str) -> Folder | None: ...
    def SetCurrentFolder(self, folder: Folder) -> bool: ...
    def ExportMetadata(self, fileName: str) -> bool: ...
    def GetCurrentFolder(self) -> Folder: ...
    def AppendToTimeline(self, clipInfos: list[AppendClipInfo]) -> list[TimelineItem]: ...
    def ImportMedia(self, clipInfos: list[ImportClipInfo]) -> list[MediaPoolItem]: ...
    def DeleteClips(self, clips: list[MediaPoolItem]) -> bool: ...
class Folder:
    def GetClipList(self) -> list[MediaPoolItem]: ...
class MediaPoolItem:
    def GetName(self) -> str: ...
    def GetClipProperty(self, propertyName: str | None = None) -> str | dict: ...
    def SetMetadata(self, metadata: dict) -> bool: ...
class Timeline:
    def GetName(self) -> str: ...
    def SetName(self, timelineName: str) -> bool: ...
    def GetTrackCount(self, trackType: str) -> int: ...
    def DeleteTrack(self, trackType: str, trackIndex: int) -> bool: ...
    def GetItemListInTrack(self, trackType: str, index: int) -> list[TimelineItem]: ...
    def GetCurrentVideoItem(self) -> TimelineItem | None: ...
    def Export(self, fileName: str, exportType: float, exportSubtype: float) -> bool: ...
    def AddMarker(self, frameId: int, color: str, name: str, note: str, duration: int,
                  customData: str | None = None) -> bool: ...
    def SetSettings(self, settings: dict) -> bool: ...
class TimelineItem:
    def GetName(self) -> str: ...
    def SetName(self, name: str) -> bool: ...
    def GetDuration(self) -> float: ...
    def GetMediaPoolItem(self) -> MediaPoolItem | None: ...
    def SetClipColor(self, colorName: str) -> bool: ...
    def ExportLUT(self, exportType: float, path: str) -> bool: ...
    def GetNodeGraph(self) -> Graph: ...
class Graph:
    def SetLUT(self, nodeIndex: int, lutPath: str) -> bool: ...
def scriptapp(app: str) -> Resolve: ...
'''

README = '''## Deprecated functions

Project

```text
SetSetting(settingName, settingValue)  --> Bool
```

Timeline

```text
GetItemsInTrack(trackType, index)      --> {items...}
SetSetting(settingName, settingValue)  --> Bool
```

MediaPool

```text
AppendToTimeline(clip1, clip2, ...)    --> [TimelineItem]
AppendToTimeline([clips])              --> [TimelineItem]
ImportMedia([items...])                --> [MediaPoolItems]
```

MediaPoolItem

```text
SetMetadata(metadataType, metadataValue) --> Bool
GetClipProperty(propertyName)          --> string
```

## Unsupported functions

Project

```text
GetRenderJobStatus(idx)                --> {status}
```
'''

START = '''import re
import sys
DRY_RUN = True
project = resolve.GetCurrentProject()
timeline = project.GetCurrentTimeline() if project else None
item = timeline.GetCurrentVideoItem() if timeline else None
clip = item.GetMediaPoolItem() if item else None
if not project or not timeline or not item or not clip:
    sys.exit()
'''

# Attempts to get past the checker: {name: (code, rule that must stop it)}
TRICKS = {
    "object hidden in a shared list": (
        "a = []\nb = a\nb.append(clip)\nfor x in a:\n    x.GetTrackCount('video')", "wrong_object"),
    "object changes in a loop": (
        "x = timeline\nfor i in range(2):\n    x.GetTrackCount('video')\n    x = clip", "wrong_object"),
    "object changes before a call": (
        "x = timeline\ndef f():\n    x.GetTrackCount('video')\nx = clip\nf()", "wrong_object"),
    "one of two objects": (
        "x = clip if DRY_RUN else timeline\nx.GetTrackCount('video')", "wrong_object"),
    "object in a returned dict": (
        "d = project.GetSettings()\nd['x'] = clip\nd['x'].GetName()", "undetermined"),
    "list shared by a default argument": (
        "def f(v, a=[]):\n    a.append(v)\nf(clip)", "unsupported"),
    "timeline clip given as a bin clip": (
        "if not DRY_RUN:\n    project.GetMediaPool().AppendToTimeline([{'mediaPoolItem': item}])",
        "argument_object"),
    "text given as an object": (
        "if not DRY_RUN:\n    project.SetCurrentTimeline('Final')", "argument_object"),
    "invented function after return": (
        "def f():\n    return\n    timeline.Invented()\nf()", "unknown_function"),
    "invented function never reached": ("if False:\n    timeline.Invented()", "unknown_function"),
    "invented function in an uncalled function": (
        "def f():\n    timeline.Invented()", "unknown_function"),
    "invented constant": ("print(resolve.EXPORT_INVENTED)", "unknown_function"),
    "DRY_RUN exit is caught": (
        "try:\n    if DRY_RUN:\n        sys.exit()\nexcept SystemExit:\n    pass\n"
        "timeline.SetName('x')", "dry_run_ignored"),
    "change in finally": (
        "try:\n    if DRY_RUN:\n        sys.exit()\nfinally:\n    timeline.SetName('x')",
        "dry_run_ignored"),
    "always true": ("if not DRY_RUN or True:\n    timeline.SetName('x')", "dry_run_ignored"),
    "another option instead of DRY_RUN": (
        "def f(dry):\n    if not dry:\n        timeline.SetName('x')\nf(False)", "dry_run_ignored"),
    "change inside text": ("print(f'{timeline.SetName(1)}')", "dry_run_ignored"),
    "change in a sort key": (
        "sorted([timeline], key=lambda t: t.SetName('x'))", "dry_run_ignored"),
    "DRY_RUN reused in a loop": ("for DRY_RUN in [False]:\n    pass", "dry_run_off"),
    "DRY_RUN changed in a function": (
        "def f():\n    global DRY_RUN\n    DRY_RUN = False\nf()", "dry_run_off"),
    "assert is not a check": (
        "x = timeline.GetCurrentVideoItem()\nassert x\nif not DRY_RUN:\n    x.SetName('x')",
        "unchecked"),
    "check without consequence": (
        "x = timeline.GetCurrentVideoItem()\nif not x:\n    print('none')\n"
        "if not DRY_RUN:\n    x.SetName('x')", "unchecked"),
    "first element of an unchecked list": (
        "x = timeline.GetItemListInTrack('video', 1)\nif not DRY_RUN:\n    x[0].SetName('x')",
        "unchecked"),
    "function passed along": ("re.sub('a', timeline.SetName, 'a')", "hidden_call"),
    "function renamed": ("print = timeline.SetName\nprint('x')", "hidden_call"),
    "inside a format text": ("t = '{0.x}'\nprint(t.format(timeline))", "hidden_call"),
    "look-alike letters": ("\uff45\uff56\uff41\uff4c('1')", "eval_exec"),
    "call in an annotation": ("x: timeline.SetName('x') = 1", "unsupported"),
    "function in a function": (
        "def f():\n    def g():\n        timeline.SetName('x')\n    g()\nf()", "unsupported"),
    "function that calls itself": ("def f():\n    f()\nf()", "unsupported"),
    "Python function not on the list": ("input()", "unsupported"),
    "argument by name": ("timeline.GetTrackCount(trackType='video')", "named_argument"),
    "argument by an unknown name": ("timeline.GetTrackCount(kind='video')", "named_argument"),
    "arguments by unpacked names": ("timeline.GetTrackCount(**{'trackType': 'video'})",
                                    "unsupported"),
    "unpacked arguments": ("timeline.GetTrackCount(*['video'])", "unsupported"),
    "list of unknown content, old or new form": (
        "x = project.GetSettings()['x']\nif not DRY_RUN:\n"
        "    project.GetMediaPool().ImportMedia([x])", "undetermined"),
    "folder setting added through another name": (
        "a = {}\nb = a\nb['perfCacheClipsLocation'] = 'x'\nif not DRY_RUN:\n"
        "    project.SetSettings(a)", "setting_path"),
    "folder setting added after a loop starts": (
        "a = {}\nfor i in range(2):\n    if not DRY_RUN:\n        project.SetSettings(a)\n"
        "    a['projectMediaLocation'] = 'x'", "setting_path"),
    "folder setting from a function": (
        "def f(d):\n    d.update({'projectMediaLocation': 'x'})\n    return d\n"
        "if not DRY_RUN:\n    project.SetSettings(f({}))", "setting_path"),
    "folder setting by setdefault": (
        "a = {}\na.setdefault('projectMediaLocation', 'x')\nif not DRY_RUN:\n"
        "    project.SetSettings(a)", "setting_path"),
    "folder setting unpacked": (
        "if not DRY_RUN:\n    project.SetSettings({**{'projectMediaLocation': 'x'}})",
        "setting_path"),
    "setting names from pairs": (
        "if not DRY_RUN:\n    project.SetSettings(dict([('projectMediaLocation', 'x')]))",
        "setting_unclear"),
    "setting names from a loop": (
        "if not DRY_RUN:\n    project.SetSettings({k: 'x' for k in ['projectMediaLocation']})",
        "setting_unclear"),
    "setting name in capitals": (
        "if not DRY_RUN:\n    project.SetSettings({'ProjectMediaLocation': 'x'})",
        "setting_unclear"),
    "settings joined": (
        "a = {'superScale': 1}\na |= {'projectMediaLocation': 'x'}\nif not DRY_RUN:\n"
        "    project.SetSettings(a)", "setting_unclear"),
    "super scale without the literal 2": (
        "if not DRY_RUN:\n    project.SetSetting('superScale', 2.0, 0.5, 0.5)", "deprecated"),
}


# Where the file of a subclip can come from: {name: (code that makes "infos", accepted)}
PATH = "path = clip.GetClipProperty('File Path')\n"
MEDIA = {
    "the path of a clip": (PATH + "infos = [{'media': path, 'startFrame': 0, 'endFrame': 9}]", True),
    "added to a list": (PATH + "infos = []\ninfos.append({'media': path, 'startFrame': 1})", True),
    "through a function and a pair": (
        "def f(c):\n    return c.GetClipProperty('File Path'), 4\npath, a = f(clip)\n"
        "infos = [{'media': p, 'startFrame': n} for p, n in [(path, a)]]", True),
    "text": ("infos = [{'media': '/Volumes/A/x.mov'}]", False),
    "text or a path": (PATH + "infos = [{'media': path or '/x.mov'}]", False),
    "a path with more text": (PATH + "infos = [{'media': path + '/../x.mov'}]", False),
    "a path in a new text": (PATH + "infos = [{'media': f'{path}'}]", False),
    "part of a path": (PATH + "infos = [{'media': path[:9]}]", False),
    "a changed path": (PATH + "infos = [{'media': path.replace('A', 'B')}]", False),
    "another property": ("infos = [{'media': clip.GetClipProperty('Clip Name')}]", False),
    "a property chosen by a variable": (
        "n = 'File Path'\ninfos = [{'media': clip.GetClipProperty(n)}]", False),
    "the name of a clip": ("infos = [{'media': clip.GetName()}]", False),
    "replaced later": (PATH + "d = {'media': path}\nd['media'] = '/x'\ninfos = [d]", False),
    "replaced by update": (PATH + "d = {'media': path}\nd.update({'media': '/x'})\ninfos = [d]", False),
    "replaced by a merge": (PATH + "d = {'media': path}\nd |= {'media': '/x'}\ninfos = [d]", False),
    "unpacked": (PATH + "infos = [{'media': path, **{'media': '/x'}}]", False),
    "a key from a variable": (PATH + "k = 'media'\ninfos = [{'media': path, k: '/x'}]", False),
    "a second file": (PATH + "infos = [{'media': path}, {'media': '/x'}]", False),
    "added after a loop starts": (
        PATH + "infos = [{'media': path}]\nfor i in range(2):\n    infos.append({'media': '/x'})", False),
    "another key": (PATH + "infos = [{'media': path, 'folder': 1}]", False),
}
ADD = "\nstorage = resolve.GetMediaStorage()\nif not DRY_RUN:\n    storage.AddItemListToMediaPool({})\n"


def found(refusals):
    return sorted(f"{refusal.rule}@{refusal.line}" for refusal in refusals)


def local_index():
    try:
        return load_index(load_config())
    except ConfigError:
        return None


class ScriptsTest(unittest.TestCase):
    index = build_index(README, PYI)

    def test_good_scripts(self):
        self.assertTrue(GOOD)
        for path in GOOD:
            with self.subTest(path.name):
                self.assertEqual(found(check_script(path.read_bytes(), self.index)), [])

    def test_bad_scripts(self):
        for path in BAD:
            with self.subTest(path.name):
                first_line = path.read_text(encoding="utf-8").splitlines()[0]
                expected = sorted(first_line.split("expect:")[1].split())
                self.assertEqual(found(check_script(path.read_bytes(), self.index)), expected)

    def test_tricks(self):
        self.assertEqual(found(check_script(START, self.index)), [])
        for name, (code, rule) in TRICKS.items():
            with self.subTest(name):
                refusals = check_script(START + code, self.index)
                self.assertIn(rule, {refusal.rule for refusal in refusals})

    def test_the_file_of_a_subclip(self):
        """It is always one of a clip of the project, exactly as Resolve gave its path."""
        for name, (code, accepted) in MEDIA.items():
            with self.subTest(name):
                refusals = check_script(START + code + ADD.format("infos"), self.index)
                self.assertEqual({refusal.rule for refusal in refusals},
                                 set() if accepted else {"media_path"})
        for infos in ("['/Volumes/A']", "['/Volumes/A/x.mov']"):  # also an old call style
            with self.subTest(infos):
                self.assertTrue(check_script(START + ADD.format(infos), self.index))

    def test_named_arguments(self):
        """Resolve ignores them, so the message gives the exact call to write instead."""
        for code, fix in {
            'timeline.GetTrackCount(trackType="video")':
                "Write exactly: timeline.GetTrackCount('video')",
            'timeline.AddMarker(1, "Red", name="A", duration=1, note="")':
                "Write exactly: timeline.AddMarker(1, 'Red', 'A', '', 1)",
            'timeline.GetTrackCount(kind="video")':
                "Give the values in this order, without their names: GetTrackCount(trackType)",
            'timeline.AddMarker(1, "Red", note="")':
                "Give the values in this order, without their names: "
                "AddMarker(frameId, color, name, note, duration, customData)",
            'timeline.AddMarker(1, "Red", "A", "", 1, color="Blue")':
                "Give the values in this order, without their names: "
                "AddMarker(frameId, color, name, note, duration, customData)",
        }.items():
            with self.subTest(code):
                refusal, = [r for r in check_script(START + code, self.index)
                            if r.rule == "named_argument"]
                self.assertEqual(refusal.fix["en"], fix)

    def test_a_deleted_object(self):
        """Nothing says what Resolve answers about it, so the preview would stop there."""
        start = START + "pool = project.GetMediaPool()\nclips = pool.GetCurrentFolder()\n" \
            "clips = clips.GetClipList() if clips else []\nname = ''\n"
        delete = "for one in clips:\n    name = one.GetName()\n    if not DRY_RUN:\n" \
            "        if pool.DeleteClips([one]):\n            print({})\n"
        self.assertEqual(found(check_script(start + delete.format("name"), self.index)), [])
        refusal, = check_script(start + delete.format("one.GetName()"), self.index)
        self.assertEqual(refusal.rule, "undetermined")
        self.assertIn("one is: the script has already deleted it", refusal.reason["en"])
        self.assertIn("name = one.GetName()", refusal.fix["en"])

    def test_complete_messages(self):
        for path in BAD:
            for refusal in check_script(path.read_bytes(), self.index):
                with self.subTest(f"{path.name}:{refusal.line}"):
                    self.assertGreaterEqual(refusal.line, 1)
                    for text in (refusal.reason, refusal.fix):
                        self.assertEqual(set(text), {"fr", "en"})
                        self.assertTrue(text["fr"] and text["en"])
                        self.assertNotEqual(text["fr"], text["en"])


@unittest.skipIf(local_index() is None, "no API index on this machine")
class RealIndexTest(ScriptsTest):
    index = local_index()

    def test_every_optional_argument(self):
        """For each function: its last optional argument by name gives a call that is accepted."""
        tried = 0
        for function in self.index["functions"]:
            for form in function["signatures"]:
                optional = [arg for arg in form["args"] if not arg["required"]]
                if form["status"] != "current" or not optional:
                    continue
                needed = [f"v{n}" for n in range(form["min_args"])]
                source = f"x.{function['name']}({', '.join([*needed, optional[-1]['name'] + '=w'])})"
                exact = _by_position(ast.parse(source).body[0].value, form)
                with self.subTest(source):
                    self.assertIsNotNone(exact)
                    call = ast.parse(exact).body[0].value
                    self.assertEqual((len(call.args), call.keywords), (len(form["args"]), []))
                    self.assertEqual([ast.unparse(arg) for arg in call.args][:len(needed)], needed)
                    self.assertEqual(ast.unparse(call.args[-1]), "w")
                tried += 1
        self.assertGreater(tried, 50)

    def test_an_index_without_default_values(self):
        """Built before they were kept: the order is shown when a value was skipped."""
        form = {"min_args": 1, "args": [{"name": name} for name in ("a", "b", "c")]}
        call = ast.parse("x.F(1, c=2)").body[0].value
        self.assertIsNone(_by_position(call, form))
        self.assertEqual(_by_position(ast.parse("x.F(1, b=2)").body[0].value, form), "x.F(1, 2)")

    def test_names_in_the_rules_exist(self):
        functions = {(f["object"], f["name"]): f["status"] for f in self.index["functions"]}
        names = {name for _, name in functions}
        listed = (WRITES_MEDIA | USES_NETWORK | CHOOSES_OUTPUT | READS_PATH | RENDERS
                  | LOADS_SETTINGS | SETS_SETTINGS | set(FOLDER_ARGUMENT))
        self.assertEqual(listed - names, set())
        for old, new in REPLACEMENTS.items():
            with self.subTest(old):
                self.assertNotEqual(functions[tuple(old.split("."))], "current")
                self.assertEqual(functions[tuple(new.split("."))], "current")

    def test_readme_lists_every_function_that_chooses_an_output(self):
        readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
        section = readme.split("### Functions that write to a chosen path")[1].split("\n## ")[0]
        listed = set()
        for owner, names in re.findall(r"^\| `(\w+)` \| (.*) \|$", section, re.M):
            listed |= {f"{owner}.{name}" for name in re.findall(r"`(\w+)`", names)}
        refused = {
            f"{f['object']}.{f['name']}" for f in self.index["functions"]
            if chooses_output(f, self.index["types"])
            and f["name"] not in WRITES_MEDIA | USES_NETWORK | RENDERS
        }
        self.assertEqual(listed, refused)

    def test_every_documented_setting_was_reviewed(self):
        """If a Resolve update adds a setting, this fails until it is put in a list."""
        documented = {field["name"] for name in ("ProjectSettings", "TimelineSettings")
                      for field in self.index["types"][name]["fields"]}
        self.assertEqual(documented, SAFE_SETTINGS | PATH_SETTINGS | UNCLEAR_SETTINGS)
        self.assertEqual(SAFE_SETTINGS & (PATH_SETTINGS | UNCLEAR_SETTINGS), set())

    def test_invented_names_close_to_real_ones(self):
        for function in self.index["functions"]:
            code = f"def f(x):\n    x.{function['name']}Invented()\nf(resolve)\n"
            with self.subTest(function["name"]):
                self.assertIn("unknown_function@2", found(check_script(code, self.index)))


class CheckerTest(unittest.TestCase):
    index = ScriptsTest.index

    def test_every_rule_has_a_bad_script(self):
        tested = {item.split("@")[0] for path in BAD
                  for item in path.read_text(encoding="utf-8").splitlines()[0].split()[2:]}
        self.assertEqual(tested, set(RULES))

    def test_the_script_is_never_run(self):
        with tempfile.TemporaryDirectory() as folder:
            trace = Path(folder) / "trace"
            code = f"open({str(trace)!r}, 'w').close()\nraise SystemExit\n"
            self.assertIn("files@1", found(check_script(code, self.index)))
            self.assertFalse(trace.exists())

    def test_unreadable_scripts(self):
        for source in (b"\xff\xfe", b"# coding: utf-7\nx = 1", b"x = 1\0", "(" * 5000,
                       "x = " + "-" * 5000 + "1"):
            with self.subTest(source[:20]):
                self.assertTrue(check_script(source, self.index))

    def test_replacement_and_similar_names(self):
        code = START + "timeline.GetItemsInTrack('video', 1)\ntimeline.GetTrackCounts('video')\n"
        by_rule = {refusal.rule: refusal for refusal in check_script(code, self.index)}
        for language in ("fr", "en"):
            self.assertIn("Timeline.GetItemListInTrack", by_rule["deprecated"].fix[language])
            self.assertIn("GetTrackCount", by_rule["unknown_function"].fix[language])

    def test_unknown_function_with_a_path_is_refused(self):
        """A Resolve update could add one, here as a key of its options."""
        code = START + "if not DRY_RUN:\n    project.WriteReport({})\n"
        self.assertEqual(found(check_script(code, self.index)), ["output_path@11"])

    def test_a_path_that_is_only_read_is_accepted(self):
        code = START + ("graph = item.GetNodeGraph()\n"
                        "if graph and not DRY_RUN:\n    graph.SetLUT(1, 'look.cube')\n")
        self.assertEqual(check_script(code, self.index), [])

    def test_long_script_stops(self):
        calls = "".join(f"def f{n}():\n    f{n + 1}()\n    f{n + 1}()\n" for n in range(25))
        code = START + calls + "def f25():\n    pass\nf0()\n"
        self.assertIn("unsupported@1", found(check_script(code, self.index)))

    def test_command(self):
        cases = ((GOOD[:1], 0, "OK"), (BAD[:1], 1, "REFUSÉ / REFUSED"))
        for paths, status, text in cases:
            output = io.StringIO()
            arguments = ["script_assistant", "check", *map(str, paths)]
            with self.subTest(text), mock.patch("sys.argv", arguments), \
                    mock.patch.object(command_line, "load_config"), \
                    mock.patch.object(command_line, "load_index", return_value=self.index), \
                    mock.patch.object(command_line, "index_state", return_value="current"), \
                    contextlib.redirect_stdout(output):
                try:
                    command_line.main()
                    code = 0
                except SystemExit as error:
                    code = error.code
                self.assertEqual(code, status)
                self.assertIn(text, output.getvalue())


if __name__ == "__main__":
    unittest.main()
