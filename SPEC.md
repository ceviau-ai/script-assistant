# Script Assistant: spec for a clean new build

## Clean-build rules (read first)
- This is a new project. Do not look for, open, import or copy code, notes, prompts or scripts from any earlier project on this machine.
- Never put a company, client, show, station or employee name in code, comments, test data or commits. Say "the post facility" if a generic term is needed.
- No server names or absolute paths in the code. Paths go in a local config file that Git ignores.
- If something is missing from this spec, ask. Do not guess.

## Purpose
A post-production assistant describes a DaVinci Resolve task in plain French or English. The tool writes a Python script, checks it, previews what it would do, and sends it to a technical director (TD) for approval.

It runs locally as a web page. It will later become one tab of a larger web UI.

## Main lesson behind the design
A local model invents Resolve functions when it works from memory. So it must always have:
1. the relevant part of the Resolve API documentation,
2. short technical notes,
3. automatic checks on everything it writes.

## Stack
- Python 3, small local web server, simple HTML page
- Ollama for the model; model name set in config, must work with a small model on an 8 GB Mac
- SQLite for requests, scripts, approvals and history
- No cloud calls

## Flow
1. The assistant types a request.
2. The tool finds the relevant API functions, notes and approved scripts.
3. The model writes a script. With each request it receives the checker's style limits and one good example script, so that it does not waste its 3 attempts on rules it was never told.
   - The example must itself pass the checker; a test confirms it.
   - The style limits are kept in one place, so that the model and the checker never disagree.
4. The checks run. On failure, the errors go back to the model, 3 attempts at most.
5. If it still fails, show a clear message and let the assistant send the request to the TD without a script.
6. Preview lists what would change, and changes nothing.
7. The assistant either sends it to the TD, or tests it on a duplicated timeline.
8. The TD approves, rejects with a comment, or edits.
9. Approved scripts join the shared library and become examples for later requests.

When a request says "clip" and it is not clear whether it means a clip in a bin (`MediaPoolItem`) or in the timeline (`TimelineItem`), the tool asks the assistant before writing the script. Preview always says which of the two will change.

## API documentation
- Index it from the user's own Resolve install. Do not commit Blackmagic's documentation to the repo.
- Usual macOS location, to confirm on the machine:
  `/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/README.txt`
- Never commit Resolve's README, `DaVinciResolveScript.pyi`, or the index and report built from them.
- Store object, function name, arguments and return value.
- Record the Resolve version, and offer to re-index when it changes.

## Technical notes
- One short Markdown file per note in `notes/`.
- Start with an empty folder and a template: problem, correct approach, small example.
- The owner writes the notes himself from general Resolve knowledge.

## Automatic checks
A script is refused if:
- it has a Python syntax error;
- it calls a Resolve function missing from the index, or with the wrong number of arguments;
- it uses a deprecated function or an old call style. These are never given to the model, and the refusal message names the current replacement when one is known;
  - only exception: `Project.SetSetting('superScale', 2, sharpnessValue, noiseReductionValue)`, exactly in this 4-argument form, because Resolve's README says it is not deprecated and has no replacement. Every other `Project.SetSetting` call is refused. This applies to `Project.SetSetting` only: `SetSetting` on any other object follows its own status in the index;
- it has no `DRY_RUN` option, or `DRY_RUN` is not on by default;
  - the script must have exactly one line `DRY_RUN = True`, outside any function, and never change it;
  - every Resolve call that changes something must be reachable only when `DRY_RUN` is off;
- it imports anything outside this list: `DaVinciResolveScript`, `math`, `re`, `datetime`, `time`, and `sys` for `sys.exit` only. Only approved functions of each module are accepted;
- it deletes, moves, renames or writes media files. This includes `open` and the Resolve functions that write media themselves: `StartCloneMedia`, `UpdateSidecar`, `RemoveMotionBlur` and `GenerateSpeech`;
- it loads or imports a render preset, adds a render job or starts a render: `LoadRenderPreset`, `ImportRenderPreset`, `AddRenderJob`, `StartRendering`, `RenderWithQuickExport` and `RenderPhotosWithQuickExport`. The assistant does these by hand in Resolve;
- it changes a project or timeline setting that chooses a folder or path, such as the cache, stills or project media location. Other settings stay allowed;
  - the name of each setting must be written directly in the script, otherwise the script is refused;
  - a setting that is not on the reviewed list, or that may be a path, is refused. The README lists them;
  - presets that can change these folders without naming them are refused: `SetProjectSettingsPreset`, `ImportProjectSettingsPreset`, `LoadUserPreferencesPreset` and `ImportUserPreferencesPreset`;
  - `CreateProject` is refused if it is given a media folder;
- it calls a Resolve function that writes a file to a path chosen by the script (EDL, XML, AAF, LUT, stills, metadata, presets, projects and similar), so a script can never overwrite footage;
  - this covers every function whose name starts with `Export`, `ArchiveProject` (which can also copy source media) and `EncryptDCTL`;
  - it also covers `SetRenderSettings` and `SetPhotoRenderSettings`, which choose the folder of a later render;
  - a function that takes a path and has not been reviewed is refused, so a Resolve update cannot open a gap;
  - the full list is in the README. Exports may be allowed later, through a safe output folder;
