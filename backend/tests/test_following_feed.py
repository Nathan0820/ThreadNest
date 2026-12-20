"""S4-03: the Following feed shows followed authors' published posts only."""

from datetime import datetime, timedelta, timezone

from app import models
from tests.base import ApiTestCase
PASSWORD = "long-test-password"
BASE_TIME = datetime(2026, 12, 1, tzinfo=timezone.utc)


class FollowingFeedTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers, self.ids = {}, {}
        for name in ("jin", "maya", "omar"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            response = self.client.post("/users", json={"username": name, **credentials})
            self.ids[name] = response.json()["id"]
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}
        # Maya: 25 published and 10 drafts, interleaved with Omar's and Jin's posts.
        # Pairs share a created_at, so paging relies on the ID tie-breaker.
        plan = [("maya", True)] * 25 + [("maya", False)] * 10 + [("omar", True)] * 10 + [("jin", True)] * 5
        plan = plan[0::3] + plan[1::3] + plan[2::3]
        with self.session_factory() as session:
            for index, (author, published) in enumerate(plan):
                session.add(models.Post(
                    title=f"Post {index}", content="Body", published=published, author_id=self.ids[author],
                    created_at=BASE_TIME - timedelta(seconds=index // 2),
                ))
            session.commit()
            rows = session.query(models.Post).filter_by(author_id=self.ids["maya"], published=True).all()
            self.maya_ids = [post.id for post in sorted(rows, key=lambda p: (p.created_at, p.id), reverse=True)]
        self.call("PUT", "/users/maya/follow")

    def call(self, method, path, user="jin", body=None, **params):
        return self.client.request(method, path, params=params, json=body, headers=self.headers[user])

    def feed(self, user="jin", **params):
        response = self.call("GET", "/posts/following", user, **params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_pages_cover_followed_published_posts_exactly_once(self):
        first = self.feed()
        # Drafts and other authors are filtered before LIMIT, so page one is full.
        self.assertEqual(len(first["items"]), 20)
        second = self.feed(cursor=first["next_cursor"])
        self.assertIsNone(second["next_cursor"])
        items = first["items"] + second["items"]
        self.assertEqual([post["id"] for post in items], self.maya_ids)
        self.assertEqual({post["author_username"] for post in items}, {"maya"})
        self.assertIn("like_count", items[0])

    def test_empty_when_following_nobody(self):
        self.assertEqual(self.feed("omar"), {"items": [], "next_cursor": None})

    def test_unpublish_and_unfollow_remove_posts(self):
        post_id = self.maya_ids[0]
        response = self.call("PUT", f"/posts/{post_id}", "maya", {"title": "Post", "content": "Body", "published": False})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn(post_id, [post["id"] for post in self.feed(limit=50)["items"]])
        self.assertEqual(len(self.feed(limit=50)["items"]), 24)
        self.call("DELETE", "/users/maya/follow")
        self.assertEqual(self.feed()["items"], [])

    def test_requires_sign_in_and_a_valid_cursor(self):
        self.assertEqual(self.client.get("/posts/following").status_code, 401)
        self.assertEqual(self.call("GET", "/posts/following", cursor="nope").status_code, 422)
