"""Load and validate the local config file."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.json"
LANGUAGES = ("fr", "en")
NONE, LOCAL, HELPER, DEMO = "none", "local", "helper", "demo"  # where Resolve is: see station.py
ALONE, POSTFLOW = "alone", "postflow"  # who says who the user is: see identity.py


class ConfigError(Exception):
    """The config file is missing or invalid. The message is shown to the user."""


@dataclass(frozen=True)
class Config:
    host: str
    port: int
    language: str
    data_dir: Path
    notes_dir: Path
    resolve_docs_path: Optional[Path]  # None until set
    resolve_app_path: Optional[Path]  # None until set; used to read the version
    ollama_url: str
    ollama_model: str  # empty until set
    ollama_search_model: str  # empty: search by words only
    # The settings below can be left out of the file: the tool then works alone, as before.
    login: str = ALONE
    postflow_secret_path: Optional[Path] = None
    allow_own_approval: bool = False  # with postflow only: approve one's own request
    station: str = LOCAL
    base_address: str = ""  # the start of every address, such as "/script"

    @property
    def postflow(self):
        return self.login == POSTFLOW


KEYS = tuple(Config.__dataclass_fields__)
DEFAULTS = {"login": ALONE, "postflow_secret_path": "data/postflow_secret",
            "allow_own_approval": False, "station": LOCAL,
            "base_address": None}  # None: /script with postflow
MAY_BE_EMPTY = ("base_address", "resolve_docs_path", "resolve_app_path", "ollama_model", "ollama_search_model")


def load_config(path=CONFIG_PATH):
    """Read the config. Relative paths are resolved from the config's folder."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(
            f"{path.name} not found. Copy config.example.json to {path.name} and edit it."
        ) from None
    except (OSError, ValueError) as error:
        raise ConfigError(f"{path.name} cannot be read: {error}") from None

    if not isinstance(raw, dict):
        raise ConfigError(f"{path.name} must contain a JSON object.")

    missing = [key for key in KEYS if key not in raw and key not in DEFAULTS]
    unknown = [key for key in raw if key not in KEYS]
    if missing:
        raise ConfigError(f"Missing settings: {', '.join(missing)}")
    if unknown:
        raise ConfigError(f"Unknown settings: {', '.join(unknown)}")

    raw = {**DEFAULTS, **raw}
    if raw["base_address"] is None:
        raw["base_address"] = "/script" if raw["login"] == POSTFLOW else ""
    port = raw["port"]
    if type(port) is not int or not 1 <= port <= 65535:
        raise ConfigError("port must be a whole number from 1 to 65535.")

    if type(raw["allow_own_approval"]) is not bool:
        raise ConfigError("allow_own_approval must be true or false, without quotes.")

    for key in KEYS:
        if key in ("port", "allow_own_approval"):
            continue
        if not isinstance(raw[key], str):
            raise ConfigError(f"{key} must be text.")
        if not raw[key].strip() and key not in MAY_BE_EMPTY:
            raise ConfigError(f"{key} must not be empty.")

    if raw["language"] not in LANGUAGES:
        raise ConfigError(f"language must be one of: {', '.join(LANGUAGES)}")
    if raw["login"] not in (ALONE, POSTFLOW):
        raise ConfigError(f"login must be one of: {ALONE}, {POSTFLOW}")
    if raw["station"] == HELPER:
        raise ConfigError('station "helper" is reserved for later. Use "local" or "none".')
    if raw["station"] == DEMO and raw["login"] != POSTFLOW:
        raise ConfigError('station "demo" is only for the demo of postflow.')
    if raw["station"] not in (NONE, LOCAL, DEMO):
        raise ConfigError(f"station must be one of: {NONE}, {LOCAL}")
    if not re.fullmatch(r"(/[a-z0-9_-]+)*", raw["base_address"]):
        raise ConfigError('base_address must be empty, or look like "/script", with no / at the end.')
    if not raw["ollama_url"].startswith(("http://", "https://")):
        raise ConfigError("ollama_url must start with http:// or https://")

    def resolve(value):
        value = value.strip()
        if not value:
            return None
        return (path.resolve().parent / Path(value).expanduser()).resolve()

    return Config(
        host=raw["host"],
        port=port,
        language=raw["language"],
        data_dir=resolve(raw["data_dir"]),
        notes_dir=resolve(raw["notes_dir"]),
        resolve_docs_path=resolve(raw["resolve_docs_path"]),
        resolve_app_path=resolve(raw["resolve_app_path"]),
        ollama_url=raw["ollama_url"].rstrip("/"),
        ollama_model=raw["ollama_model"].strip(),
        ollama_search_model=raw["ollama_search_model"].strip(),
        login=raw["login"],
        postflow_secret_path=resolve(raw["postflow_secret_path"]),
        allow_own_approval=raw["allow_own_approval"],
        station=raw["station"],
        base_address=raw["base_address"],
    )
