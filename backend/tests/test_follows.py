"""S4-02: follow and unfollow, counts, both paged lists and account deletion."""

from app import models
from tests.base import ApiTestCase

PASSWORD = "long-test-password"


class FollowTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = {}
        for name in ("jin", "maya", "omar"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            self.assertEqual(self.client.post("/users", json={"username": name, **credentials}).status_code, 201)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}

    def call(self, method, path, user="jin", **params):
        return self.client.request(method, path, params=params, headers=self.headers[user])

    def names(self, path, user="jin", **params):
        response = self.call("GET", path, user, **params)
        self.assertEqual(response.status_code, 200, response.text)
        return [person["username"] for person in response.json()["items"]]

    def test_sprint_4_demo_leaves_only_mayas_follow(self):
        body = self.call("PUT", "/users/maya/follow").json()
        self.assertEqual((body["follower_count"], body["followed_by_me"], body["follows_me"]), (1, True, False))
        self.assertEqual(self.names("/users/jin/following"), ["maya"])
        self.assertEqual(self.names("/users/maya/followers", user="maya"), ["jin"])
        # Maya sees Jin follows her, so the button says Follow back.
        self.assertTrue(self.call("GET", "/users/jin", "maya").json()["follows_me"])
        self.call("PUT", "/users/jin/follow", "maya")
        body = self.call("DELETE", "/users/maya/follow").json()
        self.assertEqual((body["follower_count"], body["following_count"], body["followed_by_me"]), (0, 1, False))
        self.assertEqual(self.names("/users/maya/following"), ["jin"])
        self.assertEqual(self.names("/users/jin/following"), [])
        with self.session_factory() as session:
            rows = [(row.follower.username, row.followed.username) for row in session.query(models.Follow)]
        self.assertEqual(rows, [("maya", "jin")])

    def test_repeats_change_nothing_and_self_follows_are_rejected(self):
        for _ in range(2):
            self.assertEqual(self.call("PUT", "/users/maya/follow").json()["follower_count"], 1)
        for _ in range(2):
            self.assertEqual(self.call("DELETE", "/users/maya/follow").json()["follower_count"], 0)
        self.assertEqual(self.call("PUT", "/users/JIN/follow").status_code, 400)
        self.assertEqual(self.call("PUT", "/users/nobody/follow").status_code, 404)
        self.assertEqual(self.client.put("/users/maya/follow").status_code, 401)
        self.assertEqual(self.client.get("/users/maya/followers").status_code, 401)

    def test_lists_page_newest_first_with_the_viewers_state(self):
        self.call("PUT", "/users/maya/follow", "jin")
        self.call("PUT", "/users/maya/follow", "omar")
        self.call("PUT", "/users/omar/follow", "jin")
        first = self.call("GET", "/users/maya/followers", "jin", limit=1).json()
        self.assertEqual([p["username"] for p in first["items"]], ["omar"])
        self.assertEqual(self.names("/users/maya/followers", cursor=first["next_cursor"]), ["jin"])
        # Jin follows Omar, and Omar doesn't follow Jin back.
        omar = first["items"][0]
        self.assertEqual((omar["followed_by_me"], omar["follows_me"]), (True, False))
        self.assertEqual(self.call("GET", "/users/maya/followers", cursor="bad").status_code, 422)
        # The history router still owns /users/me/*.
        self.assertEqual(self.call("GET", "/users/me/likes").status_code, 200)

    def test_account_deletion_removes_both_sides(self):
        self.call("PUT", "/users/maya/follow", "jin")
        self.call("PUT", "/users/jin/follow", "maya")
        deleted = self.client.post(
            "/users/me/delete", json={"username": "jin", "password": PASSWORD}, headers=self.headers["jin"]
        )
        self.assertEqual(deleted.status_code, 204)
        body = self.call("GET", "/users/maya", "omar").json()
        self.assertEqual((body["follower_count"], body["following_count"]), (0, 0))
        self.assertEqual(self.names("/users/maya/following", "omar"), [])
