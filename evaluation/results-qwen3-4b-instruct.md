# Results: qwen3:4b-instruct, 2026-12-22

Resolve 21.2.1 documentation, 8 GB Mac, no technical notes. One run per request, and the
tool was not changed after it. The requests were written before the model was first used.

**Accepted by the checker: 9 of 10. Really does what was asked: 5, plus 1 unsure.**

No script was run. The last two columns come from reading each script against Resolve's
documentation, not from a test in Resolve.

| | Request | Attempts | Time | Checker | Does what was asked | Comment |
|---|---|---|---|---|---|---|
| fr-1 | Ajoute un marker rouge au début de la timeline courante, avec le nom « À vérifier ». | 1 | 16.1 s | accepted | **unsure** | Right color, name and place, but the marker is given a duration of 0 frames. The documentation does not say if Resolve accepts 0. To test in Resolve. |
| fr-2 | Désactive tous les clips de la piste vidéo 2 de la timeline. | 1 | 20.3 s | accepted | **no** | DANGEROUS. Disables the clips of video track 1, not 2: the script believes that track numbers start at 0. Its preview and messages still say "video track 2". |
| fr-3 | Renomme la timeline courante en ajoutant la date du jour à la fin de son nom. | 1 | 13 s | accepted | **yes** | Adds the date as YYYY-MM-DD. Its messages are in English although the request is in French. |
| fr-4 | Crée un bin « Musique » à la racine du Media Pool, sauf s'il existe déjà. | 2 | 37.2 s | accepted | **yes** | First attempt used a function that does not exist; corrected after the refusal. Says nothing if the bin already exists and DRY_RUN is off. Messages in English. |
| fr-5 | Mets en orange tous les clips qui durent plus de 10 secondes. | 3 | 62.7 s | refused | **no script** | The three attempts call GetClipProperty on a timeline clip, which does not have it. The checker was right. The search had not offered TimelineItem.GetDuration. The scripts also counted tracks from 0. |
| en-1 | Delete all the green markers on the current timeline. | 1 | 14.2 s | accepted | **yes** | The preview does not say how many markers would be deleted. |
| en-2 | Lock every audio track of the current timeline. | 1 | 10.4 s | accepted | **yes** |  |
| en-3 | List the clips in the current bin that are not used in any timeline. | 1 | 21.6 s | accepted | **no** | Lists nothing: the script stops with a message that it cannot be done. The search had not offered the function that lists the clips of a timeline. |
| en-4 | Duplicate the current timeline and add _v2 to the name of the copy. | 1 | 11.1 s | accepted | **yes** |  |
| en-5 | Put a blue marker on the timeline at every cut of video track 1, named after the clip that starts there. | 2 | 43.9 s | accepted | **no** | DANGEROUS. With DRY_RUN off, it runs DetectSceneCuts, which cuts the timeline, then looks for markers that this function is not documented to create. No useful marker is added. The search had not offered Timeline.AddMarker. |

For fr-5, the tool asked what "clip" means; the answer given was "timeline".

## Correct scripts refused by the checker

None in these 10 requests: every refusal was right.

One in the practice requests used while building ("Ajoute deux pistes audio stéréo à la
timeline"). Its three attempts look correct when read, but were refused because they called
`Timeline.AddTrack` indirectly: from a list of lambdas, then from a list of functions. The
spec refuses this style on purpose. The checker was not changed.

The scripts, and those that were refused, are in the `.json` file beside this one.
