"""Try a set of requests with the models in config.json, and save the results.

    python3 -m evaluation.run                             requests.json
    python3 -m evaluation.run --set requests-2            requests-2.json
    python3 -m evaluation.run --label new-notes           keep apart from other results
    python3 -m evaluation.run --only fr-1 en-3            only these

Scripts are written and checked, never run. Each model, set and label has its own results
file. Whether a script really does what was asked is for a person to say: fill in
"does_request" and "comment" by hand. A result that was judged is never replaced: use
another label to try the request again.
"""

import argparse
import json
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from script_assistant.api_index import index_state, load_index
from script_assistant.config import load_config
from script_assistant.writer import QUESTION, write_script

FOLDER = Path(__file__).resolve().parent
GB = 1024 ** 3


class MemoryWatch:
    """While open, note the most memory used by Ollama's models, and by its processes."""

    def __init__(self, config):
        self.url = f"{config.ollama_url}/api/ps"
        self.models = {}  # name -> largest size
        self.together = 0  # largest total of the models loaded at the same time
        self.processes = 0
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()

    def watch(self):
        opener = build_opener(ProxyHandler({}))
        while not self.stop.wait(0.5):
            try:
                with opener.open(self.url, timeout=5) as response:
                    loaded = json.loads(response.read())["models"]
                listing = subprocess.run(["ps", "-axo", "rss=,comm="], capture_output=True,
                                         text=True, check=False).stdout
            except (OSError, ValueError, KeyError):
                continue
            for model in loaded:
                self.models[model["name"]] = max(self.models.get(model["name"], 0), model["size"])
            self.together = max(self.together, sum(model["size"] for model in loaded))
            self.processes = max(self.processes, sum(
                int(line.split(None, 1)[0]) * 1024 for line in listing.splitlines()
                if re.search(r"ollama|llama-server", line, re.IGNORECASE)))

    def summary(self):
        return {
            "models_gb": {name: round(size / GB, 2) for name, size in self.models.items()},
            "models_at_once_gb": round(self.together / GB, 2),
            "ollama_processes_gb": round(self.processes / GB, 2),
        }


def try_request(config, index, entry):
    """Answer the "clip" question from the entry only if the tool really asks it."""
    with MemoryWatch(config) as memory:
        started = time.monotonic()
        result = write_script(config, index, entry["request"])
        asked = result.status == QUESTION
        if asked and entry.get("clip"):
            result = write_script(config, index, entry["request"], entry["clip"])
        seconds = time.monotonic() - started
    return {
        "id": entry["id"],
        "language": entry["language"],
        "request": entry["request"],
        "clip_question_asked": asked,
        "clip_answer": entry.get("clip") if asked else None,
        "attempts": len(result.attempts),
        "seconds": round(seconds, 1),
        "memory": memory.summary(),
        "search_by_meaning": result.by_meaning,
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


def results_path(name, model, label):
    parts = ["results", *([name] if name != "requests" else []), model, *([label] if label else [])]
    return FOLDER / (re.sub(r"[^a-zA-Z0-9.]+", "-", "-".join(parts)) + ".json")


def main():
    parser = argparse.ArgumentParser(prog="evaluation.run")
    parser.add_argument("--set", default="requests", help="name of the file of requests")
    parser.add_argument("--label", default="", help="added to the name of the results file")
    parser.add_argument("--only", nargs="+", default=[], help="ids of the requests to try")
    options = parser.parse_args()

    config = load_config()
    index = load_index(config)
    if index_state(config, index) != "current":
        raise SystemExit("The API index is missing or outdated.")
    entries = json.loads((FOLDER / f"{options.set}.json").read_text(encoding="utf-8"))
    path = results_path(options.set, config.ollama_model, options.label)
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"results": []}
    results = {result["id"]: result for result in saved["results"]}
    for entry in entries:
        if options.only and entry["id"] not in options.only:
            continue
        if results.get(entry["id"], {}).get("does_request"):
            print(f"{entry['id']}: already judged, kept. Use another --label to try it again.")
            continue
        result = results[entry["id"]] = try_request(config, index, entry)
        print(f"{entry['id']}: {result['checker']}, {result['attempts']} attempts, "
              f"{result['seconds']} s, {result['memory']}", flush=True)
        path.write_text(json.dumps({
            "model": config.ollama_model,
            "search_model": config.ollama_search_model,
            "resolve_version": index["resolve_version"],
            "results": [results[e["id"]] for e in entries if e["id"] in results],
        }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
