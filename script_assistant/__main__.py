"""Command line.

python3 -m script_assistant                   start the web page
python3 -m script_assistant index             build or rebuild the API index
python3 -m script_assistant search "request"  search the API index
python3 -m script_assistant check script.py   check a script, without running it
python3 -m script_assistant write "request"   ask the model for a script, and check it
python3 -m script_assistant secret            make the secret shared with postflow
python3 -m script_assistant backup FOLDER     make a checked copy of data/, also while it runs
python3 -m script_assistant preview script.py --request "..."
                                              show what a script would really change in the
                                              open project, without changing anything
"""

import argparse
import sys
from pathlib import Path

from .api_docs import DocsError
from .api_index import (
    INDEX_NAME, REPORT_NAME, create_index, find_disagreements, index_state, load_index,
)
from .api_search import search
from .backup import BackupError, backup
from .checker import check_script
from .config import LOCAL, ConfigError, load_config
from .i18n import TEXT
from .meaning_search import find_functions
from .ollama import ModelError
from .memory import make_room
from .page_text import PAGE
from .postflow import make_secret
from .station import run_preview
from .preview_report import make_report
from .server import create_server
from .store import StoreError
from .writer import ACCEPTED, MAX_ATTEMPTS, QUESTION, write_script


def main():
    parser = argparse.ArgumentParser(prog="script_assistant")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("index", help="build or rebuild the API index")
    search_parser = commands.add_parser("search", help="search the API index")
    search_parser.add_argument("request", nargs="+")
    search_parser.add_argument("--limit", type=int, default=8)
    check_parser = commands.add_parser("check", help="check scripts, without running them")
    check_parser.add_argument("scripts", nargs="+", type=Path)
    write_parser = commands.add_parser("write", help="write a script and check it; never run it")
    write_parser.add_argument("request", nargs="+")
    write_parser.add_argument("--clip", choices=("bin", "timeline"),
                              help="what \"clip\" means in the request")
    commands.add_parser("secret", help="make the secret shared with postflow, if there is none")
    backup_parser = commands.add_parser("backup", help="make a checked copy of data/")
    backup_parser.add_argument("folder", type=Path, help="a folder that exists, on another disk")
    preview_parser = commands.add_parser(
        "preview", help="show what a script would change in Resolve, without changing anything")
    preview_parser.add_argument("script", type=Path)
    preview_parser.add_argument("--request", required=True, help="what was asked, shown beside")
    preview_parser.add_argument("--limit", type=float, help="seconds")
    preview_parser.add_argument("--all", action="store_true", help="list every object")
    options = parser.parse_args()

    try:
        config = load_config()
    except ConfigError as error:
        sys.exit(f"Config error: {error}")

    if options.command == "secret":
        run_secret(config)
    elif options.command == "backup":
        run_backup(config, options.folder)
    elif options.command == "index":
        run_index(config)
    elif options.command == "search":
        run_search(config, " ".join(options.request), max(1, options.limit))
    elif options.command == "check":
        run_check(config, options.scripts)
    elif options.command == "write":
        run_write(config, " ".join(options.request), options.clip)
    elif options.command == "preview":
        run_preview_command(config, options)
    else:
        run_server(config)


def run_secret(config):
    """The secret itself is never shown."""
    try:
        make_secret(config.postflow_secret_path)
    except ConfigError as error:
        sys.exit(str(error))
    print(f"Made: {config.postflow_secret_path}\nOnly this account can read it. Postflow must read "
          "the same file. Never copy it in Git, a message or a page.")


def run_backup(config, folder):
    """Exit with 1 if the copy is not good."""
    try:
        place, rows = backup(config, folder)
    except BackupError as error:
        sys.exit(f"BACKUP FAILED: {error}")
    print(f"Backup: {place}\nChecked: {rows.get('requests', 0)} requests, "
          f"{rows.get('scripts', 0)} scripts, {rows.get('items', 0)} in the library.")


def run_index(config):
    try:
        index = create_index(config)
    except DocsError as error:
        sys.exit(f"Index error: {error}")
    for warning in index["warnings"]:
        print(f"Warning: {warning}")
    print(
        f"{len(index['functions'])} functions indexed, "
        f"Resolve {index['resolve_version'] or 'version unknown'}, "
        f"{len(find_disagreements(index))} disagreements between the files."
    )
    print(f"Index:  {config.data_dir / INDEX_NAME}")
    print(f"Report: {config.data_dir / REPORT_NAME}")


