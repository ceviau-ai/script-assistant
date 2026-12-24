"""Postflow mode: every role on every page and every action, and who can approve what."""

import json
import re
import time
import unittest
from contextlib import closing
from urllib.request import urlopen

from script_assistant import server
from script_assistant.identity import signed_user
from tests.fake_postflow import PEOPLE
from tests.test_assistant import REQUEST, SCRIPT
from tests.test_postflow import PostflowCase
from tests.test_td import NAMES, closing_database

ASK, REVIEW = ("robin", "sasha", "alex"), ("noa", "alex")
NOTHING = ("camille", "charlie", "dominique")
ONE_EACH = ("robin", "sasha", "noa", "alex", *NOTHING)  # one person for each role


def person(login):
    number, name, role, language = PEOPLE[login]
    return signed_user({"User": str(number), "Name": name, "Role": role, "Lang": language,
                        "Local": "1"})


class RolesCase(PostflowCase):
    def send_as(self, login, script=SCRIPT, text=REQUEST):
        """A request sent to the TD by this person."""
        user = person(login)
        self.answers.append(script)
        number = self.app.create(user, {"text": text})
        for _ in range(1000):
            shown = self.app.show(user, number)
            if not shown["busy"]:
                break
            time.sleep(0.01)
        self.assertEqual(shown["status"], "ready", shown)
        self.app.send(user, number, {"matches": "yes", "preview": shown["preview_id"]})
        return number

    def approve_as(self, login, number, **values):
        """Return (status, answer) of the approval, after opening the code."""
        shown = json.loads(self.web.ask(login, "GET", f"/api/inbox/{number}")[2])
        values = {"script": shown["script"], "preview": shown["preview_id"], **NAMES, **values}
        self.web.ask(login, "POST", f"/api/inbox/{number}/open", values)
        status, _, text = self.web.ask(login, "POST", f"/api/inbox/{number}/approve", values)
        return status, json.loads(text)

    def everything(self):
        with closing_database(self.app.store.path) as database:
            return list(database.iterdump())


