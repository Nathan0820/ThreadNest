"""S7-04, S8-04: deleting an account removes its rows from every table and leaves other members correct."""

from unittest.mock import patch

from sqlalchemy import func, text

from app import mail, models
from app.database import Base
from scripts import set_operator
from tests.base import ApiTestCase

PASSWORD = "long-test-password"


class AccountDeletionTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(mail, "send", lambda *args: None))
        self.headers, self.ids = {}, {}
        for name in ("maya", "jin", "omar"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            response = self.client.post("/users", json={"username": name, **credentials})
            self.assertEqual(response.status_code, 201)
            self.ids[name] = response.json()["id"]
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}
        with patch.object(set_operator, "SessionLocal", self.session_factory):
            self.assertEqual(set_operator.main(["maya"]), 0)
            self.assertEqual(set_operator.main(["omar"]), 0)

    def call(self, method, path, user="maya", expected=200, **kwargs):
        response = self.client.request(method, path, headers=self.headers[user], **kwargs)
        self.assertEqual(response.status_code, expected, response.text)
        return response

    def post(self, user, title):
        return self.call("POST", "/posts", user, 201, json={"title": title, "content": "Body"}).json()["data"]["id"]

    def comment(self, user, post_id, client_id):
        self.call("POST", f"/posts/{post_id}/comments", user, 201, json={"content": "Hi", "client_id": client_id})

    def test_deleting_maya_touches_every_table_and_leaves_jin_correct(self):
        mayas, jins = self.post("maya", "Maya’s"), self.post("jin", "Jin’s")
        for follower, followed in (("maya", "jin"), ("jin", "maya"), ("omar", "jin")):
            self.call("PUT", f"/users/{followed}/follow", follower)
        self.call("PUT", f"/posts/{jins}/like", "maya")
        self.call("PUT", f"/posts/{jins}/like", "omar")
        self.call("PUT", f"/posts/{mayas}/like", "jin")
        self.comment("maya", jins, "maya-on-jin")
        self.comment("omar", jins, "omar-on-jin")
        self.comment("jin", mayas, "jin-on-maya")
        # Maya is an operator: her decisions stay in the audit log without her name.
        self.call("PUT", f"/posts/{jins}/hidden", "maya", json={"hidden": True, "reason": "Check"})
        self.call("PUT", f"/posts/{jins}/hidden", "maya", json={"hidden": False, "reason": "Fine"})
        self.call("PUT", f"/posts/{mayas}/hidden", "omar", json={"hidden": True, "reason": "Spam"})
        # Follow requests on both sides: Maya asks private Omar, and Omar asks Maya once she is private.
        for user in ("omar", "maya"):
            self.call("PUT", "/users/me/privacy", user, json={"private": True})
        self.call("PUT", "/users/omar/follow", "maya")
        self.call("PUT", "/users/maya/follow", "omar")
        with self.session_factory() as db:
            self.assertEqual(db.query(models.FollowRequest).count(), 2)
            self.assertEqual(db.query(models.Activity).filter_by(kind="follow_request").count(), 2)
        self.call("POST", "/users/me/verification", expected=202)
        with self.session_factory() as db:
            db.get(models.User, self.ids["maya"]).email_verified_at = func.now()
            db.commit()
        self.assertEqual(self.client.post("/password-recovery", json={"email": "maya@example.com"}).status_code, 202)
        self.client.post("/login", json={"email": "maya@example.com", "password": "wrong-password-x"})
        with self.session_factory() as db:
            # Two verify links and one reset link, so the sweep below really checks account_tokens.
            self.assertEqual(db.query(models.AccountToken).filter_by(user_id=self.ids["maya"]).count(), 3)

        self.call("POST", "/users/me/delete", expected=204, json={"username": "maya", "password": PASSWORD})

        maya = self.ids["maya"]
        with self.session_factory() as db:
            # Every column that points at users, including ones added later, holds no trace of Maya.
            for table in Base.metadata.sorted_tables:
                for column in table.columns:
                    if any(key.column.table.name == "users" for key in column.foreign_keys):
                        count = db.execute(text(f"SELECT COUNT(*) FROM {table.name} WHERE {column.name} = :id"), {"id": maya}).scalar()
                        self.assertEqual(count, 0, f"{table.name}.{column.name}")
            self.assertIsNone(db.get(models.Post, mayas))
            self.assertEqual(db.query(models.Comment).filter_by(post_id=mayas).count(), 0)
            self.assertEqual(db.query(models.RateLimit).filter(models.RateLimit.key.contains("maya")).count(), 0)
            self.assertEqual(db.query(models.RateLimit).filter_by(key=f"write:user:{maya}").count(), 0)
            actions = db.query(models.ModerationAction).order_by(models.ModerationAction.id).all()
            self.assertEqual([(a.operator_id, a.post_id) for a in actions],
                             [(None, jins), (None, jins), (self.ids["omar"], None)])

        post = self.call("GET", f"/posts/{jins}", "jin").json()["data"]
        self.assertEqual((post["like_count"], post["comment_count"]), (1, 1))
        self.assertEqual(self.call("GET", f"/posts/{jins}/comments", "jin").json()["items"][0]["author_username"], "omar")
        profile = self.call("GET", "/users/jin", "jin").json()
        self.assertEqual((profile["follower_count"], profile["following_count"], profile["post_count"]), (1, 0, 1))
        actors = {item["actor_username"] for item in self.call("GET", "/users/me/activity", "jin").json()["items"]}
        self.assertEqual(actors, {"omar"})
        self.assertEqual(self.call("GET", "/users/me/activity", "omar").json()["items"], [])
        self.assertFalse(self.call("GET", "/users/jin", "omar").json()["requested_by_me"])
        log = self.call("GET", "/moderation/actions", "omar").json()["items"]
        self.assertEqual(len(log), 3)
        self.assertEqual({item["operator_username"] for item in log}, {None, "omar"})
        self.call("GET", "/users/me", "maya", 401)
        self.call("GET", "/users/maya", "jin", 404)

    def test_a_new_account_with_the_same_email_starts_fresh(self):
        for _ in range(4):
            self.client.post("/login", json={"email": "maya@example.com", "password": "wrong-password-x"})
        self.call("POST", "/users/me/delete", expected=204, json={"username": "maya", "password": PASSWORD})
        credentials = {"email": "maya@example.com", "password": PASSWORD}
        self.assertEqual(self.client.post("/users", json={"username": "maya2", **credentials}).status_code, 201)
        self.assertFalse(self.client.get("/users/me", headers={
            "Authorization": "Bearer " + self.client.post("/login", json=credentials).json()["access_token"]
        }).json()["email_verified"])
        for _ in range(4):
            self.assertEqual(self.client.post("/login", json={**credentials, "password": "wrong-password-x"}).status_code, 401)
