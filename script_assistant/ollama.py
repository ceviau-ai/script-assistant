"""Talk to the local Ollama server. It is only asked to answer, never to download."""

import json
import socket
import time
from contextlib import suppress
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from urllib.parse import urlsplit

from .cancel import check, stoppable

CONTEXT = 8192  # tokens for the prompt and the answer; fits an 8 GB Mac
MAX_ANSWER = 2000  # tokens; stops a model that repeats itself without end
TEMPERATURE = 0.2
TIMEOUT = 600  # seconds, for a slow machine that must first load the model
SEARCH_TIMEOUT = 60  # seconds, before falling back to the word search
UNLOAD_TIMEOUT = 10  # seconds for a model to leave the memory
STATUS_TIMEOUT = 3  # seconds, to know if Ollama is running


class ModelError(Exception):
    """The model gave no answer. key is a message in i18n.TEXT."""

    def __init__(self, key, detail=""):
        super().__init__(f"{key}: {detail}" if detail else key)
        self.key = key
        self.detail = detail


@dataclass(frozen=True)
class Reply:
    text: str
    complete: bool  # False if the answer was cut at MAX_ANSWER or at CONTEXT


def chat(config, messages):
    if not config.ollama_model:
        raise ModelError("model_unset")
    answer = _post(config, "/api/chat", config.ollama_model, {
        "messages": messages,
        "stream": False,
        # Without these two, Ollama silently drops the start of a long prompt.
        "truncate": False,
        "shift": False,
        "options": {
            "num_ctx": CONTEXT, "num_predict": MAX_ANSWER, "temperature": TEMPERATURE,
        },
    }, TIMEOUT)
    try:
        text = answer["message"]["content"]
        complete = answer.get("done_reason") == "stop"
    except (KeyError, TypeError, AttributeError) as error:
        raise ModelError("model_failed", f"unexpected answer: {error}") from None
    if not isinstance(text, str):
        raise ModelError("model_failed", "unexpected answer")
    return Reply(text, complete)


def embed(config, texts):
    """Return one list of numbers per text, for the search by meaning."""
    answer = _post(config, "/api/embed", config.ollama_search_model, {
        "input": texts,
        # Free its memory at once: on an 8 GB Mac, the writing model needs it.
        "keep_alive": 0 if len(texts) == 1 else 30,
    }, SEARCH_TIMEOUT)
    try:
        vectors = answer["embeddings"]
        if len(vectors) == len(texts) and all(
                isinstance(value, (int, float)) for vector in vectors for value in vector):
            return vectors
    except (KeyError, TypeError):
        pass
    raise ModelError("model_failed", "unexpected answer")


def installed_models(config):
    """The names that Ollama knows. Raises ModelError."""
    answer = _send(config, "GET", "/api/tags", None, STATUS_TIMEOUT)
    try:
        return [model["name"] for model in answer["models"]]
    except (KeyError, TypeError):
        raise ModelError("model_failed", "unexpected answer") from None


def model_sizes(config):
    """The size in bytes of the file of each installed model. Raises ModelError."""
    answer = _send(config, "GET", "/api/tags", None, STATUS_TIMEOUT)
    try:
        return {model["name"]: int(model["size"]) for model in answer["models"]}
    except (KeyError, TypeError, ValueError):
        raise ModelError("model_failed", "unexpected answer") from None


def loaded_models(config):
    """The names of the models that are in memory now. Raises ModelError."""
    answer = _send(config, "GET", "/api/ps", None, STATUS_TIMEOUT)
    try:
        return [model["name"] for model in answer["models"]]
    except (KeyError, TypeError):
        raise ModelError("model_failed", "unexpected answer") from None


def unload(config, wait=UNLOAD_TIMEOUT):
    """Free the memory of the models of this tool, whatever keep-alive is set in Ollama.

    The next request loads them again. Models that another program uses are left alone.
    Raises ModelError.
    """
    ours = {name if ":" in name else f"{name}:latest"
            for name in (config.ollama_model, config.ollama_search_model) if name}
    loaded = ours & set(loaded_models(config))
    for name in sorted(loaded):  # without a prompt, 0 means: now
        _post(config, "/api/generate", name, {"keep_alive": 0, "stream": False}, wait)
    end = time.monotonic() + wait
    while loaded and ours & set(loaded_models(config)):
        if time.monotonic() > end:
            raise ModelError("model_slow", f"{wait} s")
        check()
        time.sleep(0.2)


def check_model(config):
    """Raises ModelError if Ollama is not running, or does not have the model."""
    if not config.ollama_model:
        raise ModelError("model_unset")
    name = config.ollama_model
    if not {name, f"{name}:latest"} & set(installed_models(config)):
        raise ModelError("model_missing", name)


def _post(config, path, model, values, timeout):
    """Send one request to Ollama and return its answer. Raises ModelError."""
    return _send(config, "POST", path, {"model": model, **values}, timeout)


def _send(config, method, path, values, timeout):
    """http.client never uses a proxy, and gives the socket that a cancel must close."""
    url = urlsplit(config.ollama_url)
    kind = HTTPSConnection if url.scheme == "https" else HTTPConnection
    connection = kind(url.hostname, url.port, timeout=timeout)

    def stop():  # Ollama stops writing when nobody listens any more
        with suppress(OSError):
            opened.shutdown(socket.SHUT_RDWR)

    try:
        connection.connect()
        opened = connection.sock
        with stoppable(stop):
            connection.request(
                method, url.path + path,
                body=None if values is None else json.dumps(values).encode("utf-8"),
                headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            body = response.read()
        if response.status == 404 and values:
            raise ModelError("model_missing", values["model"])
        if response.status != 200:
            raise ModelError("model_failed", body.decode("utf-8", "replace")[:300])
        return json.loads(body)
    except socket.timeout:  # not a TimeoutError before Python 3.10
        raise ModelError("model_slow", f"{timeout} s") from None
    except (HTTPException, OSError) as error:
        raise ModelError("model_unreachable", config.ollama_url) from error
    except ValueError as error:
        raise ModelError("model_failed", f"unexpected answer: {error}") from None
    finally:
        connection.close()
