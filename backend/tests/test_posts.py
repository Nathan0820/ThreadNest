from datetime import datetime, timezone

from app import models
from tests.base import ApiTestCase


class PostOwnershipTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = []
        self.users = []
        for name in ("alice", "bobby"):
            credentials = {"email": f"{name}@example.com", "password": "long-test-password"}
            response = self.client.post("/users", json={"username": name, **credentials})
            self.assertEqual(response.status_code, 201, response.text)
            self.users.append(response.json()["id"])
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers.append({"Authorization": f"Bearer {token}"})
        self.payload = {"title": "First post", "content": "Hello world", "published": True}

    def create(self, owner=0, **changes):
        response = self.client.post("/posts", json={**self.payload, **changes}, headers=self.headers[owner])
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["data"]

    def test_account_removal_requires_password_and_only_deletes_owned_content(self):
        self.create(owner=1)
        self.create(owner=1, published=False)
        other = self.create()
        path = "/users/me/delete"
        auth = self.headers[1]
        body = {"username": "bobby", "password": "long-test-password"}
        self.assertEqual(self.client.post(path, json=body).status_code, 401)
        stale = self.client.post(path, headers=self.headers[0], json=body)
        self.assertEqual(stale.status_code, 409)
        bad = self.client.post(path, headers=auth, json={**body, "password": "wrong"})
        self.assertEqual(bad.status_code, 403)
        invalid = self.client.post(path, headers=auth, json={**body, "id": self.users[0]})
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn(body["password"], invalid.text)
        self.assertEqual(len(self.client.get("/posts/mine", headers=auth).json()["items"]), 2)
        self.assertEqual(self.client.post(path, headers=auth, json=body).status_code, 204)
        self.assertEqual(self.client.get("/users/me", headers=auth).status_code, 401)
        self.assertEqual(self.client.get("/posts/mine", headers=self.headers[0]).json()["items"], [other])
        with self.session_factory() as session:
            self.assertEqual(session.query(models.Post).count(), 1)
        # SQLite can assign the deleted numeric ID to the next registration.
        signup = self.client.post("/users", json={
            **body, "email": "bobby@example.com"
        })
        self.assertEqual(signup.status_code, 201)
        self.assertEqual(self.client.get("/users/me", headers=auth).status_code, 401)

    def test_anonymous_writes_require_authentication(self):
        for method, path, body in (("POST", "/posts", self.payload), ("PUT", "/posts/1", self.payload), ("DELETE", "/posts/1", None)):
            with self.subTest(method=method):
                response = self.client.request(method, path, json=body)
                self.assertEqual(response.status_code, 401, response.text)
                self.assertEqual(response.headers["www-authenticate"], "Bearer")
        self.assertEqual(self.client.get("/posts", headers=self.headers[1]).json()["items"], [])

    def test_author_can_create_update_and_delete(self):
        post = self.create()
        self.assertEqual(post["author_id"], self.users[0])
        path = f"/posts/{post['id']}"
        changed = self.client.put(path, json={**self.payload, "content": "Updated"}, headers=self.headers[0])
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(changed.json()["data"]["content"], "Updated")
        self.assertEqual(changed.json()["data"]["author_id"], self.users[0])
        deleted = self.client.delete(path, headers=self.headers[0])
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(deleted.content, b"")
        self.assertEqual(self.client.get(path, headers=self.headers[1]).status_code, 404)

    def test_post_text_limits_are_enforced_by_the_api(self):
        post = self.create(title="  " + "t" * 120 + "  ", content="c" * 2000)
        self.assertEqual(post["title"], "t" * 120)
        invalid = (
            {"title": "t" * 121}, {"content": "c" * 2001},
            {"title": "   "}, {"content": "\n\t "}, {"title": ""},
        )
        path = f"/posts/{post['id']}"
        for change in invalid:
            body = {**self.payload, **change}
            with self.subTest(change=change):
                created = self.client.post("/posts", json=body, headers=self.headers[0])
                self.assertEqual(created.status_code, 422, created.text)
                replaced = self.client.put(path, json=body, headers=self.headers[0])
                self.assertEqual(replaced.status_code, 422, replaced.text)
        self.assertEqual(len(self.client.get("/posts", headers=self.headers[0]).json()["items"]), 1)

    def test_limits_count_emoji_once_and_trim_unicode_spaces(self):
        # The browser counts code points too, so both sides agree on emoji.
        post = self.create(title="😀" * 120, content="🧵" * 2000)
        self.assertEqual(post["title"], "😀" * 120)
        path = f"/posts/{post['id']}"
        invalid = (
            {"title": "😀" * 121}, {"content": "🧵" * 2001},
            {"title": "\u00a0\u3000"}, {"content": "\u2028 \t"},
        )
        for change in invalid:
            body = {**self.payload, **change}
            with self.subTest(change=change):
                self.assertEqual(self.client.post("/posts", json=body, headers=self.headers[0]).status_code, 422)
                self.assertEqual(self.client.put(path, json=body, headers=self.headers[0]).status_code, 422)
        # A rejected edit leaves the original post as it was.
        self.assertEqual(self.client.get(path, headers=self.headers[0]).json()["data"], post)

    def test_first_publish_dates_a_draft_and_republishing_keeps_that_date(self):
        draft = self.create(title="Draft", published=False)
        older = self.create(title="Older")
        path = f"/posts/{draft['id']}"

        def save(**changes):
            response = self.client.put(path, json={**self.payload, "title": "Draft", **changes}, headers=self.headers[0])
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()["data"]["created_at"]

        def home():
            return [post["id"] for post in self.client.get("/posts", headers=self.headers[1]).json()["items"]]

        self.assertEqual(save(published=False), draft["created_at"])
        published_at = save()
        self.assertGreater(published_at, older["created_at"])
        self.assertEqual(home(), [draft["id"], older["id"]])
        newer = self.create(title="Newer")
        self.assertEqual(save(content="Edited"), published_at)
        self.assertEqual(save(published=False), published_at)
        self.assertEqual(save(), published_at)
        self.assertEqual(home(), [newer["id"], draft["id"], older["id"]])

    def test_a_post_published_before_the_flag_existed_keeps_its_date(self):
        # The previous API version, still running during a rollout, doesn't set ever_published.
        post = self.create()
        with self.session_factory() as session:
            session.query(models.Post).update({"ever_published": False})
            session.commit()
        for published in (False, True):
            changed = self.client.put(f"/posts/{post['id']}", json={**self.payload, "published": published}, headers=self.headers[0])
            self.assertEqual(changed.json()["data"]["created_at"], post["created_at"])

    def test_other_user_cannot_change_post(self):
        post = self.create()
        path = f"/posts/{post['id']}"
        self.assertEqual(self.client.put(path, json=self.payload, headers=self.headers[1]).status_code, 403)
        self.assertEqual(self.client.delete(path, headers=self.headers[1]).status_code, 403)
        self.assertEqual(self.client.get(path, headers=self.headers[1]).json()["data"], post)

    def test_client_cannot_spoof_or_transfer_authorship(self):
        post = self.create()
        for field in ("author_id", "owner_id"):
            with self.subTest(field=field):
                body = {**self.payload, field: self.users[1]}
                self.assertEqual(self.client.post("/posts", json=body, headers=self.headers[0]).status_code, 422)
                self.assertEqual(self.client.put(f"/posts/{post['id']}", json=body, headers=self.headers[0]).status_code, 422)
        self.assertEqual(len(self.client.get("/posts", headers=self.headers[1]).json()["items"]), 1)

    def test_drafts_are_only_visible_to_their_author(self):
        post = self.create(published=False)
        path = f"/posts/{post['id']}"
        self.assertEqual(self.client.get("/posts", headers=self.headers[1]).json()["items"], [])
        self.assertEqual(self.client.get("/posts/latest", headers=self.headers[1]).status_code, 404)
        self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.get(path, headers=self.headers[1]).status_code, 404)
        self.assertEqual(self.client.get(path, headers=self.headers[0]).json()["data"], post)
        for method in ("PUT", "DELETE"):
            response = self.client.request(method, path, headers=self.headers[1], json=self.payload if method == "PUT" else None)
            self.assertEqual(response.status_code, 404, response.text)
        self.assertEqual(self.client.get("/posts", headers=self.headers[0]).json()["items"], [])

    def test_unassigned_legacy_posts_are_preserved_but_not_editable(self):
        with self.session_factory() as session:
            legacy = models.Post(**self.payload, created_at=datetime.now(timezone.utc))
            session.add(legacy)
            session.commit()
            identity = legacy.id
        path = f"/posts/{identity}"
        response = self.client.get(path, headers=self.headers[1])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsNone(response.json()["data"]["author_id"])
        self.assertEqual(self.client.put(path, json=self.payload, headers=self.headers[0]).status_code, 403)
        self.assertEqual(self.client.delete(path, headers=self.headers[0]).status_code, 403)

    def test_latest_and_list_use_database_with_deterministic_order(self):
        self.assertEqual(self.client.get("/posts/latest", headers=self.headers[1]).status_code, 404)
        first = self.create()
        second = self.create(owner=1)
        self.create(published=False)
        with self.session_factory() as session:
            session.query(models.Post).update({"created_at": datetime(2026, 1, 1, tzinfo=timezone.utc)})
            session.commit()
        posts = self.client.get("/posts", headers=self.headers[1]).json()["items"]
        self.assertEqual([post["id"] for post in posts], [second["id"], first["id"]])
        self.assertEqual(self.client.get("/posts/latest", headers=self.headers[1]).json()["data"], posts[0])
        self.client.delete(f"/posts/{second['id']}", headers=self.headers[1])
        self.assertEqual(self.client.get("/posts/latest", headers=self.headers[1]).json()["data"]["id"], first["id"])

    def test_missing_posts_and_invalid_ids(self):
        for method in ("GET", "PUT", "DELETE"):
            for identity in (9999, 0, -1, 2147483648):
                with self.subTest(method=method, identity=identity):
                    response = self.client.request(method, f"/posts/{identity}", headers=self.headers[0], json=self.payload if method == "PUT" else None)
                    self.assertEqual(response.status_code, 404 if identity == 9999 else 422, response.text)

    def test_guests_cannot_read_published_posts(self):
        post = self.create()
        for path in ("/posts", "/posts/latest", f"/posts/{post['id']}"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 401)
                self.assertNotIn(post["content"], response.text)
                self.assertEqual(self.client.get(path, headers=self.headers[1]).status_code, 200)

    def test_invalid_token_is_rejected_on_post_routes(self):
        post = self.create()
        headers = {"Authorization": "Bearer invalid-token"}
        for path in ("/posts", "/posts/latest", f"/posts/{post['id']}"):
            self.assertEqual(self.client.get(path, headers=headers).status_code, 401)

    def test_mine_requires_authentication_and_never_lists_another_authors_drafts(self):
        own_public = self.create()
        own_draft = self.create(published=False)
        self.create(owner=1)
        self.create(owner=1, published=False)
        self.assertEqual(self.client.get("/posts/mine").status_code, 401)
        mine = self.client.get("/posts/mine", headers=self.headers[0])
        self.assertEqual(mine.status_code, 200)
        self.assertEqual({p["id"] for p in mine.json()["items"]}, {own_public["id"], own_draft["id"]})
        for published, expected in (("true", own_public), ("false", own_draft)):
            response = self.client.get("/posts/mine?published=" + published, headers=self.headers[0])
            self.assertEqual(response.json()["items"], [expected])
        self.assertEqual(self.client.get("/posts/mine", headers={"Authorization": "Bearer invalid"}).status_code, 401)

    def test_post_authorship_contains_username_without_private_account_fields(self):
        post = self.create()
        self.assertEqual(post["author_username"], "alice")
        for path in ("/posts", "/posts/latest", "/posts/" + str(post["id"]), "/posts/mine"):
            response = self.client.get(path, headers=self.headers[0])
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("alice@example.com", response.text)
            self.assertNotIn("password_hash", response.text)

    def test_text_the_database_cannot_store_is_a_422(self):
        post = self.create()
        # Raw JSON: a client may escape a NUL character or half of a surrogate pair.
        for text in (r"a\u0000b", r"a\ud800b"):
            for path, body in (
                ("/posts", f'{{"title": "{text}", "content": "x"}}'),
                ("/posts", f'{{"title": "x", "content": "{text}"}}'),
                (f"/posts/{post['id']}/comments", f'{{"content": "{text}", "client_id": "nul-comment"}}'),
                ("/posts", f'{{"title": "x", "content": "x", "{text}": 1}}'),
            ):
                with self.subTest(path=path, body=body):
                    response = self.client.post(
                        path, content=body, headers={**self.headers[0], "Content-Type": "application/json"})
                    self.assertEqual(response.status_code, 422, response.text)
                    self.assertNotIn("input", response.json()["detail"][0])
