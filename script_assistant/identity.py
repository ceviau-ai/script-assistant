"""Who is using the page: name, role and language.

This is the only module that knows who the user is. There are two ways, chosen by "login" in
config.json:
- "alone": two fixed users and no login, for development. Anyone at this computer can become the
  TD, with current_user(), remember_language() and remember_role().
- "postflow": the main web UI has the login. signed_user() gives the person of a request whose
  signature was checked by postflow.py. No cookie and no address can change it.
"""

from dataclasses import dataclass
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs

from .config import LANGUAGES
from .page_text import PAGE
from .refusal import Refusal

ASSISTANT, TD = "assistant", "td"
COOKIE = "script_assistant_language"
ROLE_COOKIE = "script_assistant_role"


@dataclass(frozen=True)
class User:
    id: str  # what requests are saved under; it must never change for a person
    name: str
    role: str  # ASSISTANT or TD
    language: str  # one of config.LANGUAGES
    job: str = ""  # the role in postflow, or empty when the tool works alone
    local: bool = True  # their browser is on the computer of the server

    @property
    def signed(self):
        """Postflow says who this is. The stricter rules are for these users only."""
        return bool(self.job)

    @property
    def reviews(self):
        """Approvals, library and configuration."""
        return self.role == TD

    @property
    def asks(self):
        """The Script Assistant page. Alone, everyone has it, as before."""
        return not self.job or self.job in ASK_ROLES

    @property
    def edits_library(self):
        """The library page. Alone, an assistant can open it too, without its TD part."""
        return not self.job or self.reviews


ASK_ROLES = ("assistant", "lead", "boss")  # the postflow roles with the Script Assistant page
TD_ROLES = ("td", "boss")  # those that can do what a TD does. Any other role has nothing


def require_td(user):
    if user.role != TD:
        raise Refusal(PAGE[user.language]["td_only"], 403)


def require_asker(user):
    if not user.asks:
        raise Refusal(PAGE[user.language]["not_for_you"], 403)


USERS = {ASSISTANT: ("dev", "Dev"), TD: ("dev-td", "Dev TD")}


def current_user(config, headers, query=""):
    """headers and query are those of the HTTP request."""
    role = _cookie(headers, ROLE_COOKIE)
    if role not in USERS:
        role = ASSISTANT
    return User(*USERS[role], role, _language(config, headers, query))


def signed_user(values):
    """values come from postflow.Gate.check(). The id never meets one of the users above."""
    return User(f"postflow-{values['User']}", values["Name"],
                TD if values["Role"] in TD_ROLES else ASSISTANT, values["Lang"], values["Role"],
                values["Local"] == "1")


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
