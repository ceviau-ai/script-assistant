"""Talk to the local Ollama server. It is only asked to answer, never to download."""

import json
from dataclasses import dataclass
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

CONTEXT = 8192  # tokens for the prompt and the answer; fits an 8 GB Mac
MAX_ANSWER = 2000  # tokens; stops a model that repeats itself without end
TEMPERATURE = 0.2
TIMEOUT = 600  # seconds, for a slow machine that must first load the model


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
    body = json.dumps({
        "model": config.ollama_model,
        "messages": messages,
        "stream": False,
        # Without these two, Ollama silently drops the start of a long prompt.
        "truncate": False,
        "shift": False,
        "options": {
            "num_ctx": CONTEXT, "num_predict": MAX_ANSWER, "temperature": TEMPERATURE,
        },
    }).encode("utf-8")
    request = Request(f"{config.ollama_url}/api/chat", data=body,
                      headers={"Content-Type": "application/json"})
    opener = build_opener(ProxyHandler({}))  # the server is local: never use a proxy
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            answer = json.loads(response.read())
        text = answer["message"]["content"]
        complete = answer.get("done_reason") == "stop"
    except HTTPError as error:
        with error:
            detail = error.read().decode("utf-8", "replace")[:300]
        if error.code == 404:
            raise ModelError("model_missing", config.ollama_model) from None
        raise ModelError("model_failed", detail) from None
    except TimeoutError:
        raise ModelError("model_slow", f"{TIMEOUT} s") from None
    except (URLError, HTTPException, OSError) as error:
        raise ModelError("model_unreachable", config.ollama_url) from error
    except (ValueError, KeyError, TypeError) as error:
        raise ModelError("model_failed", f"unexpected answer: {error}") from None
    if not isinstance(text, str):
        raise ModelError("model_failed", "unexpected answer")
    return Reply(text, complete)