class EveryRoleTest(RolesCase):
    def setUp(self):
        super().setUp()
        done = self.send_as("robin")
        self.assertEqual(self.approve_as("noa", done)[0], 200)
        self.item = self.app.store.items()[0]["id"]
        self.request = self.send_as("robin")

    def test_pages(self):
        """A page that is not for a role leads to its own page, or to nothing at all."""
        expected = {  # who gets the page. The others that have some access are sent elsewhere
            "/": ASK, "/inbox": REVIEW, "/library": REVIEW, "/status": REVIEW}
        for path, allowed in expected.items():
            for login in ONE_EACH:
                with self.subTest(path=path, login=login):
                    status, headers, _ = self.web.ask(login, "GET", path)
                    if login in NOTHING:
                        self.assertEqual(status, 403)
                    elif login in allowed:
                        self.assertEqual(status, 200)
                    else:
                        self.assertEqual((status, headers["Location"]),
                                         (303, "/script/inbox" if login == "noa" else "/script/"))
        for login in NOTHING:
            self.assertEqual(self.web.ask(login, "GET", "/style.css")[0], 403)

    def test_links(self):
        """The menu only has what opens."""
        for login, wanted in (("robin", ["/"]), ("sasha", ["/"]),
                              ("noa", ["/inbox", "/library", "/status"]),
                              ("alex", ["/", "/inbox", "/library", "/status"])):
            _, _, page = self.web.ask(login, "GET", "/" if login != "noa" else "/inbox")
            links = page[page.index('<nav id="pages">'):page.index("</nav>")]
            self.assertEqual(re.findall(r'href="/script([^"]+)"', links), wanted)
            self.assertNotIn('id="role"', page)

    def test_reading(self):
        places = {
            "/api/requests": ASK, f"/api/requests/{self.request}": (), "/api/approved": ASK,
            f"/api/approved/{self.item}": ASK, "/api/inbox": REVIEW,
            f"/api/inbox/{self.request}": REVIEW, "/api/library": REVIEW,
            f"/api/library/{self.item}": REVIEW, "/api/problems": (*ASK, "noa")}
        for path, allowed in places.items():
            for login in ONE_EACH:
                with self.subTest(path=path, login=login):
                    status = self.web.ask(login, "GET", path)[0]
                    if path.startswith("/api/requests/"):  # only Robin's
                        self.assertEqual(status, 200 if login == "robin" else
                                         404 if login in ASK else 403)
                    else:
                        self.assertEqual(status, 200 if login in allowed else 403)

    # Every action that the server knows, for each role. True: this role can do it.
    ACTIONS = {
        "/api/requests": ASK,
        **{f"/api/requests/{{request}}/{name}": ASK
           for name in ("answer", "anyway", "cancel", "preview", "send")},
        "/api/requests/{request}/test": (),
        **{f"/api/approved/{{item}}/{name}": ASK for name in ("try", "run", "cancel")},
        **{f"/api/inbox/{{request}}/{name}": REVIEW
           for name in ("open", "edit", "discard", "preview", "approve", "reject", "cancel")},
        "/api/inbox/{request}/test": (),
        **{f"/api/library/{{item}}/{name}": REVIEW
           for name in ("open", "edit", "discard", "preview", "approve", "withdraw", "code",
                        "try", "run", "cancel", "test")},
        **{f"/api/tests/99/{name}": REVIEW for name in ("cancel", "keep", "delete", "recover")},
        **{f"/api/real/99/{name}": (*ASK, "noa")
           for name in ("confirm", "cancel", "recover", "undo")},
        "/index": REVIEW,
    }

    def test_every_forbidden_action(self):
        """Refused with 403, and nothing has changed in the database."""
        before = self.everything()
        for path, allowed in self.ACTIONS.items():
            path = path.format(request=self.request, item=self.item)
            for login in ONE_EACH:
                if login in allowed:
                    continue
                with self.subTest(path=path, login=login):
                    status, _, text = self.web.ask(login, "POST", path, {
                        "script": self.app.store.get(self.request)["sent_script"], "text": "x",
                        "code": SCRIPT, "comment": "x", "reminded": True, "role": "boss",
                        "user": "postflow-17", **NAMES})
                    if path.endswith("/test") and path.startswith("/api/requests") \
                            and login in ASK and login != "robin":
                        self.assertEqual(status, 404, text)  # not even their request
                    else:
                        self.assertEqual(status, 403, text)
                        self.assertTrue(json.loads(text)["error"])
        self.assertEqual(self.everything(), before)

    def test_every_action_is_in_the_list(self):
        """A new address in server.py must be added above, with who can use it."""
        import inspect
        source = inspect.getsource(server)
        names = {tuple(path.split("/")[2::2]) for path in self.ACTIONS if path.count("/") == 4}
        for place, found in re.findall(r'r"/api/(\w+)/\(\\d\{1,15\}\)/\(([\w|]+)\)"', source):
            for name in found.split("|"):
                self.assertIn((place, name), names)
        self.assertGreater(len(names), 25)
        desks = source[source.index("shared = {"):source.index("action = {**shared")]
        for name in re.findall(r'"(\w+)": desk\.', desks):
            self.assertTrue({("inbox", name), ("library", name)} & names, name)

    def test_what_each_role_can_do(self):
        """Some of the allowed actions, through postflow."""
        self.answers = [SCRIPT]
        status, _, text = self.web.ask("sasha", "POST", "/api/requests", {"text": REQUEST})
        self.assertEqual(status, 200, text)
        shown = json.loads(self.web.ask("alex", "GET", f"/api/inbox/{self.request}")[2])
        self.assertEqual(shown["from"], "Robin Maple")
        self.assertFalse(shown["can_test"])
        self.assertEqual(self.web.ask("noa", "POST", f"/api/inbox/{self.request}/reject", {
            "script": shown["script"], "comment": "Not this track"})[0], 200)

    def test_the_link_of_a_decision(self):
        done = self.app.listing(person("robin"))[1]["id"]
        self.assertEqual(self.app.show(person("robin"), done)["sent"]["decision"]["link"],
                         f"/#script-{self.item}")


