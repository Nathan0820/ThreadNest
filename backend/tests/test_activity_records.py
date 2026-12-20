"""S5-01: follows, likes and comments record Activity; undoing or deleting them removes it."""

from app import models
from tests.base import ApiTestCase

PASSWORD = "long-test-password"


class ActivityRecordTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = {}
        for name in ("jin", "maya"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            self.assertEqual(self.client.post("/users", json={"username": name, **credentials}).status_code, 201)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}
        self.post_id = self.call("POST", "/posts", "jin", json={"title": "Lake", "content": "Still water"}).json()["data"]["id"]

    def call(self, method, path, user="maya", expected=None, **kwargs):
        response = self.client.request(method, path, headers=self.headers[user], **kwargs)
        if expected:
            self.assertEqual(response.status_code, expected, response.text)
        return response

    def comment(self, user="maya", client_id="client-0001"):
        body = {"content": "Lovely", "client_id": client_id}
        return self.call("POST", f"/posts/{self.post_id}/comments", user, 201, json=body).json()["data"]["id"]

    def entries(self):
        with self.session_factory() as session:
            rows = session.query(models.Activity).order_by(models.Activity.id)
            return [(r.recipient_id, r.actor_id, r.kind, r.post_id, r.comment_id, r.read_at) for r in rows]

    def test_each_action_records_one_unread_entry_for_the_other_member(self):
        jin, maya = 1, 2
        for _ in range(2):  # Repeats and retried comments add nothing.
            self.call("PUT", "/users/jin/follow", expected=200)
            self.call("PUT", f"/posts/{self.post_id}/like", expected=200)
            comment_id = self.comment()
        self.assertEqual(self.entries(), [
            (jin, maya, "follow", None, None, None),
            (jin, maya, "like", self.post_id, None, None),
            (jin, maya, "comment", self.post_id, comment_id, None),
        ])

    def test_acting_on_your_own_post_records_nothing(self):
        self.call("PUT", f"/posts/{self.post_id}/like", "jin", 200)
        self.comment("jin")
        self.assertEqual(self.entries(), [])

    def test_undoing_an_action_removes_its_entry_and_redoing_adds_a_new_one(self):
        self.call("PUT", "/users/jin/follow", expected=200)
        self.call("PUT", f"/posts/{self.post_id}/like", expected=200)
        first = self.comment(client_id="client-0001")
        second = self.comment(client_id="client-0002")
        self.call("DELETE", "/users/jin/follow", expected=200)
        self.call("DELETE", f"/posts/{self.post_id}/like", expected=200)
        self.call("DELETE", f"/posts/{self.post_id}/comments/{first}", expected=204)
        self.call("DELETE", f"/users/me/comments/{second}", expected=204)
        self.assertEqual(self.entries(), [])
        self.call("PUT", f"/posts/{self.post_id}/like", expected=200)
        self.assertEqual([entry[2] for entry in self.entries()], ["like"])
        self.call("DELETE", f"/users/me/likes/{self.post_id}", expected=204)
        self.assertEqual(self.entries(), [])

    def test_deleting_the_post_or_an_account_removes_entries(self):
        self.call("PUT", "/users/jin/follow", expected=200)
        self.call("PUT", f"/posts/{self.post_id}/like", expected=200)
        self.comment()
        self.call("DELETE", f"/posts/{self.post_id}", "jin", 204)
        self.assertEqual([entry[2] for entry in self.entries()], ["follow"])
        self.call("POST", "/users/me/delete", expected=204, json={"username": "maya", "password": PASSWORD})
        self.assertEqual(self.entries(), [])
