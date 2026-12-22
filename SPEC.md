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
3. The model writes a script.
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
- it imports anything outside a short allowed list;
- it deletes, moves, renames or writes media files;
- it uses the network, runs shell commands, or uses `eval` or `exec`;
- it changes something without checking that the project, timeline or clip exists.

These checks reduce risk but are not a full sandbox. TD approval stays required for shared scripts.

## Safety rules
- Preview is always the first run.
- A test run duplicates the timeline first, confirms that the duplicate is the current timeline, and stops if either step fails.
- A timeline copy does not protect the Media Pool. Block test runs of scripts that change bins, clips or project settings; those need a duplicate project.
- Footage and network volumes are read only.
- Log who ran what, when, on which project, and the result.

## Roles
| Role | Can do |
|---|---|
| Assistant | Request, preview, test on a duplicate timeline, send to TD, run approved scripts |
| TD | All of the above, plus approve, reject, edit, manage notes and library |

For now, use a simple role switch in development. Keep identity in one module so the main web UI's login can replace it.

## Interface
- French and English. In French, technical terms stay in English (timeline, bin, clip, marker, render).
- Assistant page: request box, preview result, script behind a "Show code" button, status.
- TD page: inbox, script, check results, approve / reject / edit.
- Library page: approved scripts with description, author, date and Resolve version.

## Build order: stop after each step for testing
1. Project skeleton, config and README
2. API indexer and search, with tests
3. Checker, with tests using good and bad scripts
4. Model connection and correction loop
5. Preview in Resolve on a throwaway project
6. Assistant page
7. TD inbox and library
8. Test run on a duplicated timeline

## Done when
- A made-up function name is always caught by the checker.
- Preview changes nothing, confirmed on a throwaway project.
- 10 new plain-language requests have been tried, with results recorded honestly, including failures.
- A search of the repo and its Git history finds no company, client or show name.
