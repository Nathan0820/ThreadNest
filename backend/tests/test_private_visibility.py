"""S8-02: one per-viewer rule for private accounts, checked at every transition (P11)."""

from app import models
from tests.base import ApiTestCase

PASSWORD = "long-test-password"


class PrivateVisibilityTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = {}
        for name in ("jin", "maya", "omar", "ops"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            self.assertEqual(self.client.post("/users", json={"username": name, **credentials}).status_code, 201)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}
        with self.session_factory() as session:
            session.query(models.User).filter_by(username="ops").update({"is_operator": True})
            session.commit()
        self.call("POST", "/posts", "jin", title="Jin's", content="Older post", published=True)
        self.post = self.call("POST", "/posts", "maya", title="Maya's", content="Members only", published=True).json()["data"]["id"]
        self.draft = self.call("POST", "/posts", "maya", title="Draft", content="Not yet", published=False).json()["data"]["id"]
        self.call("PUT", "/users/maya/follow", "jin")
        # Omar likes Maya's post while her account is public.
        self.call("PUT", f"/posts/{self.post}/like", "omar")

    def call(self, method, path, user, **body):
        return self.client.request(method, path, json=body or None, headers=self.headers[user])

    def sees(self, user):
        """Everything a member can learn about Maya's post and lists, in one comparable dict."""
        status = lambda path: self.call("GET", path, user).status_code
        home = [post["id"] for post in self.call("GET", "/posts", user).json()["items"]]
        return {
            "home": self.post in home,
            "latest": self.call("GET", "/posts/latest", user).json()["data"]["id"] == self.post,
            "post": status(f"/posts/{self.post}"),
            "comments": status(f"/posts/{self.post}/comments"),
            "profile posts": status("/users/maya/posts"),
            "followers": status("/users/maya/followers"),
            "following": status("/users/maya/following"),
        }

    everything = {"home": True, "latest": True, "post": 200, "comments": 200,
                  "profile posts": 200, "followers": 200, "following": 200}
    nothing = {"home": False, "latest": False, "post": 404, "comments": 404,
               "profile posts": 403, "followers": 403, "following": 403}

    def private(self, value=True):
        self.assertEqual(self.call("PUT", "/users/me/privacy", "maya", private=value).status_code, 200)

    def liked_title(self, user):
        return self.call("GET", "/users/me/likes", user).json()["items"][0]["post_title"]

    def test_every_transition_shows_maya_only_to_her_approved_followers(self):
        self.assertEqual(self.sees("omar"), self.everything)
        self.private()
        self.assertEqual(self.sees("omar"), self.nothing)
        self.assertEqual(self.sees("jin"), self.everything)
        self.assertEqual(self.sees("maya"), self.everything)
        # Name and counts stay visible; the like Omar left stays, without the post's title.
        profile = self.call("GET", "/users/maya", "omar").json()
        self.assertEqual((profile["post_count"], profile["follower_count"], profile["is_private"]), (1, 1, True))
        self.assertIsNone(self.liked_title("omar"))
        for method, path in (("PUT", f"/posts/{self.post}/like"), ("DELETE", f"/posts/{self.post}/like")):
            self.assertEqual(self.call(method, path, "omar").status_code, 404)
        comment = self.call("POST", f"/posts/{self.post}/comments", "omar", content="Hi", client_id="omar-0001")
        self.assertEqual(comment.status_code, 404)

        self.call("PUT", "/users/maya/follow", "omar")
        self.assertEqual(self.sees("omar"), self.nothing)
        self.call("PUT", "/users/me/follow-requests/omar", "maya")
        self.assertEqual(self.sees("omar"), self.everything)
        self.assertEqual(self.liked_title("omar"), "Maya's")

        self.call("DELETE", "/users/me/followers/jin", "maya")
        self.assertEqual(self.sees("jin"), self.nothing)
        self.call("PUT", "/users/maya/follow", "jin")
        self.call("DELETE", "/users/me/follow-requests/jin", "maya")
        self.assertEqual(self.sees("jin"), self.nothing)
        following = [post["id"] for post in self.call("GET", "/posts/following", "jin").json()["items"]]
        self.assertNotIn(self.post, following)

        self.private(False)
        self.assertEqual(self.sees("jin"), self.everything)

    def test_a_post_says_whether_its_author_is_private(self):
        author_is_private = lambda: self.call("GET", f"/posts/{self.post}", "jin").json()["data"]["author_is_private"]
        self.assertFalse(author_is_private())
        self.private()
        self.assertTrue(author_is_private())

    def test_approved_followers_still_never_see_drafts(self):
        self.private()
        for user in ("jin", "ops"):
            self.assertEqual(self.call("GET", f"/posts/{self.draft}", user).status_code, 404)
        self.assertEqual(self.call("GET", f"/posts/{self.draft}", "maya").status_code, 200)
        posts = [post["id"] for post in self.call("GET", "/users/maya/posts", "jin").json()["items"]]
        self.assertEqual(posts, [self.post])

    def test_operators_open_a_private_post_by_id_and_see_nothing_else(self):
        self.private()
        self.assertEqual(self.call("GET", f"/posts/{self.post}", "ops").status_code, 200)
        # The post and its comments open for review; feeds, profile posts and lists stay closed.
        self.assertEqual({**self.sees("ops"), "post": 404, "comments": 404}, self.nothing)
        self.assertEqual(self.call("GET", f"/posts/{self.post}/comments", "ops").status_code, 200)
        hidden = self.call("PUT", f"/posts/{self.post}/hidden", "ops", hidden=True, reason="Review")
        self.assertEqual(hidden.status_code, 200, hidden.text)

    def test_following_feed_shows_an_approved_private_author(self):
        self.private()
        following = [post["id"] for post in self.call("GET", "/posts/following", "jin").json()["items"]]
        self.assertEqual(following, [self.post])
