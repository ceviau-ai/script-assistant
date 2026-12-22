# Script Assistant

Describe a DaVinci Resolve task in plain French or English. The tool drafts a
Python script, checks it, previews it, and sends it to a technical director for
approval. Everything runs locally. See [SPEC.md](SPEC.md) for the full design.

**Status: step 1 of 8.** The app starts and shows whether its configuration is
complete. It does not index documentation, write scripts or talk to Resolve yet.

## Requirements

- Python 3.9 or later. There are no packages to install.
- DaVinci Resolve, for its API documentation (from step 2)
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
| `ollama_url` | Address of Ollama |
| `ollama_model` | Model name; can stay empty until step 4 |

Relative paths start at the folder that contains `config.json`.

## Run

```bash
python3 -m script_assistant
```

Open the address it prints. Press Ctrl+C to stop.

## Test

```bash
python3 -m unittest
```

## Layout

| Path | Contents |
|---|---|
| `script_assistant/` | The app: config, server, interface text, web page |
| `notes/` | One short Markdown file per technical note; copy `TEMPLATE.md` |
| `tests/` | Automated tests |
