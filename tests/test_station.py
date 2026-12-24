"""The station setting: what works without Resolve, and from another computer."""

import json
import time
import unittest

from script_assistant.page_text import PAGE
from tests.test_assistant import OTHER, REQUEST, SCRIPT, USER, Case
from tests.test_roles import RolesCase, person
from tests.test_td import NAMES

NONE, REMOTE = (PAGE["en"]["errors"][f"station_{key}"] for key in ("none", "remote"))


class StationCase(RolesCase):
    WHY = NONE

    def fake(self, config, index, source, request):
        self.asked.append("preview")
        return super().fake(config, index, source, request)

    def setUp(self):
        self.asked = []  # what reached Resolve
        super().setUp()
        place = self.app.place
        self.app.place = lambda *values: self.asked.append("place") or place(*values)

    def ask(self, login, method, path, values=None):
        status, _, text = self.web.ask(login, method, path, values)
        return status, json.loads(text)

    def write(self, login="robin"):
        self.answers.append(SCRIPT)
        _, shown = self.ask(login, "POST", "/api/requests", {"text": REQUEST})
        for _ in range(1000):
            if not shown["busy"]:
                return shown
            time.sleep(0.01)
            shown = self.ask(login, "GET", f"/api/requests/{shown['id']}")[1]
        self.fail("still busy")

    def send(self, shown, login="robin"):
        return self.ask(login, "POST", f"/api/requests/{shown['id']}/send",
                        {"without_preview": True, "comment": "For tonight"})

    def nothing_reached_resolve(self):
        self.assertEqual(self.asked, [])


class DemoTest(StationCase):
    """The demo of postflow: made-up requests to look at, and one short line on the page."""
    SETTINGS = {"station": "demo"}
    WHY = PAGE["en"]["errors"]["station_demo"]

    def test_nothing_new_is_written_or_run(self):
        status, answer = self.ask("robin", "POST", "/api/requests", {"text": REQUEST})
        self.assertEqual((status, answer), (409, {"error": self.WHY}))
        self.assertEqual(self.ask("robin", "GET", "/api/requests")[1], {"requests": []})
        self.assertEqual(self.ask("noa", "GET", "/api/problems")[1], {"problems": []})
        self.nothing_reached_resolve()

    def test_the_line_is_said_once(self):
        for login, path, language in (("robin", "/", "en"), ("jules", "/", "fr"), ("noa", "/inbox", "en"),
                                      ("noa", "/library", "en")):
            page = self.web.ask(login, "GET", path)[2]
            self.assertIn(f'<p>{PAGE[language]["errors"]["station_demo"]}</p></div>', page)
            self.assertNotIn(f'<p>{PAGE[language]["notice"]}', page)
            self.assertIn("&quot;demo&quot;: true", page)


