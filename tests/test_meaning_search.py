"""The embedding model is replaced by a tiny one here: no test needs Ollama."""

import unittest
from dataclasses import replace
from unittest import mock

from script_assistant import meaning_search
from script_assistant.api_search import search
from script_assistant.meaning_search import VECTORS_NAME, find_functions, find_notes, merge
from script_assistant.ollama import ModelError
from script_assistant.writer import choose_notes
from tests.test_writer import Case

MEANINGS = (("length", "duration"), ("marker", "pin"), ("track",), ("loud",))


def fake_embed(config, texts):
    """One number per meaning, so "length" and "duration" are close."""
    return [[0.01] + [float(any(word in text.lower() for word in group)) for group in MEANINGS]
            for text in texts]


class MeaningTest(Case):
    def setUp(self):
        super().setUp()
        self.config = replace(self.config, ollama_search_model="small")

    def find(self, request, embed=fake_embed):
        with mock.patch.object(meaning_search, "embed", side_effect=embed) as self.model:
            found, by_meaning = find_functions(self.config, self.index, request)
        return [f"{f['object']}.{f['name']}" for f in found], by_meaning

    def test_finds_what_words_do_not(self):
        request = "length of it"
        self.assertNotIn("GetDuration", [f["name"] for _, f in search(self.index, request, 500)])
        names, by_meaning = self.find(request)
        self.assertTrue(by_meaning)
        self.assertEqual(names[0], "TimelineItem.GetDuration")

    def test_same_as_word_search_without_the_model(self):
        request = "add a marker"
        words = [f"{f['object']}.{f['name']}" for _, f in search(self.index, request, 500)]
        for key in ("model_unreachable", "model_missing", "model_slow"):
            self.assertEqual(self.find(request, ModelError(key)), (words, False))
        self.config = replace(self.config, ollama_search_model="")
        self.assertEqual(self.find(request), (words, False))
        self.model.assert_not_called()

    def test_vectors_are_computed_once(self):
        self.find("length")
        self.assertGreater(self.model.call_count, 1)
        self.find("marker")
        self.assertEqual(self.model.call_count, 1)  # the request only
        saved = (self.folder / VECTORS_NAME).read_text(encoding="utf-8")
        self.assertNotIn("duration", saved)  # numbers only, no documentation
        self.config = replace(self.config, ollama_search_model="another")
        self.find("marker")
        self.assertGreater(self.model.call_count, 1)

    def test_damaged_vectors_are_computed_again(self):
        for text in ("{", "[]", "{}", '{"format": 1, "model": "small", "vectors": 3}'):
            (self.folder / VECTORS_NAME).write_text(text, encoding="utf-8")
            self.assertTrue(self.find("length")[1])

    def test_merge(self):
        a, b, c = {"n": 1}, {"n": 2}, {"n": 3}
        self.assertEqual(merge([a, b], [b, c]), [b, a, c])

    def test_notes(self):
        (self.folder / "TEMPLATE.md").write_text("pin", encoding="utf-8")
        (self.folder / "a.md").write_text("About loud sounds", encoding="utf-8")
        (self.folder / "b.md").write_text("Set a pin with care", encoding="utf-8")
        with mock.patch.object(meaning_search, "embed", side_effect=fake_embed):
            self.assertEqual(choose_notes(self.config, "marker")[0], "Set a pin with care")
        with mock.patch.object(meaning_search, "embed", side_effect=ModelError("model_slow")):
            self.assertEqual(choose_notes(self.config, "loud"), ["About loud sounds"])
        self.assertEqual(find_notes(self.config, "marker", [], 3), [])


if __name__ == "__main__":
    unittest.main()
