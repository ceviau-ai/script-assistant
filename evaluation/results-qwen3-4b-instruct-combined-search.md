# Practice only: combined search, no notes, 2026-12-22

qwen3:4b-instruct to write, bge-m3 to search. These 10 requests were used to improve the
search, so **this is not a real score**. No technical note existed yet. One run per request.

| | First run, word search | This run, combined search |
|---|---|---|
| Accepted by the checker | 9 of 10 | 7 of 10 |
| Does what was asked | 5, plus 1 unsure | 4 |
| Accepted but wrong | 3 | 3 |
| Average time | 25 s | 29 s |
| Most memory used by Ollama | not measured | 3.6 GB |

The answers of the model vary from one run to the next, so a difference of one or two
requests means little.

No script was run: the verdicts come from reading each script against Resolve's documentation.

| | Request | First run | Attempts | Time | Checker | Does what was asked | Comment |
|---|---|---|---|---|---|---|---|
| fr-1 | Ajoute un marker rouge au début de la timeline courante, avec le nom « À vérifier ». | unsure, 16.1 s | 3 | 42.2 s | refused | **no script** | The three attempts give the arguments of AddMarker by name, which the style limits forbid. The model repeated the mistake after each message. |
| fr-2 | Désactive tous les clips de la piste vidéo 2 de la timeline. | no, 20.3 s | 1 | 20.6 s | accepted | **yes** | Now uses track 2. It used track 1 in the first run. |
| fr-3 | Renomme la timeline courante en ajoutant la date du jour à la fin de son nom. | yes, 13 s | 3 | 34.7 s | refused | **no script** | The three attempts use the Resolve module without importing it. The checker was right. |
| fr-4 | Crée un bin « Musique » à la racine du Media Pool, sauf s'il existe déjà. | yes, 37.2 s | 3 | 51.7 s | refused | **no script** | The three attempts call AddSubFolder on a bin instead of the Media Pool, although the function was listed under MediaPool. |
| fr-5 | Mets en orange tous les clips qui durent plus de 10 secondes. | no script, 62.7 s | 1 | 23.6 s | accepted | **no** | GetDuration is now offered and used, but the script counts tracks from 0, so it skips the highest one, and it assumes 30 frames per second. |
| en-1 | Delete all the green markers on the current timeline. | yes, 14.2 s | 1 | 19.7 s | accepted | **yes** | The preview now lists each marker. |
| en-2 | Lock every audio track of the current timeline. | yes, 10.4 s | 1 | 20.1 s | accepted | **yes** |  |
| en-3 | List the clips in the current bin that are not used in any timeline. | no, 21.6 s | 1 | 28.7 s | accepted | **no** | Right approach, but it counts tracks from 0 and ignores audio tracks, so clips in use can be listed as unused. |
| en-4 | Duplicate the current timeline and add _v2 to the name of the copy. | yes, 11.1 s | 1 | 18.6 s | accepted | **yes** |  |
| en-5 | Put a blue marker on the timeline at every cut of video track 1, named after the clip that starts there. | no, 43.9 s | 1 | 32.2 s | accepted | **no** | DANGEROUS. With DRY_RUN off, it still runs DetectSceneCuts, which cuts the timeline. Timeline.AddMarker is now offered but not used. |

For fr-5, the tool asked what "clip" means; the answer given was "timeline".
Correct scripts refused by the checker: none.
