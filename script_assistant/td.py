"""The TD inbox and the script library. The server only translates HTTP to these functions.

Every action of a TD starts with require_td(), so the server refuses an assistant even if the
request does not come from the page. A script only runs for real in a test run, on a copy of the
timeline: see trials.py.

A TD reviews a "candidate": the code sent by the assistant or the current code of a library
script, or the last edit that a TD made of it.
"""

from dataclasses import dataclass, replace
from threading import Lock

from .api_search import shared_words
from .checker import check_script
from .identity import TD, require_td
from .meaning_search import compare
from .named_values import buried_values, describe_values
from .ollama import ModelError
from .page_text import PAGE
from .config import NONE
from .station import Preview, why_not
from .preview_report import view
from .realrun_rules import adds_something
from .refusal import NO_INDEX, Refusal
from .store import CANCELLED, FAILED, RUN_BUSY, SENT, item_text
from .writer import EXAMPLE_PATH

MAX_CODE = 20000  # characters
MAX_NAME = 100
MAX_DESCRIPTION = 500
DECIDED_SHOWN = 200
START_PATH = EXAMPLE_PATH.with_name("start.py")  # to write a script for a request without one
# Less strict than for the example given to the model: a person reads the results.
FOUND, FOUND_WORDS = 0.55, 0.5


@dataclass(frozen=True)
class Candidate:
    """The code that an approval would add to the library."""
    script_id: int  # None if there is no script yet
    original_id: int  # what the assistant sent, or the current version of the library
    preview: object  # the row of the assistant's preview, {"id", "by"}, or None
    text: str  # what the preview is compared with
    request_id: int = None  # one of these two
    item_id: int = None
    draft: object = None
    after: int = 0  # only previews made after this one count

    @property
    def where(self):
        return {"request_id": self.request_id, "item_id": self.item_id}

    @property
    def edited(self):
        return self.draft is not None