- it uses the network, runs shell commands, or uses `eval` or `exec`. This includes the cloud project functions (`LoadCloudProject`, `CreateCloudProject`, `ImportCloudProject`, `RestoreCloudProject`) and `InstallExtrasPackage`;
- it changes something without checking that the project, timeline or clip exists;
- it calls a function on an object that does not have it, or on an object that the checker cannot determine;
- it can hide a call, for example with `getattr`, `__import__`, or a function name built from text;
- it uses Python that the checker cannot follow (see "Style limits").

The script is never run by the checker. Each refusal gives the line number, the reason and how to fix it, in French and English.

### Style limits
The checker only accepts simple Python:
- no classes, `with`, `global`, functions inside functions, or functions that call themselves;
- no `lambda`, except as the `key` of a sort;
- arguments of Resolve functions given by position, not by name;
- an object is put in a variable and tested (`if not timeline: sys.exit(...)`) before it is changed; `assert` does not count;
- a variable holds one type of object;
- the names of settings are written directly in a dict given to `SetSettings`;
- no calls on Fusion compositions, because the documentation lists no functions for them.

These checks reduce risk but are not a full sandbox. TD approval stays required for shared scripts.

## Safety rules
- Preview is always the first run.
- A test run duplicates the timeline first, confirms that the duplicate is the current timeline, and stops if either step fails.
- A test run (step 8) refuses any script that opens, closes, creates, imports, restores or deletes a project, or switches database or timeline.
- A test run (step 8) always makes a new preview just before it runs, even if one already exists, because edits made inside the same timeline are not detected.
- Before each change, a test run confirms that the project and the duplicated timeline are still the current ones, and stops if not.
- A timeline copy does not protect the Media Pool. Block test runs of scripts that change bins, clips or project settings; those need a duplicate project.
- A test run only allows functions that a live test proved, one by one, to change the copy and nothing else. The others are refused, including ripple deletion, which was not tested yet.
- The tool never saves the project. It always goes back to the original timeline, also after a cancel or a problem.
- A real run (step 9) is only for the current approved version of a library script, just after a complete preview, and after a clear confirmation. The preview is repeated just before the run, and any difference stops it.
- A real run only allows functions on the reviewed "adds only" list, each proven by its own live test. The first list only makes a new bin and subclips in it.
- The path of a media file must be exactly what Resolve gave for a clip already in the project. The checker, the preview and the run all refuse any other path.
- After a real run, the whole project is compared. Anything more than the new bin and its subclips is shown as a warning.
- Undo removes only what this run added, found by unique ID, after a confirmation. It refuses if something is used in a timeline.
- A copy is only deleted after a confirmation, and a second one if it was edited since the test.
- Footage and network volumes are read only.
- Log who ran what, when, on which project, and the result.

## Preview (step 5)
- The tool writes the preview itself, from the real function calls that the script would make and their real values: function, object, and arguments such as the track number, the name or the color.
- It never relies on the script's own messages. They can be wrong: a script can say "video track 2" and change track 1.
- Calls that cut, delete or disable something are highlighted.
- Only functions on a reviewed "read only" list are sent to Resolve. Any other function is recorded and never sent, whatever its name.
- The script runs with `DRY_RUN` off, in memory only, so the changes that `DRY_RUN` hides are shown too.
- Every preview shows the project name, the timeline name and the time at the top.
- **A preview is only valid for that project and that timeline.** A later run (step 8, or an approved script) must compare the current project and timeline with those of the preview, by their unique IDs, and preview again if they have changed.
- When a preview stops early or is uncertain, it says at the top that it is incomplete and must not be approved as it is. The TD page (step 7) must not offer to approve it.
- **A good preview on one project does not prove that a script is right for every project.** The TD also reads the code before approving a script for the library, and assistants preview every script every time, including approved ones.
- When a script switches to a timeline that is already open, the preview says so. When it adds a marker to the open timeline, the preview shows its distance from the playhead.
- When a script deletes a clip or a track, but not the clip linked to it, the preview warns about what would stay alone on the timeline.
- The preview never guesses a value that only a real change would give, such as the content of a new timeline. It stops there.
- Only a script that passes the checker can be previewed. It is stopped after a time limit.

## Roles
| Role | Can do |
|---|---|
| Assistant | Request, preview, test on a duplicate timeline, send to TD, run approved scripts |
| TD | All of the above, plus approve, reject, edit, manage notes and library |

This table is for the tool alone, with a simple role switch. With postflow, see "Part 1". Identity stays in one module.

## Interface
- French and English. In French, technical terms stay in English (timeline, bin, clip, marker, render).
- Assistant page: request box, preview result, script behind a "Show code" button, status.
- TD page: inbox, script, check results, approve / reject / edit.
- Library page: approved scripts with description, author, date and Resolve version.
- A library script keeps its fixed values (track number, color, names) as simple named lines at the top. The library shows them in plain words, for example "Video track: 2". The TD is warned if a value seems to be buried in the code; this does not block the approval.
- The TD page always shows on which project and timeline a preview was made. If the TD previews on another project than the assistant, both results are shown.

