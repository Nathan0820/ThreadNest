"""S3-01: post likes and viewer state."""
from app import models
from tests.base import ApiTestCase


class LikeTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = {}
        for name in ("alice", "bobby", "carol"):
            credentials = {"email": f"{name}@example.com", "password": "long-test-password"}
            response = self.client.post("/users", json={"username": name, **credentials})
            self.assertEqual(response.status_code, 201, response.text)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}
        self.post = self.create()

    def create(self, published=True, owner="alice"):
        body = {"title": "Lake", "content": "Still water", "published": published}
        response = self.client.post("/posts", json=body, headers=self.headers[owner])
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["data"]

    def like(self, user, post_id=None, method="PUT"):
        path = f"/posts/{post_id or self.post['id']}/like"
        return self.client.request(method, path, headers=self.headers.get(user, {}))

    def state(self, user, post_id=None):
        data = self.client.get(f"/posts/{post_id or self.post['id']}", headers=self.headers[user]).json()["data"]
        return data["like_count"], data["liked_by_me"]

    def like_rows(self):
        with self.session_factory() as session:
            return session.query(models.Like).count()

    def test_new_posts_start_with_no_likes(self):
        self.assertEqual((self.post["like_count"], self.post["liked_by_me"]), (0, False))
        self.assertEqual(self.state("bobby"), (0, False))

    def test_liking_twice_adds_one_like_seen_by_other_members(self):
        for _ in range(2):
            response = self.like("bobby")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual((response.json()["data"]["like_count"], response.json()["data"]["liked_by_me"]), (1, True))
        self.assertEqual(self.like_rows(), 1)
        self.assertEqual(self.state("bobby"), (1, True))
        self.assertEqual(self.state("carol"), (1, False))
        self.assertEqual(self.state("alice"), (1, False))

    def test_unliking_twice_leaves_zero(self):
        self.like("bobby")
        self.like("carol")
        for _ in range(2):
            response = self.like("bobby", method="DELETE")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual((response.json()["data"]["like_count"], response.json()["data"]["liked_by_me"]), (1, False))
        self.assertEqual(self.state("carol"), (1, True))
        # Unliking a post never liked is also fine.
        self.assertEqual(self.like("alice", method="DELETE").status_code, 200)
        self.assertEqual(self.like_rows(), 1)

    def test_guests_cannot_like_or_unlike(self):
        for method in ("PUT", "DELETE"):
            with self.subTest(method=method):
                self.assertEqual(self.like("guest", method=method).status_code, 401)
        self.assertEqual(self.like_rows(), 0)

    def test_drafts_and_missing_posts_cannot_be_liked_by_others(self):
        draft = self.create(published=False)
        for post_id in (draft["id"], 999999):
            for method in ("PUT", "DELETE"):
                with self.subTest(post_id=post_id, method=method):
                    self.assertEqual(self.like("bobby", post_id, method).status_code, 404)
        self.assertEqual(self.like_rows(), 0)

    def test_feeds_show_counts_and_each_viewers_own_state(self):
        other = self.create()
        self.like("bobby")
        self.like("carol")
        self.like("carol", other["id"])
        for user, expected in (("bobby", {self.post["id"]: (2, True), other["id"]: (1, False)}),
                               ("carol", {self.post["id"]: (2, True), other["id"]: (1, True)})):
            with self.subTest(user=user):
                items = self.client.get("/posts", headers=self.headers[user]).json()["items"]
                self.assertEqual({i["id"]: (i["like_count"], i["liked_by_me"]) for i in items}, expected)
        mine = self.client.get("/posts/mine", headers=self.headers["alice"]).json()["items"]
        self.assertEqual({i["id"]: i["like_count"] for i in mine}, {self.post["id"]: 2, other["id"]: 1})
        latest = self.client.get("/posts/latest", headers=self.headers["carol"]).json()["data"]
        self.assertEqual((latest["id"], latest["like_count"], latest["liked_by_me"]), (other["id"], 1, True))

    def test_editing_a_post_keeps_its_likes(self):
        self.like("bobby")
        body = {"title": "Lake", "content": "Edited", "published": True}
        response = self.client.put(f"/posts/{self.post['id']}", json=body, headers=self.headers["alice"])
        self.assertEqual(response.json()["data"]["like_count"], 1)

    def test_deleting_a_post_removes_its_likes(self):
        self.like("bobby")
        self.assertEqual(self.client.delete(f"/posts/{self.post['id']}", headers=self.headers["alice"]).status_code, 204)
        self.assertEqual(self.like_rows(), 0)

    def test_deleting_an_account_removes_its_likes_and_likes_on_its_posts(self):
        bobby_post = self.create(owner="bobby")
        self.like("bobby")  # bobby likes alice's post
        self.like("carol", bobby_post["id"])  # carol likes bobby's post
        self.like("carol")  # survives
        body = {"username": "bobby", "password": "long-test-password"}
        self.assertEqual(self.client.post("/users/me/delete", json=body, headers=self.headers["bobby"]).status_code, 204)
        self.assertEqual(self.like_rows(), 1)
        self.assertEqual(self.state("carol"), (1, True))