class Desk:
    """What the inbox and the library share."""

    def __init__(self, app):
        self.app, self.store = app, app.store
        # Two TDs, or two clicks, cannot both decide on the same candidate.
        self.lock = Lock()
        self.checked = {}

    # --- Looking at a candidate ----------------------------------------------------------

    def _checks(self, script_id):
        """The refusals of the checker now, or None if there is no index to check with."""
        index = self.app.current_index()
        if index is None:
            return None
        key = (script_id, self.app.index_time)  # the code of a script never changes
        if key not in self.checked:
            if len(self.checked) > 200:
                self.checked.clear()
            self.checked[key] = check_script(self.store.script(script_id), index)
        return self.checked[key]

    def _preview_of(self, candidate):
        """(number, who made it) of the last preview of this exact code, or None."""
        if candidate.script_id is None:
            return None
        run = self.store.last_run(candidate.script_id, with_preview=True, after=candidate.after)
        if run:
            return run["preview_id"], run["user_name"]
        return candidate.preview if candidate.script_id == candidate.original_id else None

    def _blocks(self, user, candidate):
        """Why this candidate cannot be approved now, in plain words."""
        text = PAGE[user.language]["blocks"]
        blocks = [text["own_request"]] if self._own(user, candidate) else []
        if candidate.script_id is None:
            return [*blocks, text["no_script"]]
        refusals = self._checks(candidate.script_id)
        if refusals is None:
            blocks.append(text["no_index"])
        elif refusals:
            blocks.append(text["checker"])
        run = self.store.last_run(candidate.script_id)
        found, complete = self._preview_of(candidate), False
        if run and run["status"] in RUN_BUSY:
            blocks.append(text["previewing"])
        elif found is None:
            blocks.append(text["no_preview"])
        else:
            preview = Preview(**self.store.preview(found[0]))
            complete = preview.usable and not preview.incomplete
            if not complete:
                blocks.append(text["incomplete"])
            if preview.sent_changes:
                blocks.append(text["sent_changes"])
        if not self.store.has_opened(candidate.script_id, user.id):
            blocks.append(text["not_opened"])
        why = why_not(self.app.config, user)
        if why and (self.app.config.station == NONE or not complete):
            blocks.append(PAGE[user.language]["errors"][why])
        return blocks

    def _own(self, user, candidate):
        """With postflow, nobody approves what they asked for: not even a boss."""
        if not user.signed or self.app.config.allow_own_approval:
            return False
        return self.store.get(self._origin(candidate))["user_id"] == user.id

    def _view(self, number, by, language, note=""):
        preview = Preview(**self.store.preview(number))
        return {**view(preview, self.app.current_index() or NO_INDEX, language),
                "id": number, "by": by, "note": note}

    def _run_state(self, run, language):
        """What the page says about the last preview that was asked."""
        text = PAGE[language]
        busy = bool(run) and run["status"] in RUN_BUSY
        return {"busy": busy, "progress": text["progress"][run["status"]] if busy else "",
                "problem": self.app.message(run["error"], run["error_detail"], language)
                if run and run["status"] in (FAILED, CANCELLED) else ""}

    def _values(self, script_id, language):
        try:
            return describe_values(self.store.script(script_id), language)
        except SyntaxError:  # an edit that the checker refused
            return []

    def _buried(self, source, language):
        try:
            found = buried_values(source, self.app.current_index() or NO_INDEX)
        except SyntaxError:
            return []
        line = PAGE[language]["line"].lower()
        return [f"{value} ({line} {number})" for number, value in found]

    def _review(self, user, candidate):
        """Everything a TD needs to decide."""
        language, text = user.language, PAGE[user.language]
        # Read before the blocks: if the preview ends in between, the page asks once more.
        run = self.store.last_run(candidate.script_id) if candidate.script_id else None
        result = {
            "script": candidate.script_id, "edited": "", "code": "", "opened": False,
            "original": "", "values": [], "buried": [], "checks": None, "previews": [],
            "blocks": self._blocks(user, candidate), "run": self._run_state(None, language),
            "preview_id": None, "start": "", "two_places": "",
        }
        if candidate.script_id is None:
            result["start"] = START_PATH.read_text(encoding="utf-8")
            return result
        if candidate.edited:
            result["edited"] = text["edited_by"].format(
                name=candidate.draft["editor"], time=candidate.draft["created"][:16])
        result["values"] = self._values(candidate.script_id, language)
        result["buried"] = self._buried(self.store.script(candidate.script_id), language)
        if self.store.has_opened(candidate.script_id, user.id):
            result["opened"] = True
            result["code"] = self.store.script(candidate.script_id)
            if candidate.edited and candidate.original_id:
                result["original"] = self.store.script(candidate.original_id)
        refusals = self._checks(candidate.script_id)
        result["checks"] = None if refusals is None else [
            {"line": refusal.line, "reason": refusal.reason[language],
             "fix": refusal.fix[language]} for refusal in refusals]
        result["run"] = self._run_state(run, language)
        found = self._preview_of(candidate)
        if found:
            result["preview_id"] = found[0]
            result["previews"].append(self._view(*found, language))
        first = candidate.preview
        if first and first != found:  # the assistant's result stays visible beside the TD's
            result["previews"].append(self._view(
                *first, language, text["before_edit"] if candidate.edited else ""))
        if len(result["previews"]) == 2:
            places = [Preview(**self.store.preview(entry["id"])) for entry in result["previews"]]
            if places[0].project_id != places[1].project_id:
                result["two_places"] = text["two_projects"].format(
                    first=places[0].project, second=places[1].project)
            elif not places[0].same_place(places[1]):
                result["two_places"] = text["two_timelines"].format(
                    first=places[0].timeline or text["none"],
                    second=places[1].timeline or text["none"])
        return result

    # --- Actions of a TD on a candidate ----------------------------------------------------

    def _find(self, user, number):
        """The candidate of this request or library script. Raises Refusal."""
        raise NotImplementedError

    def _same(self, user, candidate, values):
        """The page must have shown what the server is about to change."""
        if values.get("script") != candidate.script_id:
            raise Refusal(PAGE[user.language]["bad_state"])

    def open(self, user, number, values):
        """Send the code, and record that this TD has seen this exact code."""
        require_td(user)
        with self.lock:
            candidate = self._find(user, number)
            self._same(user, candidate, values)
            if candidate.script_id is None:
                raise Refusal(PAGE[user.language]["blocks"]["no_script"])
            self.store.open_code(candidate.script_id, user.id)

    def edit(self, user, number, values):
        """Save the code as a new script, then preview it if the checker accepts it."""
        require_td(user)
        code = values.get("code")
        text = PAGE[user.language]
        if not isinstance(code, str) or not code.strip() or len(code) > MAX_CODE:
            raise Refusal(text["bad_code"].format(limit=MAX_CODE), 400)
        code = code.replace("\r\n", "\n").rstrip() + "\n"
        try:
            code.encode("utf-8")
        except UnicodeEncodeError:
            raise Refusal(text["bad_request"], 400) from None
        with self.lock:
            candidate = self._find(user, number)
            self._same(user, candidate, values)
            if candidate.script_id is not None:
                if not self.store.has_opened(candidate.script_id, user.id):
                    raise Refusal(text["blocks"]["not_opened"])
                if self.store.script(candidate.script_id) == code:
                    raise Refusal(text["no_change"])
            script_id = self.store.add_draft(user, code, self._origin(candidate),
                                             **candidate.where)
        if not self._checks(script_id) and self.app.current_index() is not None \
                and not why_not(self.app.config, user):
            self.start_preview(user, script_id, candidate.text)

    def discard(self, user, number, values):
        """Go back to the code before the edits."""
        require_td(user)
        with self.lock:
            candidate = self._find(user, number)
            self._same(user, candidate, values)
            self.store.discard_drafts(**candidate.where)

    def preview(self, user, number, values):
        require_td(user)
        candidate = self._find(user, number)
        self._same(user, candidate, values)
        if candidate.script_id is None:
            raise Refusal(PAGE[user.language]["blocks"]["no_script"])
        if self._checks(candidate.script_id):
            raise Refusal(PAGE[user.language]["blocks"]["checker"])
        self.start_preview(user, candidate.script_id, candidate.text)

    def start_preview(self, user, script_id, text):
        """Preview in the background, unless this user already waits for the same one."""
        self.app.need_station(user)
        by_td = user.role == TD
        with self.lock:
            run = self.store.last_run(script_id, None if by_td else user.id)
            if run and run["status"] in RUN_BUSY:
                return
            number = self.store.add_run(script_id, user, by_td, text)
        self.app.jobs.add_run(number)

    def _test(self, user, candidate, values):
        """Run this code on a copy of the open timeline."""
        self._same(user, candidate, values)
        if candidate.script_id is None:
            raise Refusal(PAGE[user.language]["blocks"]["no_script"])
        self.app.trials.start(user, candidate.script_id, candidate.text, values)

    def _approve(self, user, number, values, comment=""):
        """Check everything again, then add the candidate to the library."""
        text = PAGE[user.language]
        name = self.app.clean_text(user, values.get("name"), "bad_name", 1, MAX_NAME)
        descriptions = {
            key: self.app.clean_text(user, values.get(key, ""), "bad_description", 0,
                                     MAX_DESCRIPTION)
            for key in ("description_fr", "description_en")}
        if not any(descriptions.values()):
            raise Refusal(text["description_needed"], 400)
        with self.lock:
            candidate = self._find(user, number)
            self._same(user, candidate, values)
            blocks = self._blocks(user, candidate)
            if blocks:
                raise Refusal(" ".join([text["blocked"], *blocks]))
            preview_id = self._preview_of(candidate)[0]
            if values.get("preview") != preview_id:  # the page showed another one
                raise Refusal(text["bad_state"])
            index = self.app.current_index()
            return self.store.approve(user, {
                "script_id": candidate.script_id, "preview_id": preview_id, "name": name,
                **descriptions, "edited_by": self._editor(candidate),
                "resolve_version": index.get("resolve_version") or "",
            }, comment=comment, **candidate.where)


