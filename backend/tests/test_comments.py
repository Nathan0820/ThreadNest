"""S3-03: one level of comments, totals and author controls (PRD P3-P4)."""
from datetime import datetime, timedelta, timezone

from app import models
from tests.base import ApiTestCase


class CommentTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = {}
        for name in ("maya", "jin", "lina"):
            credentials = {"email": f"{name}@example.com", "password": "long-test-password"}
            response = self.client.post("/users", json={"username": name, **credentials})
            self.assertEqual(response.status_code, 201, response.text)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}
        self.post = self.create_post()
        self.sent = 0

    def create_post(self, published=True):
        body = {"title": "Lake", "content": "Still water", "published": published}
        response = self.client.post("/posts", json=body, headers=self.headers["maya"])
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["data"]

    def path(self, post_id=None, comment_id=None):
        path = f"/posts/{post_id or self.post['id']}/comments"
        return path + (f"/{comment_id}" if comment_id else "")

    def comment(self, user="jin", content="Lovely", post_id=None, client_id=None):
        self.sent += 1
        body = {"content": content, "client_id": client_id or f"client-{self.sent:04d}"}
        return self.client.post(self.path(post_id), json=body, headers=self.headers.get(user, {}))

    def comments(self, user="jin", post_id=None, **params):
        return self.client.get(self.path(post_id), params=params, headers=self.headers.get(user, {}))

    def post_state(self, user="jin"):
        data = self.client.get(f"/posts/{self.post['id']}", headers=self.headers[user]).json()["data"]
        return data["comment_count"], data["comments_open"]

    def set_open(self, value, user="maya"):
        path = f"/posts/{self.post['id']}/comments-open"
        return self.client.put(path, json={"open": value}, headers=self.headers[user])

    def test_members_comment_and_everyone_sees_the_total(self):
        self.assertEqual((self.post["comment_count"], self.post["comments_open"]), (0, True))
        response = self.comment(content="  Lovely view  ")
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()["data"]
        self.assertEqual((data["content"], data["author_username"], data["updated_at"]), ("Lovely view", "jin", None))
        self.assertNotIn("client_id", data)
        self.assertEqual(self.comment(user="maya", content="Thanks!").status_code, 201)  # own post
        for user in ("maya", "jin", "lina"):
            with self.subTest(user=user):
                self.assertEqual(self.post_state(user), (2, True))
                self.assertEqual([c["content"] for c in self.comments(user).json()["items"]], ["Lovely view", "Thanks!"])
        feed = self.client.get("/posts", headers=self.headers["lina"]).json()["items"]
        self.assertEqual(feed[0]["comment_count"], 2)

    def test_guests_can_neither_read_nor_write(self):
        self.comment()
        self.assertEqual(self.comments(user="guest").status_code, 401)
        self.assertEqual(self.comment(user="guest").status_code, 401)

    def test_content_is_trimmed_and_limited_to_1000_characters(self):
        for content in ("", "   ", "a" * 1001, "😀" * 1001):
            with self.subTest(length=len(content)):
                self.assertEqual(self.comment(content=content).status_code, 422)
        for content in ("a" * 1000, "😀" * 1000):
            with self.subTest(length=len(content)):
                self.assertEqual(self.comment(content=content).status_code, 201)
        bad = self.client.post(self.path(), json={"content": "Hi", "client_id": "x"}, headers=self.headers["jin"])
        self.assertEqual(bad.status_code, 422)
        extra = self.client.post(
            self.path(), json={"content": "Hi", "client_id": "client-9999", "author_id": 1}, headers=self.headers["jin"]
        )
        self.assertEqual(extra.status_code, 422)

    def test_a_retried_submission_creates_one_comment(self):
        first = self.comment(client_id="retry-0001")
        retry = self.comment(content="Lovely (resent)", client_id="retry-0001")
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(retry.json()["data"], first.json()["data"])
        self.assertEqual(self.post_state(), (1, True))
        # Another member may use the same client_id; keys are per author.
        self.assertEqual(self.comment(user="lina", client_id="retry-0001").status_code, 201)
        # Reusing a key on another post is refused, not silently answered with the old comment.
        other = self.create_post()
        self.assertEqual(self.comment(client_id="retry-0001", post_id=other["id"]).status_code, 409)

    def test_comments_are_oldest_first_in_pages_of_20(self):
        with self.session_factory() as session:
            author = session.query(models.User).filter_by(username="jin").one().id
            start = datetime(2026, 12, 1, tzinfo=timezone.utc)
            # Pairs share a timestamp, so the id tie-breaker decides their order.
            session.add_all(
                models.Comment(post_id=self.post["id"], author_id=author, content=f"Comment {i:02}",
                               client_id=f"seed-{i:04d}", created_at=start + timedelta(seconds=i // 2))
                for i in range(45)
            )
            session.commit()
        sizes, contents, cursor = [], [], None
        for _ in range(5):
            page = self.comments(**({"cursor": cursor} if cursor else {})).json()
            sizes.append(len(page["items"]))
            contents += [c["content"] for c in page["items"]]
            cursor = page["next_cursor"]
            if not cursor:
                break
        self.assertEqual(sizes, [20, 20, 5])
        self.assertEqual(contents, [f"Comment {i:02}" for i in range(45)])
        self.assertEqual(self.post_state()[0], 45)
        for params in ({"limit": "0"}, {"limit": "51"}, {"cursor": "garbage"}):
            with self.subTest(params=params):
                self.assertEqual(self.comments(**params).status_code, 422)

    def test_only_the_author_can_edit_or_delete_a_comment(self):
        comment = self.comment().json()["data"]
        path = self.path(comment_id=comment["id"])
        for user in ("lina", "maya"):  # another member, and the post's owner
            with self.subTest(user=user):
                self.assertEqual(self.client.put(path, json={"content": "Hijacked"}, headers=self.headers[user]).status_code, 403)
                self.assertEqual(self.client.delete(path, headers=self.headers[user]).status_code, 403)
        edited = self.client.put(path, json={"content": " Even lovelier "}, headers=self.headers["jin"])
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual(edited.json()["data"]["content"], "Even lovelier")
        self.assertIsNotNone(edited.json()["data"]["updated_at"])
        self.assertEqual(self.client.put(path, json={"content": ""}, headers=self.headers["jin"]).status_code, 422)
        self.assertEqual(self.client.delete(path, headers=self.headers["jin"]).status_code, 204)
        self.assertEqual(self.client.delete(path, headers=self.headers["jin"]).status_code, 404)
        self.assertEqual(self.post_state(), (0, True))

    def test_a_comment_is_only_reachable_through_its_own_post(self):
        comment = self.comment().json()["data"]
        other = self.create_post()
        path = self.path(post_id=other["id"], comment_id=comment["id"])
        self.assertEqual(self.client.put(path, json={"content": "Moved"}, headers=self.headers["jin"]).status_code, 404)
        self.assertEqual(self.client.delete(path, headers=self.headers["jin"]).status_code, 404)

    def test_closing_keeps_comments_readable_and_removable_and_reopening_restores_them(self):
        kept = self.comment(content="Before closing").json()["data"]
        removed = self.comment(content="Also before").json()["data"]
        self.assertEqual(self.set_open(False, user="jin").status_code, 403)
        closed = self.set_open(False)
        self.assertEqual(closed.status_code, 200, closed.text)
        self.assertFalse(closed.json()["data"]["comments_open"])
        self.assertEqual(self.comment().status_code, 409)
        self.assertEqual(self.comment(user="maya").status_code, 409)
        self.assertEqual(len(self.comments(user="lina").json()["items"]), 2)
        edit = self.client.put(self.path(comment_id=kept["id"]), json={"content": "Edited"}, headers=self.headers["jin"])
        self.assertEqual(edit.status_code, 409)
        self.assertEqual(self.client.delete(self.path(comment_id=removed["id"]), headers=self.headers["jin"]).status_code, 204)
        self.assertEqual(self.post_state(), (1, False))
        self.assertEqual(self.set_open(True).status_code, 200)
        self.assertEqual(self.comment(content="After reopening").status_code, 201)
        self.assertEqual([c["content"] for c in self.comments().json()["items"]], ["Before closing", "After reopening"])

    def test_drafts_hide_comments_from_others_and_take_none(self):
        draft = self.create_post(published=False)
        self.assertEqual(self.comments(post_id=draft["id"]).status_code, 404)
        self.assertEqual(self.comment(post_id=draft["id"]).status_code, 404)
        self.assertEqual(self.comment(user="maya", post_id=draft["id"]).status_code, 409)
        self.assertEqual(self.comments(user="maya", post_id=draft["id"]).json()["items"], [])
        self.assertEqual(self.comments(post_id=999999).status_code, 404)

    def test_deleting_a_post_or_account_removes_its_comments(self):
        self.comment(content="On Maya's post")
        jins = self.client.post("/posts", json={"title": "Jin", "content": "Mine"}, headers=self.headers["jin"]).json()["data"]
        self.comment(user="lina", post_id=jins["id"], content="On Jin's post")
        self.comment(user="lina", content="Lina stays")
        body = {"username": "jin", "password": "long-test-password"}
        self.assertEqual(self.client.post("/users/me/delete", json=body, headers=self.headers["jin"]).status_code, 204)
        self.assertEqual([c["content"] for c in self.comments(user="maya").json()["items"]], ["Lina stays"])
        self.assertEqual(self.client.delete(f"/posts/{self.post['id']}", headers=self.headers["maya"]).status_code, 204)
        with self.session_factory() as session:
            self.assertEqual(session.query(models.Comment).count(), 0)
