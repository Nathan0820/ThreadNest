"""S6-02: operators hide and un-hide posts, and every change is audited."""

from unittest.mock import patch

from app import models
from scripts import set_operator
from tests.base import ApiTestCase

PASSWORD = "long-test-password"


class OperatorTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = {}
        for name in ("jin", "maya", "omar"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            self.assertEqual(self.client.post("/users", json={"username": name, **credentials}).status_code, 201)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}
        with patch.object(set_operator, "SessionLocal", self.session_factory):
            self.assertEqual(set_operator.main(["Omar"]), 0)
        self.post_id = self.call("POST", "/posts", "jin", 201, json={"title": "Lake", "content": "Still water"}).json()["data"]["id"]
        self.call("PUT", "/users/jin/follow")
        self.call("PUT", f"/posts/{self.post_id}/like")

    def call(self, method, path, user="maya", expected=200, **kwargs):
        response = self.client.request(method, path, headers=self.headers[user], **kwargs)
        self.assertEqual(response.status_code, expected, response.text)
        return response

    def hide(self, hidden=True, user="omar", expected=200, reason="Spam link"):
        return self.call("PUT", f"/posts/{self.post_id}/hidden", user, expected, json={"hidden": hidden, "reason": reason})

    def seen_by_maya(self):
        ids = lambda path: [post["id"] for post in self.call("GET", path).json()["items"]]
        return {
            "feed": self.post_id in ids("/posts"),
            "following": self.post_id in ids("/posts/following"),
            "profile": self.post_id in ids("/users/jin/posts"),
            "count": self.call("GET", "/users/jin").json()["post_count"],
            "post": self.client.get(f"/posts/{self.post_id}", headers=self.headers["maya"]).status_code,
        }

    def audit(self):
        with self.session_factory() as db:
            return [(row.operator_id is not None, row.action, row.reason) for row in db.query(models.ModerationAction).order_by(models.ModerationAction.id)]

    def test_hidden_posts_disappear_for_members_and_return_when_un_hidden(self):
        visible = {"feed": True, "following": True, "profile": True, "count": 1, "post": 200}
        self.assertEqual(self.seen_by_maya(), visible)
        self.assertTrue(self.hide().json()["data"]["hidden"])
        self.assertEqual(self.seen_by_maya(), {"feed": False, "following": False, "profile": False, "count": 0, "post": 404})
        kinds = lambda: [entry["kind"] for entry in self.call("GET", "/users/me/activity", "jin").json()["items"]]
        self.assertEqual(kinds(), ["follow"])
        self.assertIsNone(self.call("GET", "/users/me/likes").json()["items"][0]["post_title"])
        self.call("POST", f"/posts/{self.post_id}/comments", "maya", 404, json={"content": "Hi", "client_id": "client-0001"})
        # The author still sees it, flagged, and republishing doesn't escape the hide.
        self.assertTrue(self.call("GET", f"/posts/{self.post_id}", "jin").json()["data"]["hidden"])
        self.call("PUT", f"/posts/{self.post_id}", "jin", json={"title": "Lake", "content": "Still water", "published": True})
        self.assertEqual(self.seen_by_maya()["post"], 404)
        self.assertTrue(self.call("GET", f"/posts/{self.post_id}", "omar").json()["data"]["hidden"])
        self.assertFalse(self.hide(False, reason="Link was fine").json()["data"]["hidden"])
        self.assertEqual(self.seen_by_maya(), visible)
        self.assertEqual(kinds(), ["like", "follow"])
        self.assertEqual(self.audit(), [(True, "hide", "Spam link"), (True, "unhide", "Link was fine")])

    def test_only_operators_with_a_reason_can_hide_and_repeats_log_nothing(self):
        self.hide(user="maya", expected=403)
        self.hide(user="jin", expected=403)
        self.hide(reason="  ", expected=422)
        self.hide()
        self.hide()
        self.hide(False)
        self.hide(False)
        self.assertEqual([action for _, action, _ in self.audit()], ["hide", "unhide"])
        with patch.object(set_operator, "SessionLocal", self.session_factory):
            self.assertEqual(set_operator.main(["omar", "--revoke"]), 0)
            self.assertEqual(set_operator.main(["nobody"]), 1)
        self.hide(expected=403)

    def test_drafts_stay_private_from_operators_and_the_audit_outlives_the_post(self):
        draft = self.call("POST", "/posts", "jin", 201, json={"title": "Note", "content": "Private", "published": False}).json()["data"]["id"]
        self.call("PUT", f"/posts/{draft}/hidden", "omar", 404, json={"hidden": True, "reason": "x"})
        self.hide()
        self.call("DELETE", f"/posts/{self.post_id}", "jin", 204)
        self.assertEqual(self.audit(), [(True, "hide", "Spam link")])
        with self.session_factory() as db:
            self.assertIsNone(db.query(models.ModerationAction).one().post_id)

    def test_the_audit_log_is_for_operators_only_and_pages_newest_first(self):
        self.call("GET", "/moderation/actions", "maya", 404)
        self.hide()
        self.hide(False, reason="Link was fine")
        self.hide(reason="Spam again")
        first = self.call("GET", "/moderation/actions", "omar", params={"limit": 2}).json()
        self.assertEqual([(i["action"], i["reason"]) for i in first["items"]], [("hide", "Spam again"), ("unhide", "Link was fine")])
        self.assertEqual(first["items"][0] | {"id": 0, "created_at": ""}, {
            "id": 0, "created_at": "", "action": "hide", "reason": "Spam again", "operator_username": "omar",
            "post_id": self.post_id, "post_title": "Lake", "post_author_username": "jin", "post_hidden": True,
        })
        rest = self.call("GET", "/moderation/actions", "omar", params={"cursor": first["next_cursor"]}).json()
        self.assertEqual([i["reason"] for i in rest["items"]], ["Spam link"])
        # Moved to drafts by its author: the title is private again.
        self.call("PUT", f"/posts/{self.post_id}", "jin", json={"title": "Lake", "content": "Still water", "published": False})
        self.assertIsNone(self.call("GET", "/moderation/actions", "omar").json()["items"][0]["post_title"])
