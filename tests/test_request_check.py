"""What is said about a request before the model is called."""

import json
import unittest
from pathlib import Path

from script_assistant.request_check import EXPORT, RENDER, always_refused, split_request

EVALUATION = Path(__file__).parent.parent / "evaluation"


class AlwaysRefusedTest(unittest.TestCase):
    def test_exports_and_renders(self):
        for expected, requests in {
            EXPORT: ("Exporte un EDL de la timeline", "Exportez la timeline en XML",
                     "Je veux exporter la timeline", "Fais un EDL de la timeline",
                     "Export an EDL", "Can you export the timeline?", "Make an XML of the timeline",
                     "Save the timeline as an AAF", "Archive the project"),
            RENDER: ("Lance le render", "Lance le rendu", "Render the timeline in ProRes",
                     "Ajoute la timeline à la render queue", "Start the render",
                     "Change the render settings to H.264", "Fais un render de la timeline"),
        }.items():
            for request in requests:
                with self.subTest(request):
                    self.assertEqual(always_refused(request), expected)

    def test_words_that_only_look_like_it(self):
        for request in ("Move the clips to the Export bin", "Clear the render cache",
                        "Rename the timeline to \"Export and render\"", "Importe un XML",
                        "Ajoute un marker « à exporter » au début", "Add a marker for the render",
                        "Create a timeline from the XML", "Set the render cache to smart",
                        "Change the name of the render timeline", "N'exporte rien",
                        "Color the clips orange but don't export anything",
                        "Crée un bin pour les exports", "Mets le playhead au début"):
            with self.subTest(request):
                self.assertIsNone(always_refused(request))


class SplitTest(unittest.TestCase):
    def test_several_tasks(self):
        for request, parts in (
            ("Mets tous les clips en orange and Exporte un EDL de la timeline",
             ["Mets tous les clips en orange", "Exporte un EDL de la timeline"]),
            ("1. Désactive la piste vidéo 2\n2. Mets un marker rouge au début",
             ["Désactive la piste vidéo 2", "Mets un marker rouge au début"]),
            ("- Lock audio track 1\n- Rename the timeline to V2",
             ["Lock audio track 1", "Rename the timeline to V2"]),
            ("Je veux renommer la timeline et ajouter un marker au début",
             ["Je veux renommer la timeline", "Ajouter un marker au début"]),
            ("Disable video track 2, then add a red marker at the start and rename the timeline",
             ["Disable video track 2", "Add a red marker at the start", "Rename the timeline"]),
            ("Mute audio track 1. Also, delete the green markers.",
             ["Mute audio track 1", "Delete the green markers"]),
            ("every clip on v1, change color to pink but flag clips that are not 23fps in brown",
             ["Every clip on v1, change color to pink", "Flag clips that are not 23fps in brown"]),
        ):
            with self.subTest(request):
                self.assertEqual(split_request(request), parts)

    def test_one_task(self):
        for request in (
            "Crée un bin « Musique » et mets les clips audio dans ce bin",
            "Create a bin called Music and move the audio clips to the bin",
            "Duplique la timeline et renomme la copie", "Print the name and color of every clip",
            "Trouve les clips de plus de 10 secondes et mets-les en orange",
            "Find the clips longer than 10 s and color them orange", "Lock tracks 1, 2 and 3",
            "Mets un marker au playhead, avec la note « exporte et supprime »",
            "Move the playhead to the start and add a marker there", "Set the rate to 23.976", "",
        ):
            with self.subTest(request):
                self.assertEqual(split_request(request), [request])

    def test_the_evaluation_is_not_stopped(self):
        """Its requests are real single tasks: a warning on one of them is a mistake."""
        for name in ("requests.json", "requests-2.json"):
            text = (EVALUATION / name).read_text(encoding="utf-8")
            found = json.loads(text)
            for case in found["requests"] if isinstance(found, dict) else found:
                with self.subTest(case["request"]):
                    self.assertIsNone(always_refused(case["request"]))
                    self.assertEqual(len(split_request(case["request"])), 1)


if __name__ == "__main__":
    unittest.main()
