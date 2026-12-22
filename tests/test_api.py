"""The sample documentation below is invented. Never paste Blackmagic's text here."""

import json
import plistlib
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from script_assistant.api_docs import DocsError, parse_pyi, parse_readme
from script_assistant.api_index import (
    INDEX_NAME, PYI_NAME, REPORT_NAME, build_index, create_index, find_disagreements,
    find_function, index_state, load_index, make_report,
)
from script_assistant.api_search import search
from script_assistant.config import Config

PYI = '''
from typing import TypedDict, Literal, TypeAlias
Shade = Literal['Warm', 'Cold']
Mode: TypeAlias = float
"""One of the modes."""
class SpinInfo(TypedDict, total=False):
    speed: int
    """Turns per minute."""
class Widget:
    """A widget."""
    MODE_FAST: Mode
    def Spin(self, speed: int, shade: Shade | None = None) -> bool:
        """Spins the widget."""
        ...
    def GetSpin(self) -> SpinInfo: ...
    def Halt(self): ...
    def AddBadge(self, badgeName: str) -> bool:
        """Puts a badge on the widget."""
        ...
class Shelf:
    def AddBadge(self, badgeName: str) -> bool: ...
    def SetName(self, name: str) -> bool: ...
    def Export(self, path: str) -> bool: ...
def connect(app: str) -> Widget: ...
'''

README = '''# Sample

## Speed information

Use `Widget.Spin(speed)` with care, and `Widget.Vanish()` never.
Call `Widget.Spin('fast', 1, 2, 3)` for more.

```python
Widget.Ignored() --> Bool
```

## Deprecated functions

Widget

```text
Spin(speed, shade, [a, b])   --> Bool        # Old form,
                                             # on two lines.
GetSpin()                    --> {info}      # Same kind of result.
Halt()                       --> Bool        # Return type differs.
GetOld(name=None)            --> [names...]  # Gone from the .pyi.
```

### Other forms

Widget and Shelf

```text
Stack(item1, item2, ...)     --> Bool
Shelf.Clear()                --> Bool
```

## Unsupported functions

Widget

```text
Break(index)                 --> Bool
Spin and Nothing             --> {}          # A remark.
```
'''

OLD_README = '''Sample
------
Basic API

Widget
  Spin(speed)          --> Bool   # Spins.
Shelf
  GetWidgets()         --> [Widget]  # Lists widgets.

Deprecated API Functions
------------------------
Widget
  Turn(speed)          --> Bool   # Old name.
'''


class PyiTest(unittest.TestCase):
    def setUp(self):
        self.functions, self.objects, self.types = parse_pyi(PYI)

    def test_signature(self):
        spin = self.functions["Widget", "Spin"][0]
        self.assertEqual([arg["name"] for arg in spin["args"]], ["speed", "shade"])
        self.assertEqual((spin["min_args"], spin["max_args"]), (1, 2))
        self.assertEqual(spin["returns"], "bool")
        self.assertEqual(spin["args"][1]["type"], "Shade | None")
        self.assertEqual(spin["description"], "Spins the widget.")

    def test_no_return_type(self):
        self.assertEqual(self.functions["Widget", "Halt"][0]["returns"], "")

    def test_module_function_keeps_its_first_argument(self):
        connect = self.functions["DaVinciResolveScript", "connect"][0]
        self.assertEqual(connect["args"][0]["name"], "app")

    def test_constants_and_types(self):
        self.assertEqual(self.objects["Widget"]["constants"], ["MODE_FAST"])
        self.assertEqual(self.types["Mode"]["description"], "One of the modes.")
        self.assertEqual(self.types["SpinInfo"]["fields"][0]["description"], "Turns per minute.")

    def test_unusable_file(self):
        for source in ("class (", "x = 1"):
            with self.subTest(source), self.assertRaises(DocsError):
                parse_pyi(source)


