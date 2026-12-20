"""S5-02: the private Activity list and marking one entry read."""

from sqlalchemy import event

from tests.base import ApiTestCase

PASSWORD = "long-test-password"


class ActivityApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = {}
        for name in ("jin", "maya"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            self.assertEqual(self.client.post("/users", json={"username": name, **credentials}).status_code, 201)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}

    def call(self, method, path, user="maya", expected=200, **kwargs):
        response = self.client.request(method, path, headers=self.headers[user], **kwargs)
        self.assertEqual(response.status_code, expected, response.text)
        return response

    def post(self, title="Lake"):
        return self.call("POST", "/posts", "jin", 201, json={"title": title, "content": "Still water"}).json()["data"]["id"]

    def activity(self, user="jin", **params):
        return self.call("GET", "/users/me/activity", user, params=params).json()

    def test_sprint_5_demo(self):
        post_id = self.post()
        self.call("PUT", "/users/jin/follow")
        self.call("PUT", f"/posts/{post_id}/like")
        body = {"content": "Count me in.", "client_id": "client-0001"}
        self.call("POST", f"/posts/{post_id}/comments", expected=201, json=body)
        page = self.activity()
        self.assertIsNone(page["next_cursor"])
        comment, like, follow = page["items"]
        self.assertEqual(
            {key: comment[key] for key in ("kind", "actor_username", "post_id", "post_title", "comment_content", "read")},
            {"kind": "comment", "actor_username": "maya", "post_id": post_id, "post_title": "Lake",
             "comment_content": "Count me in.", "read": False},
        )
        self.assertEqual((like["kind"], like["post_title"], like["comment_content"]), ("like", "Lake", None))
        self.assertEqual((follow["kind"], follow["post_id"], follow["followed_by_me"]), ("follow", None, False))
        # Opening the comment and the follower's profile marks only those two read; repeating is harmless.
        for entry in (comment, follow, follow):
            self.call("PUT", f"/users/me/activity/{entry['id']}/read", "jin", 204)
        self.assertEqual([entry["read"] for entry in self.activity()["items"]], [True, False, True])
        self.call("PUT", "/users/maya/follow", "jin")
        self.assertTrue(self.activity()["items"][-1]["followed_by_me"])
        # Undoing the like removes it; moving the post to drafts hides the comment until it's published again.
        self.call("DELETE", f"/posts/{post_id}/like")
        self.call("PUT", f"/posts/{post_id}", "jin", json={"title": "Lake", "content": "Still water", "published": False})
        self.assertEqual([entry["kind"] for entry in self.activity()["items"]], ["follow"])
        self.call("PUT", f"/posts/{post_id}", "jin", json={"title": "Lake", "content": "Still water", "published": True})
        self.assertEqual([entry["kind"] for entry in self.activity()["items"]], ["comment", "follow"])

    def test_activity_is_private_to_its_recipient(self):
        self.call("PUT", "/users/jin/follow")
        entry_id = self.activity()["items"][0]["id"]
        self.assertEqual(self.activity("maya")["items"], [])
        self.call("PUT", f"/users/me/activity/{entry_id}/read", "maya", 404)
        self.call("PUT", "/users/me/activity/999/read", "jin", 404)
        self.assertFalse(self.activity()["items"][0]["read"])
        self.assertEqual(self.client.get("/users/me/activity").status_code, 401)
        self.assertEqual(self.client.put(f"/users/me/activity/{entry_id}/read").status_code, 401)
        self.call("GET", "/users/me/activity", "jin", 422, params={"cursor": "not-a-cursor"})

    def test_pages_hide_drafted_posts_before_the_limit_with_a_fixed_number_of_queries(self):
        posts = [self.post(f"Post {number}") for number in range(25)]
        for post_id in posts:
            self.call("PUT", f"/posts/{post_id}/like")
        first = self.activity()
        self.assertEqual(len(first["items"]), 20)
        rest = self.activity(cursor=first["next_cursor"])
        self.assertEqual((len(rest["items"]), rest["next_cursor"]), (5, None))
        self.assertEqual([e["post_title"] for e in first["items"] + rest["items"]], [f"Post {n}" for n in range(24, -1, -1)])
        for post_id in posts[5:]:
            self.call("PUT", f"/posts/{post_id}", "jin", json={"title": "Draft", "content": "Hidden", "published": False})
        self.assertEqual([e["post_title"] for e in self.activity()["items"]], [f"Post {n}" for n in range(4, -1, -1)])

        statements = []
        listener = lambda *args: statements.append(args[2])  # noqa: E731
        event.listen(self.engine, "before_cursor_execute", listener)
        self.addCleanup(event.remove, self.engine, "before_cursor_execute", listener)
        self.activity(limit=1)
        small = len(statements)
        statements.clear()
        self.activity(limit=20)
        self.assertEqual(len(statements), small)

    def test_unread_count_and_mark_all_as_read_are_private_and_safe_to_repeat(self):
        post_id = self.post()
        self.call("PUT", "/users/jin/follow")
        self.call("PUT", f"/posts/{post_id}/like")
        self.call("PUT", "/users/maya/follow", "jin")
        unread = lambda user="jin": self.call("GET", "/users/me/activity/unread", user).json()["count"]  # noqa: E731
        self.assertEqual((unread(), unread("maya")), (2, 1))
        # A drafted post's entries aren't counted, matching the list.
        self.call("PUT", f"/posts/{post_id}", "jin", json={"title": "Lake", "content": "Still water", "published": False})
        self.assertEqual(unread(), 1)
        for _ in range(2):
            self.call("PUT", "/users/me/activity/read", "jin", 204)
        self.assertEqual((unread(), unread("maya")), (0, 1))
        # Republishing doesn't bring back the like as new.
        self.call("PUT", f"/posts/{post_id}", "jin", json={"title": "Lake", "content": "Still water", "published": True})
        self.assertEqual(unread(), 0)
        self.assertTrue(all(entry["read"] for entry in self.activity()["items"]))
        self.assertEqual(self.client.get("/users/me/activity/unread").status_code, 401)
        self.assertEqual(self.client.put("/users/me/activity/read").status_code, 401)
