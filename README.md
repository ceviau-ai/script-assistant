# Script Assistant

Describe a DaVinci Resolve task in plain French or English. The tool drafts a
Python script, checks it, previews it, and sends it to a technical director for
approval. Everything runs locally. See [SPEC.md](SPEC.md) for the full design.

**Status: step 4 of 8.** The app shows whether its configuration is complete, and indexes
and searches the Resolve API documentation. From the command line, it writes scripts with
a local model and checks them. It never runs them, and does not talk to Resolve yet.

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
| `host`, `port` | Address of the web page. Keep `127.0.0.1`: there is no login yet. |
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

## API index

```bash
python3 -m script_assistant index
python3 -m script_assistant search "ajouter un marker sur la timeline"
```

The web page can also build the index, and says when Resolve or its documentation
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

## Test

```bash
python3 -m unittest
```

## Layout

| Path | Contents |
|---|---|
| `script_assistant/` | The app: config, server, API index and search, checker, model connection and correction loop, interface text, web page |
| `notes/` | One short Markdown file per technical note; copy `TEMPLATE.md` |
| `evaluation/` | Requests to compare models, and their results |
| `tests/` | Automated tests |
| `tests/scripts/` | Good and bad scripts for the checker. They are never run. |
