"""Give Resolve room before a test run.

On an 8 GB Mac, the writing model and Resolve do not fit together. With the model still loaded,
copying a small timeline once took more than three minutes, instead of two seconds.
"""

import subprocess
import sys
import time

from .cancel import check
from .ollama import ModelError, unload

LOW = 20  # percent of free memory. Resolve was very slow at 9, and normal from 32
SETTLE = 8  # seconds for the system to get the memory back


def free_percent():
    """The free memory of this computer in percent, as macOS counts it, or None if not known."""
    if sys.platform != "darwin":
        return None
    try:
        answer = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.memorystatus_level"],
                                capture_output=True, text=True, timeout=5, check=True)
        return int(answer.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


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
