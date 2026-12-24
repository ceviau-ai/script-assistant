"""Give Resolve room before a test run.

On an 8 GB Mac, the writing model and Resolve do not fit together. With the model still loaded,
copying a small timeline once took more than three minutes, instead of two seconds.
"""

import subprocess
import sys
import time

from .cancel import check
from .ollama import ModelError, loaded_models, model_sizes, unload

LOW = 20  # percent of free memory. Resolve was very slow at 9, and normal from 32
NEEDED = 1.5  # times the size of the model's file. Measured: 3.6 GB in use, for 2.5 GB
SETTLE = 8  # seconds for the system to get the memory back


def free_percent():
    """The free memory of this computer in percent, as macOS counts it, or None if not known."""
    return _system("kern.memorystatus_level")


def total_memory():
    """In bytes, or None if not known."""
    return _system("hw.memsize")


def _system(name):
    if sys.platform != "darwin":
        return None
    try:
        answer = subprocess.run(["/usr/sbin/sysctl", "-n", name],
                                capture_output=True, text=True, timeout=5, check=True)
        return int(answer.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def room_for_model(config, settle=SETTLE):
    """Before the model starts on a server that also does other work. Raises ModelError.

    If the memory is not known, or Ollama does not answer, nothing is stopped here.
    """
    try:
        name, loaded = config.ollama_model, loaded_models(config)
        size = next((size for model, size in model_sizes(config).items()
                     if model in (name, f"{name}:latest")), None)
    except ModelError:
        return  # the model itself will say it
    if not size or {name, f"{name}:latest"} & set(loaded):
        return
    end = time.monotonic() + settle
    while True:
        check()
        percent, total = free_percent(), total_memory()
        if percent is None or total is None:
            return
        free = total * percent / 100
        if free >= size * NEEDED:
            return
        if time.monotonic() > end:
            raise ModelError("model_no_memory",
                             f"{free / 1e9:.1f} GB < {size * NEEDED / 1e9:.1f} GB")
        time.sleep(0.5)


def make_room(config, settle=SETTLE):
    """Unload the models of this tool. Return the free memory in percent if it is low, or None."""
    try:
        unload(config)
    except ModelError:
        pass  # Ollama is closed, or does not answer: only the free memory matters
    end = time.monotonic() + settle
    while True:
        check()
        free = free_percent()
        if free is None or free >= LOW:
            return None
        if time.monotonic() > end:
            return free
        time.sleep(0.5)