## Build order: stop after each step for testing
1. Project skeleton, config and README
2. API indexer and search, with tests
3. Checker, with tests using good and bad scripts
4. Model connection and correction loop, with the style limits and one good example script given to the model
5. Preview in Resolve on a throwaway project, written by the tool from the real calls (see "Preview")
6. Assistant page
7. TD inbox and library
8. Test run on a duplicated timeline (tested live by Claude in PREVIEW_TEST, not yet tried by a person)
   - Keep everything that talks to Resolve in one separate module, so that it can later become a small helper on each station (see "Later"). The rest of the tool must not assume that Resolve is on the same computer.

9. Real run of approved library scripts that only add things to the project, starting with subclips between In and Out (tested live in PREVIEW_TEST; the page was only tried with a fake Resolve)

## Later
Not part of the 9 steps. Do not build it before it is asked for.
- **Fill in the values of an approved script.** A library script keeps its values (track number, color, names) as simple named lines at the top. Later, assistants fill in these values in a small form, so one approved script works for any track or color. Each new set of values still needs its own check and preview.
- **A helper on each computer**: see "Part 2" below.
- **A menu item in Resolve** that opens the page. It does not list or run the scripts themselves.
- **Test runs in a shared project.** A test run makes its copy the current timeline for a moment, and adds it to the project. Before use in a shared project, decide how to prevent a test run while someone else is working in that project.

## Part 1: behind postflow (built, only tested with a fake postflow)
Postflow is the main web UI. The tool still works alone, with nothing changed. The contract is in `docs/POSTFLOW.md`.
1. Postflow signs each request with a shared secret. The tool refuses a wrong signature, an old request, and the same request sent twice.
2. The tool checks the role itself on every page and action.
   | Role | Can do |
   |---|---|
   | assistant, lead | Requests, and the approved scripts: search, preview, run, undo |
   | td | Inbox, library, configuration |
   | boss | Everything |
   | coordinator, reception, freelance | Nothing |
   - Nobody approves their own request. One setting can allow it, off by default.
   - Before approval, a script can only be previewed, by the person who opens the page. Test runs and real runs: approved scripts only.
3. One setting for the start of every address.
4. `station` says where Resolve is: `none`, `local`, `demo` for the demo of postflow, or `helper` for part 2. With `local`, only a person whose browser is on the same computer can use Resolve.
5. The three pages are shown inside postflow, below its header and beside its menu, without a frame: this tool gives the content, postflow the rest.
6. Care for the server: the model leaves the memory after each script and only starts if there is room, and a checked backup.

## Part 2: a helper on each computer (not built, do not build it before it is asked for)
Today only the Resolve of the server can be used. With part 2, each person uses the Resolve of their own computer.

**Goal: only approved code can change a project, even if someone takes control of the server.**

### The helper
- A small program on each computer. It is `station.py` and what is behind it.
- It asks the server for work. It opens no port, so nobody can send it anything.
- It never uses Resolve's "Network" scripting setting.
- Pairing: the TD makes a code that works once, for one computer. The helper gets its own key, that the server can withdraw.
- HTTPS comes first. Without it, no helper.
- Its addresses are under `/script/helper/`. Postflow passes them on without a session, but with their `Authorization` header, and up to 5 MB. All others stay as in `docs/POSTFLOW.md`.

### What it accepts
| Job | Which code | Asked by |
|---|---|---|
| Preview | Any script that passed the checker. It changes nothing | The person at that computer only |
| Test run | Approved scripts only | The person at that computer only |
| Real run | Approved scripts only, and only those that add | The person at that computer only |

- **Approval signs the exact code**, with a key that stays on the computer of the TD or boss, never on the server (`ssh-keygen -Y sign` and `ssh-keygen -Y verify`). The helper knows the public keys, and refuses to run any other code.
- The list of public keys is put on each computer by hand. The server cannot change it.
- A job is for one person and one computer, works once, and ends after 2 minutes.
- The helper runs the checker again itself before every job.
- Before a run, it makes a new preview itself, and compares it with the one that was confirmed.
- Before a real run, it asks for a yes in its own window, not only on the web page.
- Just before a run, it asks the server if the script was withdrawn. No answer: no run.
- One job at a time on each computer.

### What stays possible, and must be said
- If someone takes control of the server, they could show false text on the pages, or ask for a preview of code that is not approved. The checker of the helper, and the "read only" list of the preview, must then be enough: test this first.
- The key of a TD must be protected by a password or by Touch ID.

### Order
1. HTTPS on postflow. 2. The signature of the approval. 3. The helper with previews only. 4. Test runs. 5. Real runs. Stop after each one for a test in `PREVIEW_TEST`.

## Done when
- A made-up function name is always caught by the checker.
- Preview changes nothing, confirmed on a throwaway project.
- 10 new plain-language requests have been tried, with results recorded honestly, including failures.
- A search of the repo and its Git history finds no company, client or show name.
