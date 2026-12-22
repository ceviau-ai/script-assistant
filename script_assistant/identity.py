"""Who is using the page: name, role and language.

Development only: there is one fixed user and no login. This is the only module that knows
who the user is, so the main web UI can replace it. It must keep current_user(), and
remember_language() if the page still offers its own language switch.
"""

from dataclasses import dataclass
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs

from .config import LANGUAGES

ASSISTANT, TD = "assistant", "td"
COOKIE = "script_assistant_language"


@dataclass(frozen=True)
class User:
    id: str  # what requests are saved under; it must never change for a person
    name: str
    role: str  # ASSISTANT or TD
    language: str  # one of config.LANGUAGES


def current_user(config, headers, query=""):
    """headers and query are those of the HTTP request."""
    return User("dev", "Dev", ASSISTANT, _language(config, headers, query))


def _language(config, headers, query):
    asked = parse_qs(query).get("lang", [""])[0]
    try:
        cookie = SimpleCookie(headers.get("Cookie", ""))
        saved = cookie[COOKIE].value if COOKIE in cookie else ""
    except CookieError:
        saved = ""
    return next((lang for lang in (asked, saved) if lang in LANGUAGES), config.language)


def remember_language(language):
    """The value of a Set-Cookie header."""
    return f"{COOKIE}={language}; Path=/; Max-Age=31536000; SameSite=Strict; HttpOnly"
