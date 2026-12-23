"""Stop work that is waiting for the model or for Resolve.

The work runs inside token.active(). What can block is wrapped in stoppable(stop), where
stop() ends the wait from another thread. Without an active token, nothing changes.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock

_current = ContextVar("cancel_token", default=None)


class Cancelled(Exception):
    pass


class Token:
    def __init__(self):
        self.cancelled = False
        self._stops = []
        self._lock = Lock()

    def cancel(self):
        with self._lock:
            self.cancelled = True
            for stop in self._stops:
                stop()

    def check(self):
        if self.cancelled:
            raise Cancelled

    @contextmanager
    def active(self):
        previous = _current.set(self)
        try:
            yield self
        finally:
            _current.reset(previous)

    @contextmanager
    def _stoppable(self, stop):
        with self._lock:
            self.check()
            self._stops.append(stop)
        try:
            yield
        except Exception:
            self.check()  # the error only comes from the stop
            raise
        finally:
            with self._lock:
                self._stops.remove(stop)
        self.check()


@contextmanager
def stoppable(stop):
    token = _current.get()
    if token is None:
        yield
    else:
        with token._stoppable(stop):
            yield


def check():
    """Raise Cancelled if the work of this thread was cancelled."""
    token = _current.get()
    if token is not None:
        token.check()


@contextmanager
def shielded():
    """Work that must finish even after a cancel: going back to the original timeline."""
    previous = _current.set(None)
    try:
        yield
    finally:
        _current.reset(previous)