def run_search(config, request, limit):
    index = load_index(config)
    state = index_state(config, index)
    if state == "missing":
        sys.exit("No API index yet. Run: python3 -m script_assistant index")
    if state == "outdated":
        print("Resolve or its documentation has changed. Rebuild the index to be sure.\n")
    scores = {id(function): score
              for score, function in search(index, request, len(index["functions"]))}
    found, by_meaning = find_functions(config, index, request)
    if not by_meaning:
        print(TEXT[config.language]["words_only"], file=sys.stderr)
    results = [(scores.get(id(function), 0), function) for function in found[:limit]]
    if not results:
        print("Nothing found.")
    for score, function in results:
        print(f"{function['object']}.{function['name']}  [{function['status']}, word score {score:g}]")
        for signature in function["signatures"]:
            print(f"    {signature['text']}  ({signature['source']}, {signature['status']})")
            if signature["description"]:
                print(f"        {signature['description']}")
        if function["notes"]:
            print(f"    README notes: {', '.join(function['notes'])}")


def run_check(config, paths):
    """Print every refusal in both languages. Exit with 1 if any script is refused."""
    index = load_index(config)
    state = index_state(config, index)
    if state == "missing":
        sys.exit("No API index yet. Run: python3 -m script_assistant index")
    if state == "outdated":
        print("Resolve or its documentation has changed. Rebuild the index to be sure.\n")
    refused = False
    for path in paths:
        try:
            source = path.read_bytes()
        except OSError as error:
            sys.exit(f"Cannot read {path}: {error.strerror}")
        refusals = check_script(source, index)
        refused = refused or bool(refusals)
        print(f"{path}: " + (f"REFUSÉ / REFUSED ({len(refusals)})" if refusals else "OK"))
        for refusal in refusals:
            print(f"\n  Ligne / Line {refusal.line}  [{refusal.rule}]")
            for language in ("fr", "en"):
                print(f"    {language.upper()}  {refusal.reason[language]}")
                print(f"        -> {refusal.fix[language]}")
        print()
    if refused:
        sys.exit(1)


def run_write(config, request, clip=None):
    """The script goes to the standard output, everything else to the error output.

    A refused script is never printed. Exit with 1 if there is none to use, and with 2 if
    the "clip" question has no answer.
    """
    def say(message=""):
        print(message, file=sys.stderr, flush=True)

    text = TEXT[config.language]
    index = load_index(config)
    state = index_state(config, index)
    if state == "missing":
        sys.exit("No API index yet. Run: python3 -m script_assistant index")
    if state == "outdated":
        say("Resolve or its documentation has changed. Rebuild the index to be sure.\n")
    try:
        result = write_script(config, index, request, clip)
        if result.status == QUESTION:
            say(text["clip_question"])
            if sys.stdin.isatty():
                while clip not in ("bin", "timeline"):
                    say("bin / timeline ?")
                    clip = input().strip().lower()
                result = write_script(config, index, request, clip)
            else:
                say("--clip bin / --clip timeline")
                sys.exit(2)
    except ModelError as error:
        sys.exit(text[error.key] + (f" ({error.detail})" if error.detail else ""))
    except (EOFError, KeyboardInterrupt):
        sys.exit(2)

    if not result.by_meaning:
        say(text["words_only"])
    say(text[result.status].format(attempts=len(result.attempts), limit=MAX_ATTEMPTS))
    if result.status == ACCEPTED:
        say()
        print(result.script)
        return
    say("\n" + text["last_problems"])
    for problem in result.attempts[-1].problems:
        say(f"- [{problem.rule}] {problem.reason[config.language]}")
    sys.exit(1)


def run_preview_command(config, options):
    """Exit with 1 if the preview is incomplete, so it must not be approved."""
    if config.station != LOCAL:
        sys.exit(PAGE[config.language]["errors"]["station_none"])
    index = load_index(config)
    state = index_state(config, index)
    if state == "missing":
        sys.exit("No API index yet. Run: python3 -m script_assistant index")
    if state == "outdated":
        print("Resolve or its documentation has changed. Rebuild the index to be sure.\n")
    try:
        source = options.script.read_bytes()
    except OSError as error:
        sys.exit(f"Cannot read {options.script}: {error.strerror}")
    make_room(config)
    preview = run_preview(config, index, source, options.request,
                          None if options.limit is None else max(1, options.limit))
    print(make_report(preview, index, config.language, options.all))
    if preview.incomplete:
        sys.exit(1)


def run_server(config):
    try:
        server = create_server(config)
    except (ConfigError, StoreError) as error:
        sys.exit(f"Cannot start: {error}")
    except OSError as error:
        sys.exit(f"Cannot start on {config.host}:{config.port}: {error}")

    place = f"http://{config.host}:{config.port}{config.base_address}"
    print(f"Script Assistant: only through postflow, behind {place} (Ctrl+C to stop)"
          if config.postflow else f"Script Assistant: {place} (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        if server.assistant.jobs.testing:
            print("\nA test is running: going back to the original timeline first.", flush=True)
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
