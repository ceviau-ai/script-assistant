# Script Assistant

Describe a DaVinci Resolve task in plain French or English. The tool drafts a
Python script, checks it, previews it, and sends it to a technical director for
approval. Everything runs locally. See [SPEC.md](SPEC.md) for the full design.

**Status: step 2 of 8.** The app shows whether its configuration is complete, and
indexes and searches the Resolve API documentation. It does not write or check
scripts, or talk to Resolve, yet.

## Requirements

- Python 3.9 or later. There are no packages to install.
- DaVinci Resolve, for its API documentation
- Ollama (from step 4)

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
| `ollama_model` | Model name; can stay empty until step 4 |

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

## Test

```bash
python3 -m unittest
```

## Layout

| Path | Contents |
|---|---|
| `script_assistant/` | The app: config, server, API index and search, interface text, web page |
| `notes/` | One short Markdown file per technical note; copy `TEMPLATE.md` |
| `tests/` | Automated tests |
