"""What the assistant page can do. The server only translates HTTP to these functions.
The TD inbox and the library are in td.py.

The page writes, previews and sends to the TD. A script only runs for real in a test run, on a
copy of the timeline: see trials.py.
"""

import json
import time
from datetime import datetime
from threading import Lock

from .api_index import INDEX_NAME, index_state, load_index
from .approved import Approved
from .clip_question import BIN, TIMELINE, clip_places
from .config import DEMO
from .i18n import TEXT
from .identity import require_asker
from .jobs import Jobs
from .ollama import ModelError, check_model
from .page_text import PAGE
from .station import Preview, read_place, why_not
from .preview_report import view
from .preview_text import FAILED
from .refusal import MAX_TEXT, NO_INDEX, Refusal
from .request_check import always_refused, split_request
from .store import (
    BUSY, CANCELLED, ERROR, INTERRUPTED, MATCHES, NO_PREVIEW, NOT_POSSIBLE, QUESTION, QUEUED, READY,
    REFUSED, REPLACED, SENT, SEVERAL, WITHOUT_SCRIPT, Store, now,
)
from .realruns import RealRuns
from .td import Inbox, Library
from .trials import Trials
from .writer import MAX_ATTEMPTS


class Assistant:
    """jobs, place and check are only changed by the tests."""

    def __init__(self, config, jobs=Jobs, place=read_place, check=check_model):
        self.config = config
        self.store = Store(config.data_dir)
        self.store.recover()
        self.jobs = jobs(config, self.store)
        self.place, self.check = place, check
        self.resolve_lock = Lock()
        self.index_lock = Lock()
        self.index, self.index_time = None, None
        self.trials, self.reals = Trials(self), RealRuns(self)
        self.inbox, self.library = Inbox(self), Library(self)
        self.approved = Approved(self)

    def close(self):
        self.jobs.close()

    def need_station(self, user):
        """Before anything that uses Resolve. Raises Refusal, with the reason."""
        why = why_not(self.config, user)
        if why:
            raise Refusal(PAGE[user.language]["errors"][why])

    def need_writer(self, user):
        """In a demo there is no model: nothing new is written."""
        if self.config.station == DEMO:
            raise Refusal(PAGE[user.language]["errors"]["station_demo"])

    def _write(self, user, number):
        self.jobs.add(number, why_not(self.config, user))

    # --- Actions --------------------------------------------------------------------

    def create(self, user, values):
        """A new request. With "replaces", it takes the place of one that was not sent."""
        require_asker(user)
        self.need_writer(user)
        text = self.clean_text(user, values.get("text"), "bad_text", 1)
        replaces = values.get("replaces")
        if replaces is not None:
            old = self._get(user, replaces)
            if old["status"] in BUSY:
                raise Refusal(PAGE[user.language]["bad_state"])
        status, error = self._first_status(text), ""
        if len(split_request(text)) > 1:
            status = SEVERAL
        elif always_refused(text):
            status, error = NOT_POSSIBLE, always_refused(text)
        number = self.store.create(user, text, None, status, replaces, error)
        if replaces is not None:
            self.store.move(replaces, [QUESTION, SEVERAL, READY, *WITHOUT_SCRIPT], REPLACED)
        if status == QUEUED:
            self._write(user, number)
        return number

    @staticmethod
    def _first_status(text):
        return QUESTION if clip_places(text) is None else QUEUED

    def try_anyway(self, user, number, values):
        """The words were misunderstood: it is one task, or not an export or a render."""
        status = self._first_status(self._get(user, number)["text"])
        self.need_writer(user)
        self._move(user, number, [SEVERAL, NOT_POSSIBLE], status, error="")
        if status == QUEUED:
            self._write(user, number)

    def answer(self, user, number, values):
        self._get(user, number)
        self.need_writer(user)
        if values.get("clip") not in (BIN, TIMELINE):
            raise Refusal(PAGE[user.language]["bad_request"], 400)
        self._move(user, number, [QUESTION], QUEUED, clip=values["clip"])
        self._write(user, number)

    def cancel(self, user, number, values):
        self._get(user, number)
        self.jobs.cancel(number)

    def preview_again(self, user, number, values):
        self._get(user, number)
        self.need_station(user)
        self._move(user, number, [READY, NO_PREVIEW], QUEUED)
        self.jobs.add(number)

    def test(self, user, number, values):
        """Run the script on a copy of the open timeline."""
        row = self._get(user, number)
        if user.signed:  # only approved scripts, from the library
            raise Refusal(PAGE[user.language]["errors"]["not_approved"], 403)
        script_id = self._tested(row)
        if script_id is None or values.get("preview") != row["preview_id"]:
            raise Refusal(PAGE[user.language]["bad_state"])
        self.trials.start(user, script_id, row["text"], values)

    @staticmethod
    def _tested(row):
        """The script that this request can test, or None."""
        return row["script_id"] if row["status"] == READY else \
            row["sent_script"] if row["status"] == SENT else None

    def send(self, user, number, values):
        """Save the request for the TD, with its script, preview and the user's answer."""
        text = PAGE[user.language]
        row = self._get(user, number)
        comment = self.clean_text(user, values.get("comment", ""), "bad_comment", 0)
        if values.get("without_script") is True:
            self._move(user, number, WITHOUT_SCRIPT, SENT, sent=now(), comment=comment)
            return
        if values.get("without_preview") is True and self._can_send_unpreviewed(user, row):
            self._move(user, number, [NO_PREVIEW], SENT, sent=now(), preview_id=None,
                       sent_script=row["script_id"], comment=comment)
            return
        if row["status"] != READY:
            raise Refusal(text["bad_state"])
        self.need_station(user)
        if values.get("matches") not in MATCHES:
            raise Refusal(text["answer_first"], 400)
        if values.get("preview") != row["preview_id"]:  # the page showed another one
            raise Refusal(text["bad_state"])
        self.trials.not_during_a_test(user)
        self._check_place(user, Preview(**self.store.preview(row["preview_id"])))
        self._move(user, number, [READY], SENT, sent=now(), sent_script=row["script_id"],
                   matches=values["matches"], comment=comment)

    def _can_send_unpreviewed(self, user, row):
        """The script without a preview: only when this person cannot have one here."""
        return bool(why_not(self.config, user) and row["status"] == NO_PREVIEW
                    and row["script_id"])

    def _check_place(self, user, before):
        """The preview is only valid for its project and timeline."""
        text = PAGE[user.language]
        with self.resolve_lock:
            current = self.place(self.config, self.current_index() or NO_INDEX)
        if not current.finished:
            raise Refusal(text["place_unknown"].format(
                reason=self._resolve_problem(current, user.language)))
        if not before.same_place(current):
            raise Refusal(text["place_changed"].format(
                old_project=before.project, old_timeline=before.timeline or text["none"],
                project=current.project or text["none"],
                timeline=current.timeline or text["none"]))

    def _get(self, user, number):
        require_asker(user)
        row = self.store.get(number, user.id) if type(number) is int else None
        if row is None:
            raise Refusal(PAGE[user.language]["not_found"], 404)
        return row

    def _move(self, user, number, expected, status, **values):
        if not self.store.move(number, expected, status, **values):
            raise Refusal(PAGE[user.language]["bad_state"])

    def clean_text(self, user, value, message, shortest, longest=MAX_TEXT):
        value = value.strip() if isinstance(value, str) else None
        if value is None or not shortest <= len(value) <= longest:
            raise Refusal(PAGE[user.language][message].format(limit=longest), 400)
        return value

    def current_index(self):
        """The index is large: it is only read again when its file changes."""
        with self.index_lock:
            try:
                changed = (self.config.data_dir / INDEX_NAME).stat().st_mtime_ns
            except OSError:
                return None
            if changed != self.index_time:
                self.index, self.index_time = load_index(self.config), changed
            return self.index

    # --- What the page shows -----------------------------------------------------------

    def problems(self, user):
        """What must be fixed before the tool can work, in plain words."""
        found = []
        if self.config.station == DEMO:  # nothing is missing: scripts are only shown
            return found
        index = self.current_index()
        state = index_state(self.config, index)
        if state == "missing":
            found.append(PAGE[user.language]["errors"]["index_missing"])
        elif state == "outdated":
            found.append(PAGE[user.language]["health_outdated"])
        try:
            self.check(self.config)
        except ModelError as error:
            found.append(self.message(error.key, error.detail, user.language))
        # No Resolve for this person: nothing to fix, the pages say it beside each button.
        place = None if why_not(self.config, user) else self._open_place(index)
        if place and place.project_id is None:
            found.append(self._resolve_problem(place, user.language))
        return found

    def _open_place(self, index):
        """What Resolve answers now, or None if a job is using it: the job will say.

        The answer to a job that just ended is used as it is. Asking again could take too long,
        and show a problem that is already over.
        """
        known = self.jobs.last_answer()
        if known or self.jobs.busy:
            return known
        start = time.monotonic()
        with self.resolve_lock:
            place = self.place(self.config, index or NO_INDEX)
        if place.project_id is None and (self.jobs.busy or self.jobs.last_answer(start)):
            return self.jobs.last_answer(start)  # a job started or answered in the meantime
        return place

    def _resolve_problem(self, place, language):
        key = place.failed or ("timed_out" if place.timed_out else "no_project")
        return self.message(key, place.detail, language)

    def message(self, key, detail, language):
        """Errors come from the page, the model or the preview, each with its own text."""
        for texts in (PAGE[language]["errors"], FAILED[language], TEXT[language]):
            if key in texts:
                return texts[key] + (f" ({detail})" if detail else "")
        return f"{key} {detail}".strip()

    def listing(self, user):
        require_asker(user)
        text = PAGE[user.language]
        result = []
        for row in self.store.list(user.id):
            flag, decision = "", None
            if row["status"] == SENT:
                decision = self.store.decision(row["id"])
            decided = "" if decision is None else "approved" if decision["approved"] \
                else "rejected"
            if row["status"] == SENT and not decided:
                flag = text["flags"].get("none" if not row["sent_script"] else
                                         row["matches"] if row["preview_id"] else "no_preview", "")
            result.append({"id": row["id"], "text": row["text"], "status": row["status"],
                           "label": text["decided"][decided] if decided
                           else text["status"][row["status"]], "flag": flag,
                           "time": row["created"][:16], "busy": row["status"] in BUSY})
        return result

    def show(self, user, number):
        row = self._get(user, number)
        text = PAGE[user.language]
        status, why = row["status"], why_not(self.config, user)
        result = {
            "id": row["id"], "text": row["text"], "clip": row["clip"], "status": status,
            "busy": status in BUSY, "cancelling": self.jobs.cancelling(number),
            "progress": "", "title": "", "message": "", "error": "", "reasons": [],
            "words_only": text["words_only"] if row["words_only"] else "",
            "code": "", "preview": None, "preview_id": row["preview_id"], "sent": None,
            "can_send": status == READY and not why,
            "can_send_unpreviewed": self._can_send_unpreviewed(user, row),
            "can_send_without": status in WITHOUT_SCRIPT,
            "can_preview": status in (READY, NO_PREVIEW) and not why,
            "can_change": status not in BUSY,
            "parts": [], "can_try_anyway": status in (SEVERAL, NOT_POSSIBLE),
            "can_test": not user.signed and not why and self._tested(row) is not None, "tests": [],
        }
        if status in BUSY:
            started = datetime.fromisoformat(row["updated"])
            result["seconds"] = max(0, int((datetime.now().astimezone() - started)
                                           .total_seconds()))
            step = "searching" if status == "writing" and not row["attempt"] else status
            result["progress"] = text["progress"][step].format(
                attempt=row["attempt"], limit=MAX_ATTEMPTS)
            return result
        result["tests"] = self.trials.listing(user, row["script_id"])
        if row["error"]:
            result["error"] = self.message(row["error"], row["error_detail"], user.language)
        if status == SEVERAL:
            result["title"], result["message"] = text["several_title"], text["several_text"]
            result["parts"] = [
                {"text": part, "refused": text["errors"].get(always_refused(part), "")}
                for part in split_request(row["text"])]
        elif status == NOT_POSSIBLE:
            result["title"], result["message"] = text["refused_early_title"], text["refused_early"]
        elif status == REFUSED:
            result["title"] = text["refused_title"]
            result["message"] = text["refused_text"].format(limit=MAX_ATTEMPTS)
            result["reasons"] = [
                (f"{text['line']} {problem['line']}: " if problem["line"] else "")
                + problem["reason"][user.language] for problem in json.loads(row["problems"])]
        elif status == NO_PREVIEW:
            result["title"], result["message"] = text["no_preview_title"], text["no_preview_text"]
            if row["error"] in ("station_none", "station_remote"):
                result["title"], result["error"] = text["unpreviewed_title"], ""
            if why:
                result["error"] = " ".join(filter(None, (
                    result["error"], text["errors"][why])))
                result["message"] = text["unpreviewed_text"]
        elif status in (ERROR, CANCELLED, INTERRUPTED):
            result["title"], result["message"] = text["stopped_title"], text["stopped_text"]
        elif status == REPLACED:
            result["message"] = text["replaced_text"]
        with_script = status != SENT or row["sent_script"]
        if row["script_id"] and with_script:
            result["code"] = self.store.script(row["script_id"])
        if row["preview_id"] and with_script:
            result["preview"] = view(Preview(**self.store.preview(row["preview_id"])),
                                     self.current_index() or NO_INDEX, user.language)
        if status == SENT:
            result["error"] = ""
            template = text["sent_no_script" if not row["sent_script"] else
                            "sent_script" if row["preview_id"] else "sent_no_preview"]
            result["sent"] = {"message": template.format(time=row["sent"][:16]),
                              "matches": row["matches"], "comment": row["comment"],
                              "decision": self.decision(user, number, row)}
        return result

    def decision(self, user, number, row):
        """What the TD decided, or None."""
        decision = self.store.decision(number)
        if decision is None:
            return None
        text = PAGE[user.language]
        result = {"approved": bool(decision["approved"]), "comment": decision["comment"],
                  "title": text["decided"]["approved" if decision["approved"] else "rejected"],
                  "message": text["decided_by"].format(name=decision["td"],
                                                       time=decision["decided"][:16]),
                  "edited": "", "item": None, "link": ""}
        if decision["approved"]:
            version = self.store.version(decision["version_id"])
            if version["script_id"] != row["sent_script"]:
                result["edited"] = text["td_changed" if row["sent_script"] else "td_wrote"]
            if self.store.item(version["item_id"])["withdrawn"] is None:
                result["item"] = version["item_id"]
                result["link"] = f"/library#{version['item_id']}" if user.edits_library \
                    else f"/#script-{version['item_id']}"
        return result