class ReadmeTest(unittest.TestCase):
    def setUp(self):
        self.functions, self.sections, self.remarks = parse_readme(README)

    def test_arguments(self):
        cases = {"Spin": (3, 3), "GetSpin": (0, 0), "GetOld": (0, 1), "Stack": (1, None)}
        for name, counts in cases.items():
            signature = self.functions["Widget", name][0]
            with self.subTest(name):
                self.assertEqual((signature["min_args"], signature["max_args"]), counts)

    def test_description_on_several_lines(self):
        spin = self.functions["Widget", "Spin"][0]
        self.assertEqual(spin["description"], "Old form, on two lines.")

    def test_status_comes_from_the_section(self):
        self.assertEqual(self.functions["Widget", "GetOld"][0]["status"], "deprecated")
        self.assertEqual(self.functions["Widget", "Stack"][0]["status"], "deprecated")
        self.assertEqual(self.functions["Widget", "Break"][0]["status"], "unsupported")

    def test_owners(self):
        self.assertIn(("Shelf", "Stack"), self.functions)
        self.assertIn(("Shelf", "Clear"), self.functions)
        self.assertNotIn(("Widget", "Clear"), self.functions)

    def test_sample_code_is_ignored(self):
        self.assertNotIn(("Widget", "Ignored"), self.functions)

    def test_older_layout(self):
        functions, _, _ = parse_readme(OLD_README)
        self.assertEqual(functions["Widget", "Spin"][0]["status"], "current")
        self.assertEqual(functions["Shelf", "GetWidgets"][0]["returns"], "[Widget]")
        self.assertEqual(functions["Widget", "Turn"][0]["status"], "deprecated")


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.index = build_index(README, PYI, "1.0")

    def test_both_versions_are_kept_with_their_source(self):
        spin = find_function(self.index, "Widget", "Spin")
        self.assertEqual(spin["sources"], ["pyi", "readme"])
        self.assertEqual(
            [(s["source"], s["status"]) for s in spin["signatures"]],
            [("pyi", "current"), ("readme", "deprecated"), ("readme", "note")],
        )
        self.assertEqual(spin["status"], "current")

    def test_function_in_one_file_only(self):
        self.assertEqual(find_function(self.index, "Widget", "GetOld")["sources"], ["readme"])
        self.assertEqual(find_function(self.index, "Shelf", "SetName")["sources"], ["pyi"])

    def test_disagreements(self):
        found = {f["name"]: " ".join(why) for f, s, why in find_disagreements(self.index)
                 if s["status"] == "deprecated"}
        self.assertEqual(set(found), {"Spin", "Halt"})  # GetSpin: SpinInfo is a dict
        self.assertIn("arguments: README 3, .pyi 1 to 2", found["Spin"])
        self.assertIn("return type", found["Halt"])

    def test_call_form_shown_in_notes(self):
        shown = find_function(self.index, "Widget", "Spin")["signatures"][-1]
        self.assertEqual((shown["min_args"], shown["max_args"]), (4, 4))

    def test_notes_and_remarks(self):
        spin = find_function(self.index, "Widget", "Spin")
        self.assertEqual(spin["notes"], ["Speed information"])
        self.assertEqual(spin["remarks"], ["unsupported: A remark."])
        self.assertEqual(self.index["unmatched_mentions"], ["Nothing", "Widget.Vanish"])

    def test_invented_function_is_not_found(self):
        self.assertIsNone(find_function(self.index, "Widget", "SpinFaster"))
        self.assertIsNone(find_function(self.index, "Shelf", "Spin"))

    def test_report(self):
        report = make_report(self.index)
        self.assertIn("`Widget.GetOld` (deprecated)", report)
        self.assertIn("- `Widget.Vanish`", report)
        self.assertIn("**Shelf** (3): AddBadge, SetName, Export", report)

    def test_report_totals(self):
        functions = self.index["functions"]
        groups = [["pyi"], ["readme"], ["pyi", "readme"]]
        counts = [sum(f["sources"] == group for f in functions) for group in groups]
        self.assertEqual(sum(counts), len(functions))
        self.assertEqual(len({(f["object"], f["name"]) for f in functions}), len(functions))

    def test_report_names_functions_only_shown_in_notes(self):
        readme = "## Badges\n\nCall `Shelf.AddBadge('a', 2)` for two.\n"
        report = make_report(build_index(readme, PYI))
        self.assertIn("1 not listed in the README, only shown in its notes: `Shelf.AddBadge`", report)
        self.assertNotIn("only shown in its notes", make_report(self.index))

    def test_readme_alone(self):
        self.assertEqual(len(build_index(README)["warnings"]), 2)  # nothing current in it
        self.assertEqual(len(build_index(OLD_README)["warnings"]), 1)
        self.assertEqual(self.index["warnings"], [])


class FilesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.docs = self.root / "docs"
        self.docs.mkdir()
        (self.docs / "README.md").write_text(README, encoding="utf-8")
        (self.docs / PYI_NAME).write_text(PYI, encoding="utf-8")
        self.set_version("1.0")
        self.config = Config(
            host="127.0.0.1", port=1, language="en", data_dir=self.root / "data",
            notes_dir=self.root, resolve_docs_path=self.docs / "README.md",
            resolve_app_path=self.root / "Sample.app", ollama_url="http://127.0.0.1:1",
            ollama_model="", ollama_search_model="",
        )

    def set_version(self, version):
        contents = self.root / "Sample.app" / "Contents"
        contents.mkdir(parents=True, exist_ok=True)
        data = plistlib.dumps({"CFBundleShortVersionString": version})
        (contents / "Info.plist").write_bytes(data)

    def state(self):
        return index_state(self.config, load_index(self.config))

    def test_create_then_load(self):
        self.assertEqual(self.state(), "missing")
        create_index(self.config)
        self.assertEqual(load_index(self.config)["resolve_version"], "1.0")
        self.assertTrue((self.config.data_dir / REPORT_NAME).is_file())
        self.assertEqual(self.state(), "current")

    def test_new_resolve_version(self):
        create_index(self.config)
        self.set_version("2.0")
        self.assertEqual(self.state(), "outdated")
        create_index(self.config)
        self.assertEqual(self.state(), "current")

    def test_changed_or_missing_pyi(self):
        create_index(self.config)
        (self.docs / PYI_NAME).unlink()
        self.assertEqual(self.state(), "outdated")
        index = create_index(self.config)
        self.assertIsNone(index["pyi_sha256"])
        self.assertTrue(index["warnings"])

    def test_pyi_linked_from_elsewhere_is_ignored(self):
        (self.docs / PYI_NAME).rename(self.root / "other.pyi")
        (self.docs / PYI_NAME).symlink_to(self.root / "other.pyi")
        self.assertIsNone(create_index(self.config)["pyi_sha256"])

    def test_index_still_works_if_resolve_is_out_of_reach(self):
        create_index(self.config)
        moved = replace(self.config, resolve_docs_path=self.root / "gone" / "README.md",
                        resolve_app_path=None)
        self.assertEqual(index_state(moved, load_index(moved)), "current")

    def test_failed_rebuild_keeps_the_old_index(self):
        create_index(self.config)
        (self.docs / PYI_NAME).write_text("class (", encoding="utf-8")
        with self.assertRaises(DocsError):
            create_index(self.config)
        self.assertIsNotNone(load_index(self.config))

    def test_damaged_or_older_index(self):
        create_index(self.config)
        for text in ("{", "[]", json.dumps({"format": 0})):
            (self.config.data_dir / INDEX_NAME).write_text(text, encoding="utf-8")
            with self.subTest(text):
                self.assertEqual(self.state(), "missing")


class SearchTest(unittest.TestCase):
    def setUp(self):
        self.index = build_index(README, PYI)

    def names(self, query, **options):
        return [f"{f['object']}.{f['name']}" for _, f in search(self.index, query, **options)]

    def test_english_and_french(self):
        self.assertIn("Widget.AddBadge", self.names("add a badge")[:2])
        self.assertIn("Widget.AddBadge", self.names("Ajouter des badges")[:2])
        self.assertEqual(self.names("renommer")[0], "Shelf.SetName")

    def test_exact_name_first(self):
        self.assertEqual(self.names("GetOld")[0], "Widget.GetOld")

    def test_deprecated_functions_rank_lower(self):
        score = {f["name"]: value for value, f in search(self.index, "get")}
        self.assertLess(score["GetOld"], score["GetSpin"])

    def test_nothing_to_find(self):
        for query in ("", "the of", "xyzzy", "éà!?"):
            with self.subTest(query):
                self.assertEqual(self.names(query), [])

    def test_limit(self):
        self.assertEqual(len(self.names("add badge", limit=1)), 1)


if __name__ == "__main__":
    unittest.main()
