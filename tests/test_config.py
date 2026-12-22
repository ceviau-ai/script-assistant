import json
import tempfile
import unittest
from pathlib import Path

from script_assistant.config import PROJECT_ROOT, ConfigError, load_config

EXAMPLE = json.loads((PROJECT_ROOT / "config.example.json").read_text(encoding="utf-8"))


class ConfigTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name).resolve() / "config.json"

    def load(self, **changes):
        self.path.write_text(json.dumps({**EXAMPLE, **changes}), encoding="utf-8")
        return load_config(self.path)

    def test_example_is_valid(self):
        config = self.load()
        self.assertIsNone(config.resolve_docs_path)
        self.assertEqual(config.ollama_model, "")

    def test_relative_paths_start_at_the_config_folder(self):
        self.assertEqual(self.load(notes_dir="n").notes_dir, self.path.parent / "n")

    def test_missing_file(self):
        with self.assertRaisesRegex(ConfigError, "config.example.json"):
            load_config(self.path)

    def test_broken_json(self):
        self.path.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(ConfigError, "cannot be read"):
            load_config(self.path)

    def test_missing_setting(self):
        self.path.write_text(json.dumps({"port": 1}), encoding="utf-8")
        with self.assertRaisesRegex(ConfigError, "Missing settings"):
            load_config(self.path)

    def test_bad_values(self):
        for changes in (
            {"port": "8765"}, {"port": True}, {"port": 0}, {"language": "de"},
            {"data_dir": ""}, {"notes_dir": 3}, {"ollama_url": "localhost"}, {"typo": "x"},
        ):
            with self.subTest(changes), self.assertRaises(ConfigError):
                self.load(**changes)


if __name__ == "__main__":
    unittest.main()
