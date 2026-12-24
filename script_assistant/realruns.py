"""The real runs, as the library shows them. See realrun.py.

Everyone can run the current approved version of a script. Only the person who asked for the
preview can confirm it. A TD can also see the run, stop it, and undo it.
"""

import json
from datetime import datetime

from .identity import TD
from .jobs import load_real
from .page_text import PAGE
from .realrun_report import after_undo, confirm_view, question_view, view
from .realrun_text import FAILED as REAL_FAILED
from .realrun_text import TEXT
from .refusal import Refusal
from .store import (
    DONE, FAILED, FINISH, GONE, INTERRUPTED, PREPARE, QUEUED, RUN, TEST_BUSY, UNDO, WAITING, now,
)

CAN_CANCEL = ("", "freeing", "previewing", "reading", "running")


class RealRuns:
    def __init__(self, app):
        self.app, self.store = app, app.store

    # --- Actions -----------------------------------------------------------------------

    def start(self, user, item):
        """Make the preview to confirm. item is a row of the library that is not withdrawn."""
        self.app.need_station(user)
        self.app.trials.not_during_a_test(user)
        for row in self.store.reals(item["id"], user.id):  # an older question is not valid any more
            self.store.move_real(row["id"], [WAITING], FAILED, error="cancelled")
        self.app.jobs.add_real(self.store.add_real(item, user))

    def _get(self, user, number):
        if not user.asks and not user.reviews:
            raise Refusal(PAGE[user.language]["not_for_you"], 403)
        row = self.store.real(number)
        if row is None or user.id != row["user_id"] and user.role != TD:
            raise Refusal(PAGE[user.language]["not_found"], 404)
        return row

    def _move(self, user, number, expected, status, **values):
        if not self.store.move_real(number, expected, status, **values):
            raise Refusal(PAGE[user.language]["bad_state"])

    def confirm(self, user, number, values):
        """The person has read this preview, saved the project, and wants to run it."""
        row = self._get(user, number)
        text = PAGE[user.language]
        if user.id != row["user_id"]:  # the other person did not read it
            raise Refusal(text["not_found"], 404)
        self.app.need_station(user)
        if values.get("confirm") is not True or values.get("saved") is not True:
            raise Refusal(text["bad_request"], 400)
        if row["status"] != WAITING or values.get("digest") != load_real(row).digest:
            raise Refusal(text["bad_state"])
        if not self.store.is_current(row):
            self.store.move_real(number, [WAITING], FAILED, error="old_version")
            raise Refusal(TEXT[user.language]["old_version"])
        self.app.trials.not_during_a_test(user)
        self._move(user, number, [WAITING], QUEUED, action=RUN, confirmed=now(), phase="")
        self.app.jobs.add_real(number)

    def cancel(self, user, number, values):
        """Stop the work, or answer "do not run" to the question."""
        row = self._get(user, number)
        if row["status"] == WAITING:
            self._move(user, number, [WAITING], FAILED, error="cancelled")
        elif row["action"] in (PREPARE, RUN) and row["phase"] in CAN_CANCEL:
            self.app.jobs.cancel_real(number)

    def recover(self, user, number, values):
        """After a stop of the program: compare, to know what was added."""
        self._get(user, number)
        self.app.need_station(user)
        self.app.trials.not_during_a_test(user)
        self._move(user, number, [INTERRUPTED], QUEUED, action=FINISH, phase="", error="")
        self.app.jobs.add_real(number)

    def undo(self, user, number, values):
        """Only after a confirmation, and a second one if something was edited since."""
        row = self._get(user, number)
        self.app.need_station(user)
        text = PAGE[user.language]
        if values.get("confirm") is not True:
            raise Refusal(text["bad_request"], 400)
        run = load_real(row)
        if row["status"] != DONE or row["undone"] or run is None or not run.can_undo:
            raise Refusal(text["bad_state"])
        accepted = None
        question = json.loads(row["question"]) if row["question"] else {}
        if question.get("status") == "edited":
            accepted = question["digest"]
            if values.get("digest") != accepted:  # the page did not show these edits
                raise Refusal(text["bad_state"])
        self.app.trials.not_during_a_test(user)
        self._move(user, number, [DONE], QUEUED, action=UNDO, phase="", error="",
                   question=json.dumps({"accepted": accepted, "by": user.name}))
        self.app.jobs.add_real(number)

    # --- What the page shows --------------------------------------------------------------

    def listing(self, user, item_id):
        """The real runs of a script, newest first. An assistant only sees their own."""
        rows = self.store.reals(item_id, None if user.role == TD else user.id)
        return [self._show(user, row) for row in rows]

    def _show(self, user, row):
        language, text = user.language, TEXT[user.language]
        result = {
            "id": row["id"], "by": row["user_name"], "time": row["created"][:16],
            "busy": row["status"] in TEST_BUSY, "progress": "", "can_cancel": False,
            "cancelling": False, "error": "", "confirm": None, "recover": None, "result": None,
            "undo": None,
        }
        if result["busy"]:
            return {**result, **self._progress(row, text, language)}
        run = load_real(row)
        if row["status"] == WAITING:
            result["confirm"] = {
                **confirm_view(run, language), "mine": user.id == row["user_id"],
                "low_memory": text["low_memory"].format(free=row["low_memory"])
                if row["low_memory"] else ""}
        elif row["status"] == INTERRUPTED:
            result["recover"] = {"title": text["interrupted"] if row["error"] == "interrupted"
                                 else text["unknown"], "text": text["unknown_text"]}
            result["error"] = self._error(row, language) if row["error"] != "interrupted" else ""
        elif row["error"] and row["action"] != UNDO:
            result["error"] = self._error(row, language)
        elif run:
            result["result"] = view(run, language)
        if run and row["status"] == DONE and run.changed and run.bin_id:
            result["undo"] = self._undo(row, run, text, language)
        return result

    def _progress(self, row, text, language):
        started = datetime.fromisoformat(row["confirmed"] or row["created"])
        progress = text["phase"].get(row["phase"], text["title"])
        if row["status"] == QUEUED:
            progress = PAGE[language]["progress"]["queued"]
        elif row["phase"] == "previewing" and row["done"]:
            progress += f" · {text['step_reads'].format(done=row['done'])}"
        elif row["total"]:
            step = text["step_changes" if row["phase"] == "running" else "step"]
            progress += f" · {step.format(done=row['done'], total=row['total'])}"
        return {"progress": progress, "can_cancel": row["action"] in (PREPARE, RUN)
                and row["phase"] in CAN_CANCEL,
                "cancelling": self.app.jobs.cancelling(("real", row["id"])),
                "seconds": max(0, int((datetime.now().astimezone() - started).total_seconds()))}

    def _undo(self, row, run, text, language):
        """What was added: is it still there, and can it be removed?"""
        found = {"there": not row["undone"] and run.can_undo, "count": len(run.clips),
                 "text": text["undo_there"], "problem": "", "question": "", "lines": [],
                 "digest": None, "facts": [], "rest_title": text["rest_title"], "rest": []}
        if row["undone"]:
            found["text"] = text["gone"] if row["undone"] == GONE else text["undone"].format(
                time=row["undone_time"][:16], name=row["undone_by"])
        if run.undone:
            found["facts"], found["rest"] = after_undo(run.undone, language)
        if row["error"] == "undo_left":
            found["problem"] = text["undo_left"].format(count=row["error_detail"])
        elif row["error"]:
            found["problem"] = text["undo_failed"].format(reason=self._error(row, language))
        question = json.loads(row["question"]) if row["question"] else {}
        if question.get("status"):
            found["question"], found["lines"] = question_view(question, language)
            found["digest"] = question.get("digest")
        return found

    def _error(self, row, language):
        found = REAL_FAILED[language].get(row["error"])
        detail = f" ({row['error_detail']})" if row["error_detail"] else ""
        return found + detail if found else self.app.message(
            row["error"], row["error_detail"], language)
