# Script Assistant

Describe a DaVinci Resolve task in plain French or English. The tool drafts a
Python script, checks it, previews it, and sends it to a technical director for
approval. Everything runs locally. See [SPEC.md](SPEC.md) for the full design.

**Status: step 9 of 9.** Test runs and real runs were tested live in one small project,
PREVIEW_TEST, with Resolve 21.2.1. 29 functions are proven for [test runs](#which-functions-are-allowed),
and 3 for [real runs](#real-runs). Any other is refused. The page of the real runs was only tried with
a fake Resolve. The tool works alone, or [behind postflow](#with-postflow), the main web UI: that mode was
only tested with a fake postflow.

What to try is in [TESTING.md](TESTING.md). On a local web page, an assistant describes a task. The tool writes a
script with a local model, checks it, and previews what it would change in the open project.
The assistant compares the preview with the request, and sends both to the TD. The TD approves,
rejects or edits the script, and approved scripts join a shared library. The same work can be done from the command line. The preview had a first test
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
| `host`, `port` | Address of the web page. Keep `127.0.0.1`, also with postflow: the server refuses to start on an address that other computers could reach. |
| `language` | Default language, `fr` or `en` |
| `data_dir` | Database and API index, ignored by Git |
| `notes_dir` | Technical notes |
| `resolve_docs_path` | Resolve's scripting README file. In Resolve: Help > Documentation > Developer, then the `Scripting` folder. |
| `resolve_app_path` | The Resolve application, used only to read its version. If empty, changes are still detected from the documentation. |
| `ollama_url` | Address of Ollama |
| `ollama_model` | Model name, as `ollama list` shows it. Change it here to compare models. |
| `ollama_search_model` | Model for the search by meaning, `bge-m3`. If empty, the search uses words only. |
| `login` | `alone` (default): no login, with the [role switch](#roles). `postflow`: see [With postflow](#with-postflow) |
| `station` | Where Resolve is. `local` (default): on this computer. `none`: nowhere. `demo`: nowhere, for the demo of postflow only. `helper`: reserved for later, refused today |
| `allow_own_approval` | `false` (default) or `true`. With postflow only: `true` lets a TD or a boss approve their own request |
| `base_address` | Start of every address. Leave it out: it is then empty alone, and `/script` with postflow |
| `postflow_secret_path` | File of the secret shared with postflow. If left out: `data/postflow_secret` |

The last five can be left out. A `config.json` made before them works as before.

Relative paths start at the folder that contains `config.json`.

## Run

```bash
python3 -m script_assistant
```

Open the address it prints. Press Ctrl+C to stop.

## Assistant page

1. Write a request. Before the model is called, the page looks at its words:
   - an export or a render is always refused, and the page says so at once;
   - several tasks in one request are listed, to be sent one at a time;
   - if "clip" is not clear, the page asks whether it is in a bin or in the timeline.

   The first two can be wrong, so there is always a "try anyway" button. The words are in
   `script_assistant/request_check.py`.
2. The model writes a script, 3 attempts at most. **Cancel** stops it. Requests are handled one
   at a time.
3. The page shows the request beside what would really change. Each change is a plain sentence;
   the function and its values are under **Details**. Changes that cut, delete, replace or
   disable are highlighted. A marker or a clip that would land before the start or after the end
   of the timeline is announced in red at the top.
4. Answer "Does the preview match your request?", then **Send to TD**. "No" and "Not sure" can
   be sent too, with a visible flag.

The script can also be [tested on a copy of the timeline](#test-runs). **A request can
never be run on the open timeline itself.** Only an approved script of the library can have a
[real run](#real-runs), and only if it does nothing but add subclips in a new bin.

- **A script is never sent without a preview.** If Resolve is closed, the script is kept until a
  preview works. The request can always be sent without a script instead.
- **Before sending, the open project and timeline are compared with those of the preview.** If
  they are different, or cannot be read, nothing is sent. The comparison does not see an edit
  made inside the same timeline: preview again after any edit.
- An incomplete preview can be sent, but keeps its warning. The TD cannot approve it.
- **Change my request** makes a new request. The old one stays in the list, as "Replaced" or
  "Sent to TD".
- If the program stops during the work, the request is marked "Interrupted".
- The decision of the TD and the comment are shown on the request.

Common functions have a reviewed plain sentence, in `script_assistant/preview_sentences.py`.
For any other, the page says that there is none, and names the function.

The configuration and the API index are at `/status`.

## Roles

The switch at the top right chooses Assistant or TD. **It is for development only: there is no
login, so anyone at this computer can choose TD.** The user name, role and language come from
`script_assistant/identity.py` only, so a real login can replace it.

The server checks the role on every TD action, and refuses an assistant who calls one directly.
Hiding the buttons is only for comfort.

This is how the tool works alone. With postflow, there is no switch: the roles are in the next part.

## With postflow

Postflow is the main web UI. It has the login, and sends each request to this tool with the person's
name, role and language, signed with a shared secret. What it must send is in
[docs/POSTFLOW.md](docs/POSTFLOW.md).

To set it up, on the server:

1. In `config.json`: `"login": "postflow"`, and the right `station`.
2. Make the secret, once, with the macOS account that runs postflow:

   ```bash
   python3 -m script_assistant secret
   ```

3. Start this tool as usual. Its address then only answers postflow: open the page from postflow's menu.

| Role in postflow | Can do |
|---|---|
| assistant, lead | Requests. The list "Approved scripts": search, preview, run, undo. No code of the library, no editing |
| td | Inbox, library, configuration |
| boss | Everything |
| coordinator, reception, freelance | Nothing |

Stricter than alone:

- **Nobody approves their own request**, TD and boss included, unless `allow_own_approval` is `true`.
- **Only approved scripts can run**, on a copy or for real. A script that is not approved can only be
  previewed, by the person who opens the page.
- A run for real is still only for a script that [adds and changes nothing else](#real-runs).
- The model leaves the memory after each script, and does not start if too little is free: 1.5 times
  the size of its file. The page then says to try again later.

| `station` | What works |
|---|---|
| `local` | Everything, but Resolve is only for a person whose browser is on the server itself. From another computer, a script is written without a preview, and can be sent that way: the TD sees a flag, and cannot approve it before a complete preview |
| `none` | Requests, comments, rejecting and the library. No preview, no run and no approval: the pages say why |
| `demo` | Only for the demo of postflow, which makes its own copy of this tool: made-up requests to read, approve and reject. No model and no Resolve |

Requests made alone, before postflow, are kept. Only a TD or a boss sees them.

## TD inbox

`/inbox` lists the requests that were sent, newest first. "No", "Not sure", incomplete previews
and requests without a script have a flag. Each request shows the assistant's comment, the
preview with its project and timeline, the checker's result, the values of the script and its
code.

| Action | Rule |
|---|---|
| **Approve** | Needs a name, and a description in French or in English. The server refuses if the checker refuses the code, if the last preview of this exact code is missing or incomplete, or if this TD has not opened the code. |
| **Reject** | Needs a comment, which the assistant sees. |
| **Edit** | Saves a new script, checks it, then previews it. The assistant's original is kept. The TD who saved it has seen it; another TD must open it. |
| **Write a script** | For a request without one, with the same rules. |

- The code is only sent to the page when the TD opens it. The server records who opened which code.
- "No" and "Not sure" do not block an approval: the TD decides.
- If the TD previews on another project or timeline than the assistant, both results are shown.
  The last preview is the one that counts for the approval.
- A request gets one decision. The assistant can start a new request from it.

## Library

`/library` shows the approved scripts: name, description, author, approver, date and Resolve
version. The author is the person who made the request. Assistants can open a script and preview
it in the project that is open, or [test it on a copy](#test-runs). If it only adds subclips in
a new bin, they can also [run it for real](#real-runs).

- The search works in French and in English, by words and by meaning. While the model writes, or
  without Ollama, it uses words only, and says so. Two descriptions, one per language, then help.
- Every version is kept. An edit becomes a new version once it is approved, with the same rules.
  Until then, assistants see the current version.
- **Withdraw** hides a script from assistants and from the model. Nothing is deleted. To bring it
  back, the TD makes a new, complete preview and approves it, which adds a version.

**Values.** A library script should name its values at the top, one per line:

```python
VIDEO_TRACK = 2
MARKER_COLOR = "Blue"
```

The library shows them in plain words: "Video track: 2", "Marker color: Blue". The words are in
`script_assistant/named_values.py`; an unknown name is shown as it is written. The TD is warned
when a value seems to be buried in the code. This is a guess, and does not block the approval.
The model is not asked to write scripts this way, because that would change its tested prompt.

**Examples for the model.** The approved script that is closest to a request replaces the
built-in example. If none is close enough, the built-in one is used. A script longer than 2000
characters is never used, because the small model has little room, nor is one that the checker
refuses now. The `write` command and the evaluation always use the built-in example, so that
their results can be compared. **The effect on the score of the model was not measured.**

## Database

Everything is in `data_dir/requests.sqlite3`. The first start of step 7 added the tables of the TD
inbox and the library, the first start of step 8 adds the test runs, and the first start of step 9 adds the real runs. Just
before, the tool saves
a copy beside it, named after the old version: `requests-v1-backup.sqlite3`,
`requests-v2-backup.sqlite3` or `requests-v3-backup.sqlite3`. An older version of the tool cannot open the new database: to go back,
use that copy. The test runs and the real runs are also the log: who ran what, when, on which project, and the result.
Git ignores
the database and its copies, wherever `data_dir` is.

### Backup

```bash
python3 -m script_assistant backup "/path/of/an/existing/folder"
```

This also works while the tool runs. It makes a new folder with a copy of `data_dir`, counts what is in
the copy, and never replaces an older one. Its name ends with `_NOT_FINISHED` until everything is
checked. If something is wrong, it says "BACKUP FAILED" and ends with an error code. The folder must be
outside this tool, on another disk if possible. The secret of postflow is not copied.

To restore: stop the tool, move the whole `data_dir` folder away, and put the copy in its place. With
postflow, make a new secret, then start postflow again.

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
| What a TD starts from to write a script | `script_assistant/prompts/start.py`; a test confirms that it passes |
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

**Named arguments.** Resolve's documentation does not say if they work. Tried on 2026-12-23 with
Resolve 21.2.1, on functions that only read: Resolve ignores them, without an error. For example,
`GetClipProperty(propertyName="FPS")` answers as if nothing was given. So the checker refuses them,
and its message shows the exact call to write, such as `timeline.DeleteClips([clip], False)`. The
default values that this needs are in the API index since that date: an older index still works, but
shows the order of the arguments when a value was skipped. To add them, build the index again.

A variable that was given to a `Delete...` function cannot be used after it, not even to print its
name. A list of clips that is in a variable is not followed.

**An accepted script can still be wrong or harmful.** The checker does not know:

- whether the script does what was asked, or changes the right clips;
- whether values are valid: names, colors, frame numbers, values of settings, dict keys;
- which folders a project uses, if the script opens, imports or restores another project:
  that project keeps its own settings;
- whether an object still exists, if it was deleted through a list that is in a variable;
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
- When a script deletes a clip or a track, but not the clip linked to it, a red warning at the top
  says what would stay alone on the timeline. It does not follow clips that the script moved to
  another track just before.
- For the hidden data of a marker (`customData`), it shows the old and the new value.
- What the script prints is shown apart, because it can be wrong.
- It says when a script switches to a timeline that is already open, and how far a timeline
  marker would be from the playhead. For a marker on a clip, or in a timeline that is not
  open, it says that the distance is not known.
- The tool first unloads its models from Ollama, as before a [test run](#test-runs), but low memory
  does not stop a preview: it changes nothing.
- It stops after 60 seconds. If Resolve did not answer at all, it tries once more by itself. Change
  this with `--limit`. `--all` lists every object.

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

## Test runs

**Test on a copy** is on the request, in the TD inbox and in the library. The script really runs,
but on a copy of the open timeline. Before each test, the page reminds you to save, because **the
tool never saves the project**. If Live Save is on in Resolve, Resolve saves by itself.

1. The checker reads the script again, and a new preview is made. If the preview is incomplete, or
   if one function is not on the reviewed list, nothing runs.
2. The tool reads the project: timelines, bins, clips and settings.
3. It copies the timeline, as `<timeline> TEST <date> <time>`. It confirms that the copy is new, is
   the same as the original, and is the current timeline. If not, it stops.
4. The script runs. Before each change, the tool confirms that the project and the copy are still
   the current ones, and that the change is on the copy.
5. It always goes back to the original timeline, then reads the project again and compares.

Before step 1, the tool asks Ollama to unload its models, whatever keep-alive is set: on an 8 GB
Mac, a loaded model can make Resolve very slow. The next request loads them again. If less than 20%
of the memory is still free after a few seconds, the page says so, and you choose to continue or to
stop. If the copy takes more than 15 seconds, the page says that Resolve is still working.

The result says what changed on the copy, whether it matches the preview, what happened to linked
clips, and whether anything changed outside the copy. If the script stopped, took too long or was
cancelled, it says exactly what was done. A change that was sent but never answered is shown as
"RESULT UNKNOWN".

- **The copy stays in the project until you delete it.** Deleting asks for a confirmation. If the
  copy was edited since the test, the tool names the edits and asks again.
- **Cancel** stops the script between two changes and goes back to the original timeline.
- One test runs at a time. Do not touch Resolve during it.
- Stopping the tool with Ctrl+C first goes back to the original. If the tool is killed, the page
  offers **Go back to the original and compare** at the next start.
- A test belongs to the person who started it. A TD also sees it, and can delete its copy.

### Which functions are allowed

A copy does not protect everything. For example, the flags of a timeline clip are shared with its
source clip in the bin. The list is in `script_assistant/testrun_rules.py`:

| Functions | In a test run |
|---|---|
| Timeline: `AddMarker`, `DeleteMarkerAtFrame`, `DeleteMarkersByColor`, `DeleteMarkerByCustomData`, `UpdateMarkerCustomData`, `AddTrack`, `DeleteTrack`, `SetTrackName`, `SetTrackEnable`, `SetTrackLock`, `DeleteClips` without ripple, `DeleteGaps`, `MoveItems` | Allowed |
| Timeline clip: the same five marker functions, `SetClipEnabled`, `SetClipColor`, `ClearClipColor`, `SetProperties`, `SetFades`, `SetStart`, `SetEnd`, `SetLeftOffset`, `SetRightOffset`, `SetPosition` | Allowed |
| `MediaPool.AppendToTimeline` | Allowed |
| `DeleteClips` with `rippleDelete` | Refused: not tested yet. The message says so |
| `SetClipsLinked` | Refused: the video clip also lost its `PitchCorrection` speed value, for a reason that is not known |
| `scriptapp("Resolve")`, exactly | Allowed: it gives the script the same protected stand-in as the preview, never Resolve itself. Any other form is refused |
| Flags, and others shared with the source clip | Always refused |
| Bins, source clips, settings, projects, and any switch of timeline, project or database | Always refused |
| Anything else | Refused: not reviewed |

The live tests were made on 2026-12-23 with Resolve 21.2.1, on one small timeline. Each function
was tried with one or two sets of values, not all of them. Only `RotationAngle`, `AudioVolume` and
Voice Isolation were tried for `SetProperties`. Every test run is still compared, so another effect
would be shown. When a clip with linked audio was moved or trimmed, its audio followed. When it was
deleted, alone or with its track, its audio stayed on the timeline: the preview warns about it.

A function is proven by a live test, one at a time:

```bash
python3 -m evaluation.live_test_run
```

Without a name, this lists the steps and touches nothing. With the name of a step, **it really
changes the open project**, only if it is named exactly `PREVIEW_TEST`: it adds a copy, runs one
small script on it, compares, and deletes the copy. The result is then written by hand in
`testrun_rules.py`.

### What the comparison does not see

- What Resolve's functions cannot read, such as the content of grades and Fusion compositions. An
  edit of a grade on the copy is not noticed before its deletion.
- Resolve gives some values only while a timeline is open, such as Voice Isolation. The copy is
  therefore compared open with open, or closed with closed. After a script that was stopped, only
  closed readings exist, and these values are not compared. The result says so.
- Another person who works in the same project: see "Later" in [SPEC.md](SPEC.md).

While the copy exists, Resolve counts more uses of its source clips. This is expected, and the result
says so. After the deletion, the tool checks that the counts went back, and puts the playhead back.
If the playhead was after the last image, it goes to the last image, which is normal.

Only `script_assistant/station.py` gives the rest of the tool access to Resolve, so that this part
can later move to a helper on each station.

## Real runs

The three functions below were proven on 2026-12-23, with Resolve 21.2.1, in one small project: 5
subclips from a camera file whose timecode does not start at zero, a 55 fps file, a 23.976 fps file and
a WAV, on a timeline of 24 fps. A person checked the pictures, and the undo was clean. The page itself
was only tried with a fake Resolve.

**Run for real**, in the library only, runs the current approved version on the open project. Both
roles can use it. It is only for scripts that ADD things, and nothing else:

| Function | Rule |
|---|---|
| `MediaPool.AddSubFolder` | A new bin |
| `MediaPool.SetCurrentFolder` | Only to open that new bin |
| `MediaStorage.AddItemListToMediaPool` | Only subclips, only in that new bin. The file path must be exactly what Resolve gave for a clip that is already in the project, never text from the script |

1. The tool makes a new preview. It must be complete, and use only these functions.
2. The page shows the project, the timeline, the new bin, every subclip with its source timecode, and
   every clip that will NOT be included, with the reason. The count of these is at the top, and
   multicam clips come first.
3. You confirm, and say that the project is saved. **The tool never saves the project.**
4. The preview is made again. If anything is different from what you confirmed, nothing runs.
5. The script runs. Then the tool opens the earlier bin again, reads the whole project, and compares.
   Anything more than the new bin and its subclips is a red warning.

- **Cancel** stops between two additions. The page then lists what was added.
- **Undo** asks for a confirmation. It removes only the subclips of this run, found by their unique
  ID, then the bin if it is empty. It refuses if one of them is used in a timeline, and names it. If
  one was edited since, it shows the edits and asks again. Files on the disk are never touched.
- If the tool was stopped during a run, the page offers to compare first.
- One run or test at a time. A run belongs to the person who started it. A TD also sees it, and can
  undo it.

### The subclip script

`scripts/subclips_in_out.py` makes a subclip of each clip between In and Out of the open timeline, on
every video and audio track, in a new bin named after the timeline. It is not in the library by
itself: see [below](#put-it-in-the-library).

- A clip that crosses In or Out is cut there. Without an In or an Out, the script stops and says so.
- Linked picture and sound from the same file make one subclip. If their lengths differ, it covers
  both.
- The same part of the same file, used twice, makes one subclip. Different parts make several.
- If only the sound of a video file is used, the preview says that the subclip also has the picture.
- Disabled clips and tracks are included.
- Skipped and listed: multicam and compound clips, titles, generators, adjustment clips, stills,
  offline media, speed changes and freeze frames.
- If a clip has another frame rate than the timeline, its part is converted, and a frame that is
  only partly shown is kept.

- **Known limit:** the thumbnails that Resolve gives to scripts can show "Media Offline" for a
  subclip. The subclip still plays normally on a timeline.

### Put it in the library

This works for any script that a person wrote.

1. As Assistant, write a request that says what the script does, then click **Cancel** while the model
   works. Click **Send to TD without a script**.
2. As TD, open the request in the inbox, click **Write a script**, paste the code, then click **Save
   and preview**. For the subclip script, a timeline with an In and an Out must be open.
3. Write the name and the two descriptions, then click **Approve**.

If the model finished before the cancel, send its script anyway. The TD then opens the code, clicks
**Edit the code**, and replaces all of it.

### Prove it in Resolve

```bash
python3 -m evaluation.live_real_run
```

Without a name, this lists the steps and touches nothing. The step `read` changes nothing. The others
**really change the open project**, only if it is named exactly `PREVIEW_TEST`. The result is then
written by hand in `script_assistant/realrun_rules.py`.

The comparison checks names, timecodes and lengths. It cannot compare pictures: a person must look.

## Handoff

For the person who works on the main web UI, postflow. The contract is
[docs/POSTFLOW.md](docs/POSTFLOW.md): it says everything that postflow must send and receive.

### What works

- From a request in French or English to a checked script, its preview, and the TD's decision.
- The library, with its versions, and a search in both languages.
- Test runs on a copy of the timeline: 29 functions, tested live in one small project.
- Real runs of approved scripts that only add subclips in a new bin, with Undo: tested live from the
  command line in one small project.
- The mode "postflow": signed requests, roles, `station`, its look, and the care for the server. **Only
  tested with a fake postflow, a fake model and a fake Resolve** (`tests/fake_postflow.py`).

### What is left

- Build the side of postflow, then try the two together: see [TESTING.md](TESTING.md#with-postflow).
- Try the real runs on the page with the real Resolve, then the other open lines of
  [TESTING.md](TESTING.md).
- Put the subclip script [in the library](#put-it-in-the-library). The library is in the local
  database, not in Git.
- A helper on each computer, so that everyone can use their own Resolve: part 2 in [SPEC.md](SPEC.md).
- Forms for the values of a script: see "Later" in [SPEC.md](SPEC.md).

### Start it

Do the [set up](#set-up), then:

```bash
python3 -m script_assistant index
```

```bash
python3 -m script_assistant
```

It needs Python 3.9 and no package. Resolve must be open, with **External scripting** set to **Local**
in its preferences. Ollama must run, with the models of `config.json`. Without Ollama, the inbox, the
library and the runs still work, but no script is written.

### Pages

This table is for the tool alone. With postflow, see the [roles](#with-postflow).

| Page | For | Contents |
|---|---|---|
| `/` | Everyone | Requests: write, preview, test on a copy, send to the TD |
| `/inbox` | TD only | Requests to approve, reject or edit |
| `/library` | Everyone | Approved scripts: search, preview, test on a copy, run for real. A TD can also edit and withdraw |
| `/status` | Everyone | Configuration and API index |

The pages call `/api/...`, which answers in JSON. It is only made for these pages, and is not a stable
API. All colors and sizes are in `script_assistant/web/style.css`. With postflow, the pages are shown inside
its own page: `postflow.html` is what it receives, and `postflow.css` replaces `style.css`. The scripts are
the same: `el()` and `$()` in `common.js` add `sa_` to every class and id there.

### Who the user is

`script_assistant/identity.py` is the only module that knows it. Alone, it gives two fixed users, chosen
with a cookie: **anyone can become TD**. With postflow, `script_assistant/postflow.py` checks the
signature first, and nothing that the browser sends can change the name or the role. Each action is
checked on the server.

The server only accepts a local address, and refuses a call that comes from another site. Do not remove
these two protections.

### Known limits

- **Drop frame timecode** was never tested in the real Resolve, only computed and tested in code.
- **Small AI model.** It is chosen for an 8 GB Mac, and often makes mistakes. The checker and the
  preview catch some of them. A person must always compare the preview with the request.
- **Resolve on the same computer only.** The tool controls the Resolve of the computer that runs the
  server, not the one of the person who opens the page. Only `script_assistant/station.py` gives access
  to Resolve, so that this part can move to a helper on each station.
- **Shared projects.** Nothing prevents a run while someone else works in the same project. Do not use
  test runs or real runs there yet.
- Live tests were made in one small project, with one version of Resolve.

## Test

```bash
python3 -m unittest
```

This takes about two minutes. If a Mac goes to sleep during the tests, they wait until it wakes up, and
seem to hang. To avoid this, use `caffeinate -i python3 -m unittest`.

## Layout

| Path | Contents |
|---|---|
| `script_assistant/` | The app: config, server, API index and search, checker, model connection and correction loop, preview, test runs, real runs, TD inbox and library, storage, background work, interface text, web pages |
| `notes/` | One short Markdown file per technical note; copy `TEMPLATE.md` |
| `evaluation/` | Requests to compare models, their results, and the live tests of the preview, of the test runs and of the real runs |
| `scripts/` | Scripts to propose for the library. A TD must still approve them |
| `TESTING.md` | What a person must still try by hand |
| `tests/` | Automated tests |
| `tests/scripts/` | Good and bad scripts for the checker. They are never run. |
