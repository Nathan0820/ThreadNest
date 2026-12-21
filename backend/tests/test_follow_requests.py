"""S8-01: private accounts, follow requests, approval and Remove follower."""

from app import models
from tests.base import ApiTestCase

PASSWORD = "long-test-password"


class FollowRequestTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = {}
        for name in ("jin", "maya", "omar"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            self.assertEqual(self.client.post("/users", json={"username": name, **credentials}).status_code, 201)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}

    def call(self, method, path, user, **body):
        return self.client.request(method, path, json=body or None, headers=self.headers[user])

    def private(self, user, value=True):
        response = self.call("PUT", "/users/me/privacy", user, private=value)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["is_private"], value)

    def rows(self):
        with self.session_factory() as session:
            follows = {(r.follower.username, r.followed.username) for r in session.query(models.Follow)}
            names = {u.id: u.username for u in session.query(models.User)}
            requests = {(names[r.requester_id], names[r.owner_id]) for r in session.query(models.FollowRequest)}
            activity = sorted((a.kind, a.actor.username, names[a.recipient_id]) for a in session.query(models.Activity))
        return follows, requests, activity

    def test_following_a_private_account_sends_one_request_and_keeps_existing_followers(self):
        self.call("PUT", "/users/maya/follow", "jin")
        self.private("maya")
        for _ in range(2):
            body = self.call("PUT", "/users/maya/follow", "omar").json()
        self.assertEqual(
            (body["is_private"], body["requested_by_me"], body["followed_by_me"], body["follower_count"]),
            (True, True, False, 1),
        )
        self.assertEqual(self.rows(), (
            {("jin", "maya")},
            {("omar", "maya")},
            [("follow", "jin", "maya"), ("follow_request", "omar", "maya")],
        ))
        # Jin already follows, so following again changes nothing.
        self.assertFalse(self.call("PUT", "/users/maya/follow", "jin").json()["requested_by_me"])
        self.assertEqual(self.call("GET", "/users/me/activity", "maya").json()["items"][0]["kind"], "follow_request")

    def test_only_the_owner_approves_and_a_request_becomes_one_follow(self):
        self.private("maya")
        self.assertEqual(self.call("PUT", "/users/me/follow-requests/omar", "maya").status_code, 404)
        self.call("PUT", "/users/maya/follow", "omar")
        # Jin has no request from Omar, so he can't approve Omar's request to Maya.
        self.assertEqual(self.call("PUT", "/users/me/follow-requests/omar", "jin").status_code, 404)
        for _ in range(2):
            self.assertEqual(self.call("PUT", "/users/me/follow-requests/omar", "maya").status_code, 204)
        self.assertEqual(self.rows(), ({("omar", "maya")}, set(), [("follow", "omar", "maya")]))
        body = self.call("GET", "/users/maya", "omar").json()
        self.assertEqual((body["followed_by_me"], body["requested_by_me"], body["follower_count"]), (True, False, 1))

    def test_decline_and_cancel_remove_the_request_and_its_activity(self):
        self.private("maya")
        self.call("PUT", "/users/maya/follow", "omar")
        self.assertEqual(self.call("DELETE", "/users/me/follow-requests/omar", "maya").status_code, 204)
        self.assertEqual(self.rows(), (set(), set(), []))
        self.assertFalse(self.call("GET", "/users/maya", "omar").json()["requested_by_me"])
        self.call("PUT", "/users/maya/follow", "omar")
        self.assertFalse(self.call("DELETE", "/users/maya/follow", "omar").json()["requested_by_me"])
        self.assertEqual(self.rows(), (set(), set(), []))

    def test_remove_follower_ends_only_that_follow(self):
        self.call("PUT", "/users/maya/follow", "jin")
        self.call("PUT", "/users/maya/follow", "omar")
        self.call("PUT", "/users/jin/follow", "maya")
        for _ in range(2):
            self.assertEqual(self.call("DELETE", "/users/me/followers/jin", "maya").status_code, 204)
        follows, _, activity = self.rows()
        self.assertEqual(follows, {("omar", "maya"), ("maya", "jin")})
        self.assertNotIn(("follow", "jin", "maya"), activity)
        self.assertEqual(self.call("DELETE", "/users/me/followers/nobody", "maya").status_code, 404)

    def test_going_public_approves_every_pending_request(self):
        self.private("maya")
        self.call("PUT", "/users/maya/follow", "omar")
        self.call("PUT", "/users/maya/follow", "jin")
        self.private("maya", False)
        self.assertEqual(self.rows(), (
            {("omar", "maya"), ("jin", "maya")}, set(), [("follow", "jin", "maya"), ("follow", "omar", "maya")],
        ))
        # Public again: following is immediate.
        self.call("DELETE", "/users/maya/follow", "jin")
        self.assertTrue(self.call("PUT", "/users/maya/follow", "jin").json()["followed_by_me"])

    def test_privacy_needs_a_signed_in_member_and_a_boolean(self):
        self.assertEqual(self.client.put("/users/me/privacy", json={"private": True}).status_code, 401)
        self.assertEqual(self.call("PUT", "/users/me/privacy", "maya", private="yes please").status_code, 422)
        self.assertEqual(self.call("PUT", "/users/me/privacy", "maya", private=True, username="jin").status_code, 422)
        self.assertFalse(self.call("GET", "/users/me", "jin").json()["is_private"])
        self.assertEqual(self.client.put("/users/me/follow-requests/omar").status_code, 401)

    def test_deleting_a_requester_removes_the_request(self):
        self.private("maya")
        self.call("PUT", "/users/maya/follow", "omar")
        deleted = self.call("POST", "/users/me/delete", "omar", username="omar", password=PASSWORD)
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(self.rows(), (set(), set(), []))