class NoStationTest(StationCase):
    SETTINGS = {"station": "none"}

    def test_a_script_without_a_preview(self):
        shown = self.write()
        self.assertEqual((shown["status"], shown["title"], shown["error"]),
                         ("no_preview", "The script is written, without a preview", self.WHY))
        self.assertIn("SetTrackName", shown["code"])
        self.assertTrue(shown["can_send_unpreviewed"])
        self.assertFalse(shown["can_send"] or shown["can_preview"] or shown["can_test"])
        status, answer = self.ask("robin", "POST", f"/api/requests/{shown['id']}/preview", {})
        self.assertEqual((status, answer["error"]), (409, self.WHY))
        status, sent = self.send(shown)
        self.assertEqual((status, sent["status"]), (200, "sent"))
        self.assertIn("WITHOUT a preview", sent["sent"]["message"])
        listed = self.ask("robin", "GET", "/api/requests")[1]["requests"][0]
        self.assertEqual(listed["flag"], "needs a preview")
        self.assertEqual(self.send(shown)[0], 409)  # once
        self.nothing_reached_resolve()

    def test_what_the_td_can_do(self):
        shown = self.write()
        self.send(shown)
        path = f"/api/inbox/{shown['id']}"
        entry = self.ask("noa", "GET", "/api/inbox")[1]["to_review"][0]
        self.assertEqual(entry["flags"], ["needs a preview"])
        review = self.ask("noa", "GET", path)[1]
        self.assertTrue(review["without_preview"])
        self.assertFalse(review["without_script"])
        self.assertEqual((review["comment"], review["previews"], review["checks"]),
                         ("For tonight", [], []))
        self.assertIn(self.WHY, review["blocks"])
        values = {"script": review["script"], "preview": None, **NAMES}
        self.assertEqual(self.ask("noa", "POST", path + "/open", values)[0], 200)
        for name in ("preview", "approve"):
            status, answer = self.ask("noa", "POST", f"{path}/{name}", values)
            self.assertEqual(status, 409)
            self.assertIn(self.WHY, answer["error"])
        # An edit is saved and checked, without a preview.
        status, edited = self.ask("noa", "POST", path + "/edit",
                                  {**values, "code": SCRIPT.replace("Drone", "Titles")})
        self.assertEqual((status, edited["checks"], edited["run"]["busy"]), (200, [], False))
        self.assertEqual(self.ask("noa", "POST", path + "/reject", {
            "script": edited["script"], "comment": "Later"})[0], 200)
        decision = self.ask("robin", "GET", f"/api/requests/{shown['id']}")[1]["sent"]["decision"]
        self.assertEqual(decision["comment"], "Later")
        self.nothing_reached_resolve()

    def library_item(self):
        """An approved script, as if it had been approved where Resolve is."""
        user = person("robin")
        request = self.app.store.create(user, REQUEST, None, "sent")
        script = self.app.store.add_script(request, SCRIPT)
        found = super().fake(self.config, None, SCRIPT, REQUEST)
        self.asked.clear()
        item = self.app.store.approve(person("noa"), {
            **NAMES, "script_id": script,
            "preview_id": self.app.store.add_preview(script, found)}, request_id=request)
        return item, script

    def test_the_library(self):
        """Search, code, edit and withdraw work. Previews and runs say why not."""
        item, script = self.library_item()
        values = {"script": script, "reminded": True}
        self.assertEqual(len(self.ask("robin", "GET", "/api/approved?q=rename")[1]["items"]), 1)
        self.assertEqual(self.ask("noa", "POST", f"/api/library/{item}/code", values)[0], 200)
        for login, path in (("robin", "approved"), ("noa", "library")):
            self.assertFalse(self.ask(login, "GET", f"/api/{path}/{item}")[1]["station"])
            for name in ("try", "run") + (("test", "preview") if login == "noa" else ()):
                with self.subTest(login=login, name=name):
                    status, answer = self.ask(login, "POST", f"/api/{path}/{item}/{name}", values)
                    self.assertEqual((status, answer.get("error")), (409, self.WHY))
        self.assertEqual(self.ask("noa", "POST", f"/api/library/{item}/withdraw", {})[0], 200)
        self.nothing_reached_resolve()

    def test_older_runs(self):
        """What was started where Resolve is cannot be continued from here."""
        item, script = self.library_item()
        user = person("noa")
        store = self.app.store
        real, test = store.add_real(store.item(item), user), store.add_test(script, user, "x")
        for path in (f"/api/real/{real}/confirm", f"/api/real/{real}/recover",
                     f"/api/real/{real}/undo", f"/api/tests/{test}/recover",
                     f"/api/tests/{test}/delete"):
            with self.subTest(path):
                self.assertEqual(self.ask("noa", "POST", path, {"confirm": True, "saved": True}),
                                 (409, {"error": self.WHY}))

    def test_the_health_check_does_not_ask_resolve(self):
        self.assertEqual(self.ask("robin", "GET", "/api/problems")[1], {"problems": []})
        self.nothing_reached_resolve()

    def test_the_page_says_why(self):
        page = self.web.ask("robin", "GET", "/")[2]
        self.assertIn(self.WHY.split(":")[0], page)

    def test_the_work_itself_refuses(self):
        """Even if a page or a mistake asked for it."""
        if self.SETTINGS.get("station") != "none":
            return
        from script_assistant import station
        jobs = self.app.jobs
        for name in ("preview", "test", "finish", "delete", "prepare", "real", "finish_real",
                     "undo"):
            self.assertIs(getattr(jobs, name), station.closed, name)
        self.assertRaises(RuntimeError, station.closed)


class OtherComputerTest(NoStationTest):
    """Resolve is on the server, and the browser is somewhere else."""
    SETTINGS = {"station": "local"}
    WHY = REMOTE

    def setUp(self):
        super().setUp()
        self.web.local = 0

    def test_then_at_the_computer_of_resolve(self):
        shown = self.write()
        self.web.local = 1
        path = f"/api/requests/{shown['id']}"
        shown = self.ask("robin", "GET", path)[1]
        self.assertTrue(shown["can_preview"])
        self.assertFalse(shown["can_send_unpreviewed"])
        self.assertEqual(shown["error"], "")
        # Here a preview is possible, so it is needed.
        self.assertEqual(self.send(shown)[0], 409)
        self.assertEqual(self.ask("robin", "POST", path + "/preview", {})[0], 200)
        for _ in range(1000):
            shown = self.ask("robin", "GET", path)[1]
            if not shown["busy"]:
                break
        self.assertEqual(shown["status"], "ready")
        self.web.local = 0  # the open project cannot be compared from here
        self.assertFalse(self.ask("robin", "GET", path)[1]["can_send"])
        values = {"matches": "yes", "preview": shown["preview_id"]}
        self.assertEqual(self.ask("robin", "POST", path + "/send", values),
                         (409, {"error": self.WHY}))
        self.web.local = 1
        self.assertEqual(self.ask("robin", "POST", path + "/send", values)[0], 200)
        # A TD can approve from anywhere once the preview is complete.
        self.web.local = 0
        self.assertEqual(self.approve_as("noa", shown["id"])[0], 200)


class AloneWithoutStationTest(Case):
    """The setting also works without postflow."""

    def make(self, ask=None, preview=None):
        from dataclasses import replace
        self.config = replace(self.config, station="none")
        return super().make(ask, preview)

    def test_it(self):
        self.answers.append(SCRIPT)
        shown = self.wait(self.app.create(USER, {"text": REQUEST}))
        self.assertEqual((shown["status"], shown["error"]), ("no_preview", NONE))
        self.app.send(USER, shown["id"], {"without_preview": True})
        self.assertEqual(self.app.show(USER, shown["id"])["status"], "sent")
        self.assertEqual(self.app.listing(OTHER), [])


if __name__ == "__main__":
    unittest.main()
