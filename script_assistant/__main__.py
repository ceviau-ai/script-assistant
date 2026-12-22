"""Command line.

python3 -m script_assistant                   start the web page
python3 -m script_assistant index             build or rebuild the API index
python3 -m script_assistant search "request"  search the API index
"""

import argparse
import sys

from .api_docs import DocsError
from .api_index import (
    INDEX_NAME, REPORT_NAME, create_index, find_disagreements, index_state, load_index,
)
from .api_search import search
from .config import ConfigError, load_config
from .server import create_server


def main():
    parser = argparse.ArgumentParser(prog="script_assistant")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("index", help="build or rebuild the API index")
    search_parser = commands.add_parser("search", help="search the API index")
    search_parser.add_argument("request", nargs="+")
    search_parser.add_argument("--limit", type=int, default=8)
    options = parser.parse_args()

    try:
        config = load_config()
    except ConfigError as error:
        sys.exit(f"Config error: {error}")

    if options.command == "index":
        run_index(config)
    elif options.command == "search":
        run_search(config, " ".join(options.request), max(1, options.limit))
    else:
        run_server(config)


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
    results = search(index, request, limit)
    if not results:
        print("Nothing found.")
    for score, function in results:
        print(f"{function['object']}.{function['name']}  [{function['status']}, score {score:g}]")
        for signature in function["signatures"]:
            print(f"    {signature['text']}  ({signature['source']}, {signature['status']})")
            if signature["description"]:
                print(f"        {signature['description']}")
        if function["notes"]:
            print(f"    README notes: {', '.join(function['notes'])}")


def run_server(config):
    try:
        server = create_server(config)
    except OSError as error:
        sys.exit(f"Cannot start on {config.host}:{config.port}: {error}")

    print(f"Script Assistant: http://{config.host}:{config.port} (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
