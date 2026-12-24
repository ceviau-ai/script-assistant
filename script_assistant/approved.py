"""The "Approved scripts" list of the Script Assistant page, with postflow.

Assistants and leads can search, preview, run and undo. There is no code and nothing to edit: that
is the library, which stays for the people who approve.
"""

from .identity import require_asker
from .page_text import PAGE
from .realrun_rules import adds_something
from .refusal import Refusal
from .station import why_not
from .store import RUN_BUSY


class Approved:
    def __init__(self, app):
        self.app, self.store, self.library = app, app.store, app.library

    def _item(self, user, number, values=None):
        """The current version. values: the page must have shown this same version."""
        require_asker(user)
        item = self.library.found(user, number)
        if item["withdrawn"]:  # a boss could open it in the library
            raise Refusal(PAGE[user.language]["item_not_found"], 404)
        if values is not None and values.get("script") != item["script_id"]:
            raise Refusal(PAGE[user.language]["bad_state"])
        return item

    def listing(self, user, query=""):
        require_asker(user)
        return self.library.search(user, query)

    def show(self, user, number):
        item = self._item(user, number)
        return {
            **self.library.about(user, item), "script": item["script_id"],
            "reals": self.app.reals.listing(user, item["id"]),
            "can_run": adds_something(item["source"]),
            "station": not why_not(self.app.config, user),
        }

    def try_out(self, user, number, values):
        """Preview it in the project that is open now."""
        item = self._item(user, number, values)
        self.library.start_preview(user, item["script_id"], item["name"])

    def run(self, user, number, values):
        """Make the preview to confirm. Nothing runs before that confirmation."""
        self.app.reals.start(user, self._item(user, number, values))

    def cancel(self, user, number, values):
        run = self.store.last_run(self._item(user, number)["script_id"], user.id)
        if run and run["status"] in RUN_BUSY:
            self.app.jobs.cancel_run(run["id"])
