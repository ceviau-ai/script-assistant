"""Who is using the page: name, role and language.

Development only: there are two fixed users and no login, so anyone at this computer can
become the TD. This is the only module that knows who the user is, so the main web UI can
replace it. It must keep current_user(), and remember_language() and remember_role() if the
page still offers its own switches. With a real login, remember_role() must go.
"""

from dataclasses import dataclass
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs

from .config import LANGUAGES

ASSISTANT, TD = "assistant", "td"
COOKIE = "script_assistant_language"
ROLE_COOKIE = "script_assistant_role"


@dataclass(frozen=True)
class User:
    id: str  # what requests are saved under; it must never change for a person
    name: str
    role: str  # ASSISTANT or TD
    language: str  # one of config.LANGUAGES


USERS = {ASSISTANT: ("dev", "Dev"), TD: ("dev-td", "Dev TD")}


def current_user(config, headers, query=""):
    """headers and query are those of the HTTP request."""
    role = _cookie(headers, ROLE_COOKIE)
    if role not in USERS:
        role = ASSISTANT
    return User(*USERS[role], role, _language(config, headers, query))


def _cookie(headers, name):
    try:
        cookie = SimpleCookie(headers.get("Cookie", ""))
        return cookie[name].value if name in cookie else ""
    except CookieError:
        return ""


def _language(config, headers, query):
    asked = parse_qs(query).get("lang", [""])[0]
    return next((lang for lang in (asked, _cookie(headers, COOKIE)) if lang in LANGUAGES), config.language)


def remember_language(language):
    """The value of a Set-Cookie header."""
    return f"{COOKIE}={language}; Path=/; Max-Age=31536000; SameSite=Strict; HttpOnly"


def remember_role(role):
    """The value of a Set-Cookie header. Development only."""
    return f"{ROLE_COOKIE}={role}; Path=/; SameSite=Strict; HttpOnly"
