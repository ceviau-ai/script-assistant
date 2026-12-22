# Real score: 10 new requests, 2026-12-22

qwen3:4b-instruct to write, bge-m3 to search, three technical notes. The requests were
written before the notes were read, and the code was frozen before the run. Each request
was tried once.

**Really does what was asked: 3 of 10, plus 1 partly. Accepted by the checker: 9 of 10.**
5 scripts were accepted but wrong. Average time: 39 s. Most memory used by Ollama: 3.5 GB.

No script was run: the verdicts come from reading each script against Resolve's documentation.

| | Request | Attempts | Time | Memory | Checker | Does what was asked | Comment |
|---|---|---|---|---|---|---|---|
| fr-6 | Renomme les pistes audio de la timeline « Audio 1 », « Audio 2 », et ainsi de suite. | 2 | 62.5 s | 2.18 GB | accepted | **no** | Does nothing unless the name of the timeline contains "Audio". Otherwise names every other track "Audio 1" instead of numbering them. |
| fr-7 | Affiche le timecode de début de la timeline courante et sa cadence d'images. | 1 | 22.6 s | 3.5 GB | accepted | **yes** | Also prints the start frame. |
| fr-8 | Enlève tous les flags des clips du bin courant. | 1 | 22.9 s | 3.47 GB | accepted | **yes** |  |
| fr-9 | Retire du Media Pool les clips du bin courant dont le nom contient « test ». | 1 | 28.7 s | 2.95 GB | accepted | **yes** | Ignores capitals. A timeline in the bin whose name contains "test" may be removed too. |
| fr-10 | Réactive tous les clips qui sont désactivés. | 1 | 22.9 s | 3.13 GB | accepted | **partly** | Video tracks only: disabled audio clips stay disabled. |
| en-6 | Switch to the timeline called "Master". | 2 | 35.2 s | 3.1 GB | accepted | **no** | Switches to the last timeline of the project without looking at its name, and says that it is "Master". |
| en-7 | Move the clips of the current bin whose name starts with "A_" to a bin called "A Cam". | 3 | 88.9 s | 1.47 GB | refused | **no script** | Cannot create the bin: uses ProjectManager.CreateFolder, which makes a project folder. The search had not offered MediaPool.AddSubFolder. The checker was right. |
| en-8 | Print the name, start frame and end frame of every clip on video track 1. | 1 | 27.4 s | 3.52 GB | accepted | **no** | Prints the clips of every video track, not only track 1. |
| en-9 | Set the opacity of all the clips on the highest video track to 50%. | 2 | 46.2 s | 3.54 GB | accepted | **no** | Tries to set an "opacity" property, which is not documented, on the source clip in the bin. The search had not offered TimelineItem.SetProperties. |
| en-10 | Add a yellow marker at the playhead with the note "check sound". | 1 | 28.3 s | 2.46 GB | accepted | **no** | Puts the marker at the start of the timeline, not at the playhead, and says "at the playhead". The search had not offered the function that reads the playhead position. |

For fr-10, the tool asked what "clip" means; the answer given was "timeline".
Correct scripts refused by the checker: none.

The search offered every needed function for 26 of 26 practice cases, but missed one that
mattered in three of these requests (en-7, en-9, en-10).