class ApprovedListTest(RolesCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.approve_as("noa", self.send_as("robin"))[0], 200)
        self.item = self.app.store.items()[0]["id"]

    def ask(self, login, method, path, values=None):
        status, _, text = self.web.ask(login, method, path, values)
        return status, json.loads(text)

    def test_search_and_preview_without_code(self):
        found = self.ask("jules", "GET", "/api/approved?q=renomme")[1]
        self.assertEqual([entry["description"] for entry in found["items"]],
                         ["Renomme une piste vidéo"])
        self.assertEqual(self.ask("jules", "GET", "/api/approved?q=zzz")[1]["items"], [])
        path = f"/api/approved/{self.item}"
        shown = self.ask("jules", "GET", path)[1]
        self.assertEqual(shown["name"], NAMES["name"])
        self.assertNotIn("DRY_RUN", json.dumps(shown))  # no code, in any form
        self.assertFalse({"code", "review", "versions", "tests"} & shown.keys())
        self.assertEqual(self.ask("jules", "POST", path + "/try", {"script": 0})[0], 409)
        self.assertEqual(self.ask("jules", "POST", path + "/try",
                                  {"script": shown["script"]})[0], 200)
        for _ in range(1000):
            shown = self.ask("jules", "GET", path)[1]
            if not shown["run"]["busy"]:
                break
        self.assertEqual(shown["preview"]["place"][0], ["Projet", "DEMO"])
        # Each person has their own preview.
        self.assertIsNone(self.ask("robin", "GET", path)[1]["preview"])

    def test_a_withdrawn_script_leaves_the_list(self):
        script = self.app.store.item(self.item)["script_id"]
        self.assertEqual(self.ask("noa", "POST", f"/api/library/{self.item}/withdraw", {})[0], 200)
        for login in ("robin", "alex"):
            self.assertEqual(self.ask(login, "GET", "/api/approved")[1]["items"], [])
            self.assertEqual(self.ask(login, "GET", f"/api/approved/{self.item}")[0], 404)
            for name in ("try", "run"):
                self.assertEqual(self.ask(login, "POST", f"/api/approved/{self.item}/{name}",
                                          {"script": script})[0], 404)

    def test_alone_there_is_no_such_list(self):
        """And the pages are those of before."""
        from tests.test_server import ServerTest
        case = ServerTest()
        case.setUp()
        self.addCleanup(case.doCleanups)
        url = case.start(case.config())
        page = case.get(url + "/")
        self.assertIn('<aside id="list"></aside>', page)
        self.assertIn('<select id="role">', page)
        self.assertNotIn("approved.js", page)
        for path in ("/api/approved", "/approved.js"):
            with self.assertRaises(Exception) as caught, closing(
                    urlopen(url + path)):
                pass
            self.assertEqual(caught.exception.code, 404)
            caught.exception.close()


class OwnRequestTest(RolesCase):
    WANTED = "This is your own request: another person must approve it."

    def test_not_even_a_boss(self):
        number = self.send_as("alex")
        status, answer = self.approve_as("alex", number)
        self.assertEqual(status, 409)
        self.assertIn(self.WANTED, answer["error"])
        self.assertEqual(self.app.store.items(), [])
        self.assertEqual(self.approve_as("noa", number)[0], 200)

    def test_nor_a_new_version_of_it(self):
        self.approve_as("noa", self.send_as("alex"))
        item = self.app.store.items()[0]["id"]
        path = f"/api/library/{item}"
        shown = json.loads(self.web.ask("alex", "GET", path)[2])["review"]
        self.web.ask("alex", "POST", path + "/open", {"script": shown["script"]})
        self.web.ask("alex", "POST", path + "/edit",
                     {"script": shown["script"], "code": SCRIPT.replace("Drone", "Titles")})
        review = self.settle(self.library, item)
        self.assertEqual(self.app.library.show(person("alex"), item)["review"]["blocks"],
                         [self.WANTED])
        # Another person can approve the edit, once they have opened it.
        self.assertEqual(self.app.library.show(person("simone"), item)["review"]["blocks"],
                         ["You have not opened the code."])
        self.assertTrue(review["edited"])

    def test_they_can_still_reject_it(self):
        number = self.send_as("alex")
        script = self.app.store.get(number)["sent_script"]
        self.assertEqual(self.web.ask("alex", "POST", f"/api/inbox/{number}/reject",
                                      {"script": script, "comment": "Not needed"})[0], 200)


class OwnRequestAllowedTest(RolesCase):
    SETTINGS = {"allow_own_approval": True}

    def test_with_the_setting(self):
        self.assertEqual(self.approve_as("alex", self.send_as("alex"))[0], 200)


class ApprovedOnlyTest(RolesCase):
    """Test runs, asked directly: the server only accepts approved code."""

    def test_in_the_library(self):
        self.approve_as("noa", self.send_as("robin"))
        item = self.app.store.items()[0]
        path = f"/api/library/{item['id']}"
        self.web.ask("noa", "POST", path + "/open", {"script": item["script_id"]})
        self.web.ask("noa", "POST", path + "/edit", {
            "script": item["script_id"], "code": SCRIPT.replace("Drone", "Titles")})
        draft = self.settle(self.library, item["id"])["script"]
        self.assertNotEqual(draft, item["script_id"])
        status, _, text = self.web.ask("noa", "POST", path + "/test",
                                       {"script": draft, "reminded": True})
        self.assertEqual(status, 403, text)
        self.assertIn("Only an approved script", text)
        self.assertEqual(self.app.store.tests([draft]), [])

    def test_withdrawn_while_it_waits(self):
        self.approve_as("noa", self.send_as("robin"))
        item = self.app.store.items()[0]
        user = person("noa")
        number = self.app.store.add_test(item["script_id"], user, "x")
        self.app.store.withdraw(item["id"], user)
        self.app.jobs.add_test(number)
        for _ in range(1000):
            row = self.app.store.test(number)
            if row["status"] == "failed":
                break
            time.sleep(0.01)
        self.assertEqual((row["status"], row["error"]), ("failed", "not_approved"))


if __name__ == "__main__":
    unittest.main()
