"""S3-04: hidden and deleted content across likes and comments (PRD "Member unpublishes a post")."""
from tests.base import ApiTestCase


class HistoryTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = {}
        for name in ("maya", "jin", "lina"):
            credentials = {"email": f"{name}@example.com", "password": "long-test-password"}
            response = self.client.post("/users", json={"username": name, **credentials})
            self.assertEqual(response.status_code, 201, response.text)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}
        self.post = self.publish("Lake")
        self.sent = 0

    def publish(self, title, user="maya"):
        body = {"title": title, "content": "Still water", "published": True}
        response = self.client.post("/posts", json=body, headers=self.headers[user])
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["data"]

    def set_published(self, published, post=None):
        post = post or self.post
        body = {"title": post["title"], "content": post["content"], "published": published}
        response = self.client.put(f"/posts/{post['id']}", json=body, headers=self.headers["maya"])
        self.assertEqual(response.status_code, 200, response.text)

    def like(self, user, post_id=None):
        path = f"/posts/{post_id or self.post['id']}/like"
        self.assertEqual(self.client.put(path, headers=self.headers[user]).status_code, 200)

    def comment(self, user, content="Lovely", post_id=None):
        self.sent += 1
        body = {"content": content, "client_id": f"client-{self.sent:04d}"}
        response = self.client.post(f"/posts/{post_id or self.post['id']}/comments", json=body, headers=self.headers[user])
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["data"]

    def history(self, kind, user="jin", **params):
        response = self.client.get(f"/users/me/{kind}", params=params, headers=self.headers.get(user, {}))
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def counts(self, user="maya"):
        data = self.client.get(f"/posts/{self.post['id']}", headers=self.headers[user]).json()["data"]
        return data["like_count"], data["comment_count"]

    def test_history_lists_only_my_likes_and_comments_newest_first(self):
        other = self.publish("Forest")
        self.like("jin")
        self.like("jin", other["id"])
        self.like("lina")
        first = self.comment("jin", "First")
        self.comment("lina", "Not mine")
        second = self.comment("jin", "Second", other["id"])
        likes = self.history("likes")["items"]
        self.assertEqual([(i["post_id"], i["post_title"]) for i in likes], [(other["id"], "Forest"), (self.post["id"], "Lake")])
        comments = self.history("comments")["items"]
        self.assertEqual([(c["id"], c["content"], c["post_title"]) for c in comments],
                         [(second["id"], "Second", "Forest"), (first["id"], "First", "Lake")])

    def test_history_pages_by_20(self):
        for index in range(21):
            self.like("jin", self.publish(f"Post {index}")["id"])
            self.comment("jin", f"Comment {index}")
        for kind in ("likes", "comments"):
            first = self.history(kind)
            self.assertEqual(len(first["items"]), 20)
            rest = self.history(kind, cursor=first["next_cursor"])
            self.assertIsNone(rest["next_cursor"])
            seen = [str(i.get("id", i["post_id"])) for i in first["items"] + rest["items"]]
            self.assertEqual(len(set(seen)), 21, kind)

    def test_unpublish_hides_interactions_history_removes_them_and_republish_restores_survivors(self):
        self.like("jin")
        self.like("lina")
        jins = self.comment("jin", "From Jin")
        self.comment("lina", "From Lina")
        self.assertEqual(self.counts(), (2, 2))

        self.set_published(False)
        # Hidden from others, including through their own interactions.
        for user in ("jin", "lina"):
            self.assertEqual(self.client.get(f"/posts/{self.post['id']}", headers=self.headers[user]).status_code, 404)
            self.assertEqual(self.client.get(f"/posts/{self.post['id']}/comments", headers=self.headers[user]).status_code, 404)
        self.assertEqual(self.history("likes")["items"][0]["post_title"], None)
        hidden = self.history("comments")["items"][0]
        self.assertEqual((hidden["post_title"], hidden["content"]), (None, "From Jin"))
        self.assertNotIn("Lake", str(self.history("likes")) + str(self.history("comments")))
        # The owner still sees everything on their draft.
        self.assertEqual(self.counts(), (2, 2))

        # Jin removes both from private history while the post is hidden.
        path = f"/users/me/likes/{self.post['id']}"
        self.assertEqual(self.client.delete(path, headers=self.headers["jin"]).status_code, 204)
        self.assertEqual(self.client.delete(path, headers=self.headers["jin"]).status_code, 204)
        comment_path = f"/users/me/comments/{jins['id']}"
        self.assertEqual(self.client.delete(comment_path, headers=self.headers["jin"]).status_code, 204)
        self.assertEqual(self.client.delete(comment_path, headers=self.headers["jin"]).status_code, 404)
        self.assertEqual(self.history("likes")["items"], [])
        self.assertEqual(self.history("comments")["items"], [])

        self.set_published(True)
        self.assertEqual(self.counts("jin"), (1, 1))
        comments = self.client.get(f"/posts/{self.post['id']}/comments", headers=self.headers["jin"]).json()["items"]
        self.assertEqual([c["content"] for c in comments], ["From Lina"])

    def test_history_deletes_reveal_nothing_and_touch_only_my_rows(self):
        lina = self.comment("lina", "Hers")
        self.like("lina")
        draft = self.client.post("/posts", json={"title": "Secret", "content": "x", "published": False},
                                 headers=self.headers["maya"]).json()["data"]
        # Unliking a missing post, a draft and a post Jin never liked look the same.
        for post_id in (999999, draft["id"], self.post["id"]):
            self.assertEqual(self.client.delete(f"/users/me/likes/{post_id}", headers=self.headers["jin"]).status_code, 204)
        self.assertEqual(self.client.delete(f"/users/me/comments/{lina['id']}", headers=self.headers["jin"]).status_code, 404)
        self.assertEqual(self.counts(), (1, 1))

    def test_guests_have_no_history(self):
        for path in ("/users/me/likes", "/users/me/comments"):
            self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.delete("/users/me/likes/1").status_code, 401)
        self.assertEqual(self.client.delete("/users/me/comments/1").status_code, 401)

    def test_deleting_a_post_or_account_clears_history_and_counts(self):
        other = self.publish("Lina's", user="lina")
        self.like("jin")
        self.comment("jin")
        self.like("jin", other["id"])
        self.comment("jin", post_id=other["id"])
        self.assertEqual(self.client.delete(f"/posts/{self.post['id']}", headers=self.headers["maya"]).status_code, 204)
        self.assertEqual([i["post_id"] for i in self.history("likes")["items"]], [other["id"]])
        self.assertEqual([i["post_id"] for i in self.history("comments")["items"]], [other["id"]])

        response = self.client.post("/users/me/delete", json={"username": "jin", "password": "long-test-password"},
                                    headers=self.headers["jin"])
        self.assertEqual(response.status_code, 204, response.text)
        data = self.client.get(f"/posts/{other['id']}", headers=self.headers["lina"]).json()["data"]
        self.assertEqual((data["like_count"], data["comment_count"]), (0, 0))
