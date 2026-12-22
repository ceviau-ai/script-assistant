# Script Assistant

Describe a DaVinci Resolve task in plain French or English. The tool drafts a
Python script, checks it, previews it, and sends it to a technical director for
approval. Everything runs locally. See [SPEC.md](SPEC.md) for the full design.

**Status: step 6 of 8, built, not yet tested by a person.** What to try is in
[TESTING.md](TESTING.md). On a local web page, an assistant describes a task. The tool writes a
script with a local model, checks it, and previews what it would change in the open project.
The assistant compares the preview with the request, and sends both to the TD. The TD's page
comes in step 7. The same work can be done from the command line. The preview had a first test
in Resolve: see [what was tested](#what-was-tested-in-resolve).

## Requirements

- Python 3.9 or later. There are no packages to install.
- DaVinci Resolve, for its API documentation
- Ollama, with a model already installed. The tool never downloads one.

## Set up

```bash
cp config.example.json config.json
```

Edit `config.json`. Git ignores it, so paths and machine-specific values stay local.

| Setting | Meaning |
|---|---|
| `host`, `port` | Address of the web page. Keep `127.0.0.1`: there is no login yet, so the server refuses to start on an address that other computers could reach. |
| `language` | Default language, `fr` or `en` |
| `data_dir` | Database and API index, ignored by Git |
| `notes_dir` | Technical notes |
| `resolve_docs_path` | Resolve's scripting README file. In Resolve: Help > Documentation > Developer, then the `Scripting` folder. |
| `resolve_app_path` | The Resolve application, used only to read its version. If empty, changes are still detected from the documentation. |
| `ollama_url` | Address of Ollama |
| `ollama_model` | Model name, as `ollama list` shows it. Change it here to compare models. |
| `ollama_search_model` | Model for the search by meaning, `bge-m3`. If empty, the search uses words only. |

Relative paths start at the folder that contains `config.json`.

## Run

```bash
python3 -m script_assistant
```

Open the address it prints. Press Ctrl+C to stop.

## Assistant page

1. Write a request. If "clip" is not clear, the page asks whether it is in a bin or in the
   timeline.
2. The model writes a script, 3 attempts at most. **Cancel** stops it. Requests are handled one
   at a time.
3. The page shows the request beside what would really change. Each change is a plain sentence;
   the function and its values are under **Details**. Changes that cut, delete, replace or
   disable are highlighted.
4. Answer "Does the preview match your request?", then **Send to TD**. "No" and "Not sure" can
   be sent too, with a visible flag.

**There is no way to run a script from this page.** Test runs come in step 8.

- **A script is never sent without a preview.** If Resolve is closed, the script is kept until a
  preview works. The request can always be sent without a script instead.
- **Before sending, the open project and timeline are compared with those of the preview.** If
  they are different, or cannot be read, nothing is sent. The comparison does not see an edit
  made inside the same timeline: preview again after any edit.
- An incomplete preview can be sent, but keeps its warning. Step 7 must not offer to approve it.
- **Change my request** makes a new request. The old one stays in the list, as "Replaced" or
  "Sent to TD".
- If the program stops during the work, the request is marked "Interrupted".
- "Send to TD" only saves the request in `data_dir/requests.sqlite3`, until step 7.

Common functions have a reviewed plain sentence, in `script_assistant/preview_sentences.py`.
For any other, the page says that there is none, and names the function.

The user name, role and language come from `script_assistant/identity.py` only. For now it gives
one fixed user, and there is no login.

The configuration and the API index are at `/status`.

## API index

```bash
python3 -m script_assistant index
python3 -m script_assistant search "ajouter un marker sur la timeline"
```

The Configuration page can also build the index, and says when Resolve or its documentation
has changed since.

Two files from the Resolve install are read:

- `DaVinciResolveScript.pyi`, next to the README, for function names, arguments and
  return types. It also holds most descriptions.
- The README, for notes, and for deprecated and unsupported functions.

If they disagree, or a function is in only one of them, everything is kept with its
source and listed in `api_report.md`, beside the index in `data_dir`. Without the
`.pyi`, the README is used alone. Recent READMEs do not list current functions, so the
index then carries a warning.

Never commit Blackmagic's files, the index or the report. Git ignores them by name.

## Write a script

```bash
python3 -m script_assistant write "ajouter un marker bleu au début de la timeline"
python3 -m script_assistant write --clip bin "rename every clip"
```

The model receives the current functions that fit the request, the notes that share words
with it, the style limits and one example script. It never receives a function that the
checker always refuses. If the checker refuses the script, its messages go back to the
model, 3 attempts at most. After that, the command says that it failed, gives the reasons,
and does not show the script.

If the request says "clip" and it is not clear whether it is in a bin or in the timeline,
the tool asks before writing. `--clip` answers in advance.

**For development only, not for assistants.** With `qwen3:4b-instruct`, the real score is
3 of 10: ten new requests, tried once with the code frozen, gave 3 scripts that do what was
asked, and 1 that does part of it. The checker accepted 9 of them, so **accepted does not mean
correct**. Read every script first. See
[the results](evaluation/results-requests-2-qwen3-4b-instruct.md). The notes were edited after
that run.

| To change | Edit |
|---|---|
| Style limits given to the model | `script_assistant/style_limits.py`; a test confirms that the checker enforces each one |
| Example script | `script_assistant/prompts/example.py`; a test confirms that it passes |
| Notes | `notes/`, by copying `TEMPLATE.md` |

### Compare models

```bash
python3 -m evaluation.run
```

This tries the 10 requests of `evaluation/requests.json` with the models in `config.json`,
and saves the scripts, times and memory use in one file per model. Whether each script does
what was asked must be judged by hand. A judged result is never replaced: add
`--label some-name` to try again. `--set requests-2` uses another set of requests.

`python3 -m evaluation.search` compares the word search with the combined search in under a
minute, without writing scripts.

## How functions and notes are found

Two rankings are merged: one by words, with a small French-English dictionary, and one by
meaning, with `ollama_search_model`. The basics of each object (name, start, end, duration,
source clip) are always added. At most 3 notes are given, the closest to the request.

If Ollama or that model is not available, the word search is used alone, and the tool says so.

The first search after building the index takes about 20 seconds more. The result is kept in
`data_dir`, as numbers only. On an 8 GB Mac, Ollama loads one model at a time, so each request
takes a few seconds more than with the word search alone.

## Checker

```bash
python3 -m script_assistant check my_script.py
```

The script is read, never run. Each refusal gives the line, the reason and a fix, in
French and English. The command ends with an error code if a script is refused.

The checker follows each variable to know which Resolve object it holds, so a function
must belong to the object it is called on. Whatever it cannot follow is refused. Its
lists (allowed imports, functions that write media, replacements of old functions) are
in `script_assistant/checker_rules.py`.

It accepts a limited Python: no classes, lambdas (except as a sort key), `with`,
functions inside functions, or named arguments to Resolve functions. Every change must
be under `if not DRY_RUN:`, and the object tested first.

**An accepted script can still be wrong or harmful.** The checker does not know:

- whether the script does what was asked, or changes the right clips;
- whether values are valid: names, colors, frame numbers, values of settings, dict keys;
- which folders a project uses, if the script opens, imports or restores another project:
  that project keeps its own settings;
- whether an object that was tested still exists after it is deleted;
- whether a loop ends, or how long the script takes;
- whether Resolve behaves as its documentation says;
- whether a test is about the right thing: it only sees that the object was tested.

TD approval stays required.

### Functions that write to a chosen path

These are always refused, because a script could give them the path of a camera file.
`SetRenderSettings` and `SetPhotoRenderSettings` write nothing themselves, but choose the
folder of a later render. Exports may be allowed later, through a safe output folder.

| Object | Functions |
|---|---|
| `Resolve` | `ExportLayoutPreset`, `ExportRenderPreset`, `ExportBurnInPreset`, `ExportKeyboardPreset`, `ExportUserPreferencesPreset`, `EncryptDCTL` |
| `ProjectManager` | `ExportProject`, `ArchiveProject` |
| `Project` | `ExportProjectSettingsPreset`, `ExportCurrentFrameAsStill`, `SetRenderSettings`, `SetPhotoRenderSettings` |
| `MediaPool` | `ExportMetadata` |
| `MediaPoolItem` | `ExportFrame`, `ExportThumbnails` |
| `Timeline` | `Export`, `ExportFrame`, `ExportThumbnails` |
| `TimelineItem` | `ExportFrame`, `ExportThumbnails`, `ExportFusionComp`, `ExportLUT` |
| `Folder` | `Export` |
| `GalleryStillAlbum` | `ExportStills` |
| `PhotoAlbum` | `ExportThumbnails` |
| `PhotoAlbumItem` | `ExportFrame`, `ExportFusionComp`, `ExportLUT` |

This is the list for Resolve 21.2.1. Any function whose name starts with `Export` is
refused, and so is any new function that takes a path, until it is reviewed and added to
`READS_PATH` in `script_assistant/checker_rules.py`. A test compares this table with the
index.

### Renders

Renders are prepared and started by hand in Resolve. Always refused: `LoadRenderPreset`,
`ImportRenderPreset`, `AddRenderJob`, `StartRendering`, `RenderWithQuickExport` and
`RenderPhotosWithQuickExport`.

### Project and timeline settings

`SetSettings` is accepted if the name of every setting is written directly in the script,
in a dict, and is in the reviewed list. These are refused:

| Setting | Why |
|---|---|
| `perfCacheClipsLocation` | Cache folder |
| `colorGalleryStillsLocation` | Stills folder |
| `projectMediaLocation` | Project media folder |
| `cloudProjectMediaLocation` | Cloud project media folder |
| `colorGalleryStillsNamingPattern` | Unclear: the documentation does not say if it can contain a folder |
| `colorGalleryStillsNamingCustomPattern` | Unclear, same reason |

Any name that is not in the reviewed list is refused too. That includes a capture folder:
Resolve 21.2.1 documents no setting for it.

Also refused, because they can change these folders without naming a setting:
`SetProjectSettingsPreset`, `ImportProjectSettingsPreset`, `LoadUserPreferencesPreset`,
`ImportUserPreferencesPreset`, and `CreateProject` with a media folder.

If a Resolve update adds a setting, a test fails until it is reviewed and put in a list in
`script_assistant/checker_rules.py`.

## Preview

```bash
python3 -m script_assistant preview my_script.py --request "disable video track 2"
```

Resolve must be open, with **External scripting** set to **Local** in its preferences. The
preview shows the request next to what the script would really change in the open project and
timeline, and changes nothing. The command ends with an error code if the preview is
incomplete.

- The script runs in a separate process, with `DRY_RUN` off in memory only. It receives
  stand-ins instead of Resolve objects.
- A function on the reviewed list `READ_ONLY` is sent to Resolve. Anything else is recorded
  with its real values, and never sent. The last line counts what was really sent.
- Changes that cut, delete, replace or disable something are marked `>>>`, and so is any
  function that was not reviewed.
- What the script prints is shown apart, because it can be wrong.
- It says when a script switches to a timeline that is already open, and how far a timeline
  marker would be from the playhead. For a marker on a clip, or in a timeline that is not
  open, it says that the distance is not known.
- It stops after 60 seconds. Change this with `--limit`. `--all` lists every object.

**A preview is only valid for the project and timeline at its top.** If they change, preview
again.

### Incomplete or uncertain

If the top says so, do not approve the preview as it is. A change that was not really made
still needs a result, so that the script can continue:

| The script uses | The preview |
|---|---|
| `True` or `False` from a change | assumes that it succeeded |
| A new bin, timeline or clip | gives it a stand-in, shown as "new" |
| A value that only a real run could give | stops there |
| The timeline or bin that it made current | follows it, if it already exists |
| Something that an earlier change could have altered | continues, and says that it is uncertain |
| Another project | stops there |

It prefers a false alarm to a missed one. For example, a script that deletes clips from two
tracks in turn is uncertain, because the first change could move the clips of the second.

**A good preview on one project does not prove that a script is right for every project.** For
example, a script that switches to the last timeline looks right if the last one happens to be
the one that was asked for. Preview every script every time, including approved ones. The TD
also reads the code before approving it for the library.

**The preview does not know** whether the script does what was asked: compare the two. It also
does not know whether Resolve would accept a change, although it warns about values that the
documentation does not list.

The lists are in `script_assistant/preview_rules.py`. If a Resolve update adds a function, a
test fails until it is reviewed and put in a list.

### Prove it in Resolve

```bash
python3 -m evaluation.live_preview
```

This only runs if the open project is named exactly `PREVIEW_TEST`. It reads the project,
previews the five wrong scripts of the evaluation, and compares after each one. `--more` also
previews scripts that add, delete, disable and switch. `--control` really adds one marker, to
prove that the comparison sees a change.

### What was tested in Resolve

On 2026-12-22, with Resolve 21.2.1, in a small throwaway project with two timelines:

- Nine scripts were previewed: the five wrong scripts of the evaluation, and the four of
  `--more`. Those four create a bin, rename the timeline, delete clips, disable a track, add
  flags, move the playhead, change page and switch timeline.
- After each preview, no change was sent, and the 255 values that were compared stayed the
  same: timelines, tracks, clips, bins, markers, flags, settings, current timeline, page and
  playhead.
- A person can see the mistake of each wrong script in its preview, by comparing it with the
  request.
- The control added one marker for real. The comparison saw that marker and nothing else.

Not tested in Resolve, only with a fake Resolve:

- any other script, and the other functions that change something;
- most of the functions on the read-only list. That they change nothing comes from Resolve's
  documentation;
- the time limit, a large project, drop frame timecode, and photo albums;
- switching to another project, or a project that changes during the preview.

Never compared: what Resolve's functions cannot read, and what the comparison does not read,
such as node graphs, stills, Fusion compositions and presets. The control only proves that a new
marker is seen, not every kind of change.

## Test

```bash
python3 -m unittest
```

## Layout

| Path | Contents |
|---|---|
| `script_assistant/` | The app: config, server, API index and search, checker, model connection and correction loop, preview, storage, background work, interface text, web pages |
| `notes/` | One short Markdown file per technical note; copy `TEMPLATE.md` |
| `evaluation/` | Requests to compare models, their results, and the live test of the preview |
| `TESTING.md` | What a person must still try by hand |
| `tests/` | Automated tests |
| `tests/scripts/` | Good and bad scripts for the checker. They are never run. |