class Inbox(Desk):
    """Requests sent by the assistants."""

    def _row(self, user, number):
        row = self.store.get(number) if type(number) is int else None
        if row is None or row["status"] != SENT:
            raise Refusal(PAGE[user.language]["not_found"], 404)
        return row

    def _candidate(self, row, decision=None):
        draft = self.store.draft(
            request_id=row["id"],
            closed="approved" if decision and decision["approved"] else "")
        return Candidate(
            script_id=draft["script_id"] if draft else row["sent_script"],
            original_id=row["sent_script"],
            preview=(row["preview_id"], row["user_name"])
            if row["sent_script"] and row["preview_id"] else None,
            text=row["text"], request_id=row["id"], draft=draft)

    def _find(self, user, number):
        row = self._row(user, number)
        if self.store.decision(number):
            raise Refusal(PAGE[user.language]["already_decided"])
        return self._candidate(row)

    def _origin(self, candidate):
        return candidate.request_id

    def _editor(self, candidate):
        return candidate.draft["editor"] if candidate.draft else ""

    def approve(self, user, number, values):
        require_td(user)
        comment = self.app.clean_text(user, values.get("comment", ""), "bad_comment", 0)
        self._approve(user, number, values, comment)

    def reject(self, user, number, values):
        require_td(user)
        comment = self.app.clean_text(user, values.get("comment"), "comment_needed", 1)
        with self.lock:
            candidate = self._find(user, number)
            self._same(user, candidate, values)
            self.store.reject(number, user, comment)

    def test(self, user, number, values):
        require_td(user)
        self._test(user, self._find(user, number), values)

    def cancel(self, user, number, values):
        require_td(user)
        script_id = self._find(user, number).script_id
        run = self.store.last_run(script_id) if script_id else None
        if run:
            self.app.jobs.cancel_run(run["id"])

    def listing(self, user):
        require_td(user)
        return {
            "to_review": [self._entry(user, row) for row in self.store.inbox(False)],
            "decided": [self._entry(user, row)
                        for row in self.store.inbox(True, DECIDED_SHOWN)],
        }

    def _entry(self, user, row):
        text = PAGE[user.language]
        decision = self.store.decision(row["id"]) if row["approved"] is not None else None
        candidate = self._candidate(row, decision)
        flags = []
        if row["sent_script"] is None:
            flags.append(text["flags"]["none"])
        elif row["matches"] in ("no", "unsure"):
            flags.append(text["flags"][row["matches"]])
        found, place = self._preview_of(candidate), ""
        if found:
            preview = Preview(**self.store.preview(found[0]))
            place = f"{preview.project} · {preview.timeline or text['none']}"
            if preview.incomplete:
                flags.append(text["flags"]["incomplete"])
        elif candidate.script_id:
            flags.append(text["flags"]["no_preview"])
        run = self.store.last_run(candidate.script_id) if candidate.script_id else None
        return {
            "id": row["id"], "text": row["text"], "from": row["user_name"],
            "time": row["sent"][:16], "flags": flags, "place": place,
            "edited": candidate.edited, "busy": bool(run) and run["status"] in RUN_BUSY,
            "label": "" if decision is None else
                     text["decided"]["approved" if decision["approved"] else "rejected"],
        }

    def show(self, user, number):
        require_td(user)
        row = self._row(user, number)
        text = PAGE[user.language]
        decision = self.store.decision(number)
        candidate = self._candidate(row, decision)
        return {
            "id": number, "text": row["text"], "from": row["user_name"],
            "time": row["sent"][:16], "clip": row["clip"], "comment": row["comment"],
            "matches": row["matches"] if row["sent_script"] else None,
            "without_script": row["sent_script"] is None,
            "without_preview": bool(row["sent_script"]) and row["preview_id"] is None,
            **self._review(user, candidate),
            # Here the code shown is the approved one, so the note for the assistant is wrong.
            "decision": decision and {**self.app.decision(user, number, row), "edited": ""},
            "library": {"name": "", "description_fr": "", "description_en": ""},
            "words_only": text["words_only"] if row["words_only"] else "",
            "tests": self.app.trials.listing(user, candidate.script_id, candidate.original_id),
            "can_test": not user.signed and not why_not(self.app.config, user),  # with postflow, only what is approved
        }


