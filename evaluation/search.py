"""Compare the word search with the combined search, without writing any script.

    python3 -m evaluation.search

search_cases.json lists the functions that each request needs. The search was tuned on
these cases, so this number is flattering: it only shows whether a change breaks something.
"""

import json
from dataclasses import replace
from pathlib import Path

from script_assistant.api_index import load_index
from script_assistant.clip_question import clip_places
from script_assistant.config import load_config
from script_assistant.meaning_search import find_functions
from script_assistant.writer import choose_functions


def main():
    config = load_config()
    index = load_index(config)
    cases = json.loads(
        (Path(__file__).resolve().parent / "search_cases.json").read_text(encoding="utf-8"))
    for title, used in (("words", replace(config, ollama_search_model="")), ("combined", config)):
        complete = 0
        for case in cases:
            request = case["request"]
            places = {case["clip"]} if "clip" in case else clip_places(request) or set()
            found, by_meaning = find_functions(used, index, request)
            if by_meaning != (title == "combined"):
                raise SystemExit("The search by meaning is not available.")
            offered = {f"{f['object']}.{f['name']}"
                       for f in choose_functions(index, request, found, places)}
            missing = [name for name in case["needs"] if name not in offered]
            complete += not missing
            if missing:
                print(f"{title}: {request}\n    missing {', '.join(missing)}")
        print(f"{title}: every needed function offered for {complete} of {len(cases)} requests")


if __name__ == "__main__":
    main()
