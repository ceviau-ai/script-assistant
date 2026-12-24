"""The test runs, as the assistant page, the TD inbox and the library show them.

Who can start one is checked by the page's own part (assistant.py or td.py). Here, a test belongs
to the person who started it. A TD can also see it, stop it, and delete its copy.
"""

import json
import time
from datetime import datetime

from .identity import TD
from .jobs import load_test
from .page_text import PAGE
from .refusal import NO_INDEX, Refusal
from .store import (
    DELETE, DELETED, DONE, FAILED, FINISH, GONE, INTERRUPTED, KEPT, QUEUED, RUN, TEST_BUSY, THERE,
)
from .testrun_report import after_deletion, edits, view
from .testrun_text import FAILED as TEST_FAILED
from .testrun_text import TEXT

RESTS = (DONE, FAILED, INTERRUPTED)
SLOW_COPY = 15  # seconds, then the page says that Resolve is still working
CAN_CANCEL = ("", "freeing", "previewing", "reading", "copying", "running")


class Trials:
    def __init__(self, app):
        self.app, self.store = app, app.store

    # --- Actions -----------------------------------------------------------------------

    def start(self, user, script_id, text, values):
        """Run the script on a copy of the open timeline, in the background."""
        labels = PAGE[user.language]
        if values.get("reminded") is not True:  # the page did not show the reminder to save
            raise Refusal(labels["bad_request"], 400)
        if user.signed and not self.store.is_approved(script_id):
            raise Refusal(labels["errors"]["not_approved"], 403)
        self.app.need_station(user)
        self.not_during_a_test(user)
        number = self.store.add_test(script_id, user, text)
        if values.get("low_memory") is True:  # warned, and wants to continue
            self.store.move_test(number, [QUEUED], QUEUED,
                                 question=json.dumps({"low_memory": True}))
        self.app.jobs.add_test(number)

    def not_during_a_test(self, user):
        """During a test, the open timeline is the copy: nothing else can use it."""
        if self.store.test_is_busy():
            raise Refusal(PAGE[user.language]["test_busy"])

    def _get(self, user, number):
        if not user.edits_library:
            raise Refusal(PAGE[user.language]["td_only"], 403)
        row = self.store.test(number)
        if row is None or (row["user_id"] != user.id and user.role != TD):
            raise Refusal(PAGE[user.language]["not_found"], 404)
        return row

    def cancel(self, user, number, values):
        """Stop a test, or answer "stop" to the warning about the memory."""
        row = self._get(user, number)
        if row["error"] == "low_memory":
            self._move(user, number, [FAILED], FAILED, error="cancelled", error_detail="")
        elif row["action"] == RUN and row["phase"] in CAN_CANCEL:
            self.app.jobs.cancel_test(number)

    def keep(self, user, number, values):
        self._get(user, number)
        self._move(user, number, [DONE], DONE, copy=KEPT, copy_by=user.name, question="", error="")

    def delete(self, user, number, values):
        """Only after a confirmation, and a second one if the copy was edited since the test."""
        row = self._get(user, number)
        if values.get("confirm") is not True:
            raise Refusal(PAGE[user.language]["bad_request"], 400)
        self.app.need_station(user)
        if row["copy"] not in (THERE, KEPT):
            raise Refusal(PAGE[user.language]["bad_state"])
        accepted = None
        if row["question"]:
            accepted = json.loads(row["question"])["digest"]
            if values.get("digest") != accepted:  # the page did not show these edits
                raise Refusal(PAGE[user.language]["bad_state"])
        self.not_during_a_test(user)
        self._move(user, number, [DONE], QUEUED, action=DELETE, phase="", error="",
                   question=json.dumps({"accepted": accepted, "by": user.name}))
        self.app.jobs.add_test(number)

    def recover(self, user, number, values):
        """After a stop of the program: go back to the original timeline, then compare."""
        self._get(user, number)
        self.app.need_station(user)
        self.not_during_a_test(user)
        self._move(user, number, [INTERRUPTED], QUEUED, action=FINISH, phase="", error="")
        self.app.jobs.add_test(number)

    def _move(self, user, number, expected, status, **values):
        if not self.store.move_test(number, expected, status, **values):
            raise Refusal(PAGE[user.language]["bad_state"])

    # --- What the page shows --------------------------------------------------------------

    def listing(self, user, *script_ids):
        """The tests of these scripts, newest first. An assistant only sees their own."""
        found = [number for number in script_ids if number]
        if not found:
            return []
        rows = self.store.tests(found, None if user.role == TD else user.id)
        return [self._show(user, row) for row in rows]

    def _show(self, user, row):
        text = TEXT[user.language]
        busy = row["status"] in TEST_BUSY
        run = load_test(row) if not busy else None
        result = {
            "id": row["id"], "by": row["user_name"], "time": row["created"][:16], "busy": busy,
            "progress": "", "can_cancel": False, "cancelling": False, "result": None, "error": "",
            "recover": None, "copy": None, "note": "", "low_memory": None,
        }
        if busy:
            result.update(self._progress(row, text, user.language))
            return result
        if row["error"] == "low_memory":
            result["low_memory"] = {
                "title": text["low_memory"].format(free=row["error_detail"]),
                "text": text["low_memory_text"]}
        elif row["error"] and row["action"] != DELETE:
            result["error"] = self._error(row, user.language)
        if row["status"] == INTERRUPTED:
            result["recover"] = {"title": text["interrupted"], "text": text["interrupted_text"]}
        if run:
            result["result"] = view(run, self.app.current_index() or NO_INDEX, user.language)
            if row["copy"] and row["status"] == DONE:
                result["copy"] = self._copy(row, run, text, user.language)
        return result

    def _progress(self, row, text, language):
        started = datetime.fromisoformat(row["created"])
        cancelling = self.app.jobs.cancelling(("test", row["id"]))
        if row["status"] == QUEUED:
            progress = PAGE[language]["progress"]["queued"]
        elif row["action"] == DELETE:
            progress = text["deleting"]
        else:
            progress = text["phase"].get(row["phase"], text["title"])
            if row["total"]:
                step = text["step_changes" if row["phase"] == "running" else "step"]
                progress += f" · {step.format(done=row['done'], total=row['total'])}"
        return {"progress": progress, "cancelling": cancelling,
                "note": text["slow_copy"] if self._slow_copy(row) else "",
                "can_cancel": row["action"] == RUN and row["phase"] in CAN_CANCEL,
                "seconds": max(0, int((datetime.now().astimezone() - started).total_seconds()))}

    @staticmethod
    def _slow_copy(row):
        if row["phase"] != "copying" or not row["data"]:
            return False
        started = json.loads(row["data"]).get("times", {}).get("copying")
        return started is not None and time.time() - started > SLOW_COPY

    def _copy(self, row, run, text, language):
        """The copy in the project: is it still there, and what can be done with it?"""
        state = row["copy"]
        there = state in (THERE, KEPT)
        result = {
            "name": text["copy"].format(name=row["copy_name"]), "there": there,
            "can_keep": state == THERE, "question": "", "edits": [], "digest": None,
            "text": {THERE: text["copy_there"], KEPT: text["copy_kept"],
                     DELETED: text["copy_deleted"].format(time=row["copy_time"][:16]),
                     GONE: text["copy_gone"]}[state], "problem": "",
            "checks": after_deletion(run, language)}
        if row["error"] and row["action"] == DELETE:
            result["problem"] = text["others_missing"] if row["error"] == "others_missing" \
                else text["delete_failed"].format(reason=self._error(row, language))
        question = json.loads(row["question"]) if row["question"] else {}
        if question.get("digest"):
            known = question.get("changes") is not None
            result.update(question=text["edited" if known else "edited_unknown"],
                          digest=question["digest"], edits=edits(question, run, language))
        return result

    def _error(self, row, language):
        detail = f" ({row['error_detail']})" if row["error_detail"] else ""
        found = TEST_FAILED[language].get(row["error"])
        return found + detail if found else self.app.message(
            row["error"], row["error_detail"], language)