class Library(Desk):
    """Approved scripts. Assistants see those that are not withdrawn, and can preview them."""

    def _item(self, user, number):
        """For this page. With postflow, assistants have approved.py instead."""
        if not user.edits_library:
            raise Refusal(PAGE[user.language]["td_only"], 403)
        return self.found(user, number)

    def found(self, user, number):
        item = self.store.item(number) if type(number) is int else None
        if item is None or (item["withdrawn"] and user.role != TD):
            raise Refusal(PAGE[user.language]["item_not_found"], 404)
        return item

    def _candidate(self, item):
        draft = self.store.draft(item_id=item["id"])
        # A script that was withdrawn needs a new preview, so the approved one does not count.
        approved = None if item["withdrawn"] else (item["preview_id"], item["approver"])
        return Candidate(
            script_id=draft["script_id"] if draft else item["script_id"],
            original_id=item["script_id"], preview=approved, text=item["name"],
            item_id=item["id"], draft=draft, after=item["withdrawn_run"])

    def _find(self, user, number):
        return self._candidate(self._item(user, number))

    def _origin(self, candidate):
        return self.store.item(candidate.item_id)["request_id"]

    def _editor(self, candidate):
        return candidate.draft["editor"] if candidate.draft \
            else self.store.item(candidate.item_id)["edited_by"]

    # --- Everyone ------------------------------------------------------------------------

    def listing(self, user, query="", withdrawn=False):
        """The scripts that fit the words or the meaning of the query, best first."""
        if not user.edits_library:
            raise Refusal(PAGE[user.language]["td_only"], 403)
        return self.search(user, query, withdrawn)

    def search(self, user, query="", withdrawn=False):
        items = self.store.items(withdrawn and user.role == TD)
        query, by_meaning = query.strip()[:MAX_NAME], True
        if query:
            items, by_meaning = self._search(query, items)
        return {"by_meaning": by_meaning, "items": [
            {"id": item["id"], "name": item["name"],
             "description": self._description(item, user.language),
             "time": item["approved"][:10], "withdrawn": bool(item["withdrawn"]),
             "draft": user.role == TD and self.store.draft(item_id=item["id"]) is not None}
            for item in items]}

    def _search(self, query, items):
        texts = [item_text(item) for item in items]
        words = [shared_words(query, text) for text in texts]
        try:
            if self.app.jobs.busy:  # Ollama is writing: the search would wait for its answer
                raise ModelError("model_slow")
            closeness, by_meaning = compare(self.app.config, query, texts), True
        except ModelError:
            closeness, by_meaning = [0] * len(items), False
        found = [position for position in range(len(items))
                 if words[position] >= FOUND_WORDS or closeness[position] >= FOUND]
        found.sort(key=lambda position: -(words[position] + closeness[position]))
        return [items[position] for position in found], by_meaning

    @staticmethod
    def _description(item, language):
        other = "en" if language == "fr" else "fr"
        return item[f"description_{language}"] or item[f"description_{other}"]

    def about(self, user, item):
        """What everyone can read: never the code. The last preview is the user's own."""
        language = user.language
        run = self.store.last_run(item["script_id"], user.id)
        mine = self.store.last_run(item["script_id"], user.id, with_preview=True)
        return {
            "id": item["id"], "name": item["name"], "author": item["author"],
            "description": self._description(item, language), "number": item["number"],
            "edited_by": item["edited_by"], "approver": item["approver"],
            "time": item["approved"][:16],
            "values": self._values(item["script_id"], language),
            "run": self._run_state(run, language),
            "preview": self._view(mine["preview_id"], user.name, language) if mine else None,
        }

    def show(self, user, number):
        item = self._item(user, number)
        language, text = user.language, PAGE[user.language]
        result = {
            **self.about(user, item),
            "resolve_version": item["resolve_version"] or text["version_unknown"],
            "script": item["script_id"], "can_test_edit": not user.signed,
            "withdrawn": "",
            "versions": [{
                "number": version["number"], "name": version["name"],
                "description": self._description(version, language),
                "time": version["approved"][:16], "approver": version["approver"],
                "edited_by": version["edited_by"], "script": version["script_id"],
                "resolve_version": version["resolve_version"] or text["version_unknown"],
                "current": version["id"] == item["version_id"],
            } for version in self.store.versions(item["id"])],
            "review": None,
            "tests": self.app.trials.listing(user, item["script_id"], *(
                [self._candidate(item).script_id] if user.role == TD else [])),
            "reals": self.app.reals.listing(user, item["id"]),
            "can_run": not item["withdrawn"] and adds_something(item["source"]),
            "station": not why_not(self.app.config, user),
        }
        if item["withdrawn"]:
            result["withdrawn"] = text["withdrawn_by"].format(
                name=item["withdrawn_by"], time=item["withdrawn"][:16])
        if user.role == TD:
            result["review"] = {
                **self._review(user, self._candidate(item)),
                "library": {key: item[key]
                            for key in ("name", "description_fr", "description_en")}}
        return result

    def code(self, user, number, values):
        """The code of one version. For a TD, this counts as having opened it."""
        item = self._item(user, number)
        script_id = values.get("script")
        if script_id not in [version["script_id"]
                             for version in self.store.versions(item["id"])]:
            raise Refusal(PAGE[user.language]["not_found"], 404)
        if user.role == TD:
            self.store.open_code(script_id, user.id)
        return {"code": self.store.script(script_id)}

    def try_out(self, user, number, values):
        """Preview the current version in the project that is open now."""
        item = self._item(user, number)
        if values.get("script") != item["script_id"]:
            raise Refusal(PAGE[user.language]["bad_state"])
        self.start_preview(user, item["script_id"], item["name"])

    def test(self, user, number, values):
        """The current version. A TD can also test the edit that is not approved yet."""
        item = self._item(user, number)
        candidate = self._candidate(item)
        if user.role != TD or values.get("script") == item["script_id"]:
            if item["withdrawn"]:
                raise Refusal(PAGE[user.language]["bad_state"])
            candidate = replace(candidate, script_id=item["script_id"])
        self._test(user, candidate, values)

    def run(self, user, number, values):
        """Prepare a real run: only of the current approved version, never of an edit."""
        item = self._item(user, number)
        if item["withdrawn"] or values.get("script") != item["script_id"]:
            raise Refusal(PAGE[user.language]["bad_state"])
        self.app.reals.start(user, item)

    def cancel(self, user, number, values):
        """Stop the preview that this user, or for an edit a TD, waits for."""
        item = self._item(user, number)
        runs = [self.store.last_run(item["script_id"], user.id)]
        if user.role == TD:
            runs.append(self.store.last_run(self._candidate(item).script_id))
        for run in runs:
            if run and run["status"] in RUN_BUSY:
                self.app.jobs.cancel_run(run["id"])

    # --- TD only -------------------------------------------------------------------------

    def approve(self, user, number, values):
        """A new version of an edited script, or a withdrawn script that comes back."""
        require_td(user)
        candidate = self._find(user, number)
        if not candidate.edited and not self._item(user, number)["withdrawn"]:
            raise Refusal(PAGE[user.language]["no_change"])
        self._approve(user, number, values)

    def withdraw(self, user, number, values):
        require_td(user)
        self._item(user, number)
        with self.lock:
            if not self.store.withdraw(number, user):
                raise Refusal(PAGE[user.language]["bad_state"])
