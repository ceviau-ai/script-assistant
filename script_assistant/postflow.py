"""Postflow mode: the main web UI ("postflow") has the login, and passes each request on, signed.

This module only checks that a request really comes from postflow, unchanged, now, and once.
docs/POSTFLOW.md is the contract: change both together.
"""

import hashlib
import hmac
import os
import re
import secrets
import stat
import time
from threading import Lock
from urllib.parse import quote, unquote

from .config import ConfigError

PREFIX = "x-postflow-"
VERSION = "v1"
SIGNED = ("User", "Name", "Role", "Lang", "Local", "Time", "Nonce")  # in the order of the signature
HEADERS = tuple(f"X-Postflow-{name}" for name in SIGNED + ("Signature",))
ROLES = ("assistant", "lead", "coordinator", "td", "boss", "reception", "freelance")
FORMS = {
    "User": r"[1-9]\d{0,17}", "Name": r"[A-Za-z0-9_.~%-]{1,1000}", "Role": "|".join(ROLES),
    "Lang": "en|fr", "Local": "0|1", "Time": r"\d{1,12}", "Nonce": r"[0-9a-f]{32}",
    "Signature": r"[0-9a-f]{64}",
}
WINDOW = 30  # seconds between the clock of the request and ours
SECRET_FORM = r"[0-9a-f]{64}\n?"  # 32 random bytes, in hex


class BadSignature(Exception):
    """The reason is for the Terminal only. It never contains a signature or the secret."""


def sign(secret, method, path, body, values):
    """values has the names of SIGNED, exactly as they are in the headers."""
    lines = [VERSION, method, path, hashlib.sha256(body).hexdigest(),
             *(values[name] for name in SIGNED)]
    return hmac.new(secret, "\n".join(lines).encode("utf-8"), hashlib.sha256).hexdigest()


def encode_name(name):
    return quote(name, safe="")


class Gate:
    def __init__(self, secret, clock=time.time):
        self.secret, self.clock = secret, clock
        self.start = int(clock())  # the nonces used before are not known any more
        self.used, self.lock = {}, Lock()

    def check(self, method, path, body, headers):
        """Return the values of the headers. Raises BadSignature."""
        given = [name.lower() for name in headers.keys() if name.lower().startswith(PREFIX)]
        if sorted(given) != sorted(name.lower() for name in HEADERS):
            raise BadSignature("a header is missing, repeated or unknown")
        values = {}
        for name, form in FORMS.items():
            values[name] = headers[f"X-Postflow-{name}"]
            if not re.fullmatch(form, values[name], re.ASCII):
                raise BadSignature(f"X-Postflow-{name} does not have the right form")
        # First the signature: nothing else is believed before it.
        if not hmac.compare_digest(sign(self.secret, method, path, body, values),
                                   values["Signature"]):
            raise BadSignature("wrong signature")
        moment, now = int(values["Time"]), self.clock()
        if abs(now - moment) > WINDOW or moment < self.start:
            raise BadSignature("too old, or the clocks are different")
        with self.lock:
            self.used = {nonce: end for nonce, end in self.used.items() if end >= now}
            if values["Nonce"] in self.used:
                raise BadSignature("sent twice")
            self.used[values["Nonce"]] = moment + WINDOW + 1
        try:
            values["Name"] = unquote(values["Name"], errors="strict")
        except UnicodeDecodeError:
            raise BadSignature("X-Postflow-Name is not UTF-8") from None
        return values


def make_secret(path):
    """A new secret in a file that only this account can read. It never replaces a file."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        number = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise ConfigError(f"{path} already exists. Nothing was changed.") from None
    except OSError as error:
        raise ConfigError(f"{path} cannot be made: {error.strerror}") from None
    with os.fdopen(number, "w", encoding="ascii") as file:
        file.write(secrets.token_hex(32) + "\n")


def read_secret(path):
    """Raises ConfigError if it is missing, or if another account could read it."""
    try:
        with open(path, encoding="ascii") as file:
            about = os.fstat(file.fileno())
            text = file.read(200)
    except (OSError, UnicodeDecodeError):
        raise ConfigError(f"The secret of postflow cannot be read: {path}. To make it: "
                          "python3 -m script_assistant secret") from None
    if about.st_uid != os.getuid() or stat.S_IMODE(about.st_mode) & 0o077:
        raise ConfigError(f"Another account could read the secret. Run: chmod 600 '{path}'")
    if not re.fullmatch(SECRET_FORM, text):
        raise ConfigError(f"{path} must contain 64 hexadecimal characters, and nothing else.")
    return bytes.fromhex(text.strip())
