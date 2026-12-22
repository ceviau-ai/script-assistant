"""Try the requests of requests.json with the model in config.json, and save the results.

    python3 -m evaluation.run              all requests
    python3 -m evaluation.run fr-1 en-3    only these

Scripts are written and checked, never run. Each model has its own results file. Whether
a script really does what was asked is for a person to say: fill in "does_request" and
"comment" by hand. Trying a request again replaces its earlier result.
"""

import json
import re
import sys
import time
from pathlib import Path

from script_assistant.api_index import index_state, load_index
from script_assistant.config import load_config
from script_assistant.writer import QUESTION, write_script

FOLDER = Path(__file__).resolve().parent


def try_request(config, index, entry):
    """Answer the "clip" question from the entry only if the tool really asks it."""
    started = time.monotonic()
    result = write_script(config, index, entry["request"])
    asked = result.status == QUESTION
    if asked and entry.get("clip"):
        result = write_script(config, index, entry["request"], entry["clip"])
    return {
        "id": entry["id"],
        "language": entry["language"],
        "request": entry["request"],
        "clip_question_asked": asked,
        "clip_answer": entry.get("clip") if asked else None,
        "attempts": len(result.attempts),
        "seconds": round(time.monotonic() - started, 1),
        "checker": result.status,
        "does_request": None,
        "comment": "",
        "script": result.script,
        "refused_attempts": [
            {"seconds": round(attempt.seconds, 1),
             "refusals": [{"line": p.line, "rule": p.rule, "reason": p.reason["en"]}
                          for p in attempt.problems],
             "refused_script": attempt.refused_script}
            for attempt in result.attempts if attempt.problems
        ],
    }


def main():
    config = load_config()
    index = load_index(config)
    if index_state(config, index) != "current":
        sys.exit("The API index is missing or outdated.")
    entries = json.loads((FOLDER / "requests.json").read_text(encoding="utf-8"))
    wanted = sys.argv[1:] or [entry["id"] for entry in entries]
    path = FOLDER / f"results-{re.sub(r'[^a-zA-Z0-9.]+', '-', config.ollama_model)}.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"results": []}
    results = {result["id"]: result for result in saved["results"]}
    for entry in entries:
        if entry["id"] not in wanted:
            continue
        result = results[entry["id"]] = try_request(config, index, entry)
        print(f"{entry['id']}: {result['checker']}, {result['attempts']} attempts, "
              f"{result['seconds']} s", flush=True)
        path.write_text(json.dumps({
            "model": config.ollama_model,
            "resolve_version": index["resolve_version"],
            "results": [results[e["id"]] for e in entries if e["id"] in results],
        }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
