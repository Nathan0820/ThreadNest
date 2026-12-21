import time
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from PIL import Image
from sqlalchemy import event

from app import models
from app.storage import StorageError, get_storage, photo_key
from tests.base import ApiTestCase


class PostPhotoTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.auth = {}
        for name in ("jin", "maya", "omar"):
            creds = {"email": f"{name}@example.com", "password": "photo-test-password"}
            self.client.post("/users", json={"username": name, **creds})
            token = self.client.post("/login", json=creds).json()["access_token"]
            self.auth[name] = {"Authorization": f"Bearer {token}"}

    def photo(self, who="jin", color="teal"):
        data = BytesIO()
        Image.new("RGB", (40, 30), color).save(data, "JPEG")
        response = self.client.post("/photos", content=data.getvalue(), headers={**self.auth[who], "Content-Type": "image/jpeg"})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def post(self, photo_ids, who="jin", **fields):
        body = {"title": "Morning", "content": "Two views", "photo_ids": photo_ids, **fields}
        return self.client.post("/posts", json=body, headers=self.auth[who])

    def files(self):
        return sorted(path.stem for path in Path(self.media_root).rglob("*.jpg"))

    def rows(self):
        with self.session_factory() as db:
            return {row.id: (row.post_id, row.position) for row in db.query(models.PostPhoto)}

    def get(self, path, who):
        return self.client.get(path, headers=self.auth[who] if who else {})

    def test_post_carries_photos_in_order_with_working_links(self):
        first, second = self.photo(), self.photo(color="navy")
        created = self.post([second, first])
        self.assertEqual(created.status_code, 201, created.text)
        post_id = created.json()["data"]["id"]
        self.assertEqual([p["id"] for p in created.json()["data"]["photos"]], [second, first])
        photos = self.get(f"/posts/{post_id}", "maya").json()["data"]["photos"]
        self.assertEqual([(p["id"], p["width"], p["height"]) for p in photos], [(second, 40, 30), (first, 40, 30)])
        image = self.client.get(photos[0]["url"])
        self.assertEqual((image.status_code, image.headers["content-type"]), (200, "image/jpeg"))
        self.assertIn("private", image.headers["cache-control"])
        for path in ("/posts", "/posts/latest", "/users/jin/posts", "/posts/mine"):
            body = self.get(path, "maya" if path != "/posts/mine" else "jin").json()
            item = body["data"] if "data" in body else body["items"][0]
            self.assertEqual([p["id"] for p in item["photos"]], [second, first], path)

    def test_links_expire_and_cannot_be_forged(self):
        post_id = self.post([self.photo()]).json()["data"]["id"]
        url = self.get(f"/posts/{post_id}", "maya").json()["data"]["photos"][0]["url"]
        parts = urlsplit(url)
        query = {key: value[0] for key, value in parse_qs(parts.query).items()}
        other = self.photo()
        for path, params in (
            (parts.path, {**query, "signature": "0" * 64}),
            (parts.path, {**query, "signature": "é"}),
            (parts.path, {**query, "expires": str(int(query["expires"]) + 60)}),
            (f"/media/{photo_key(other)}", query),
        ):
            self.assertEqual(self.client.get(path, params=params).status_code, 404)
        with patch("app.routers.photos.time.time", return_value=time.time() + 301):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_only_readers_of_the_post_get_links(self):
        self.assertEqual(self.client.put("/users/jin/follow", headers=self.auth["maya"]).status_code, 200)
        post_id = self.post([self.photo()]).json()["data"]["id"]
        self.assertEqual(self.get(f"/posts/{post_id}", None).status_code, 401)
        self.assertEqual(self.client.put("/users/me/privacy", json={"private": True}, headers=self.auth["jin"]).status_code, 200)
        self.assertEqual(self.get(f"/posts/{post_id}", "omar").status_code, 404)
        self.assertEqual(self.get("/posts", "omar").json()["items"], [])
        self.assertEqual(len(self.get(f"/posts/{post_id}", "maya").json()["data"]["photos"]), 1)
        self.client.put(f"/posts/{post_id}", json={"title": "Morning", "content": "Two views", "published": False}, headers=self.auth["jin"])
        self.assertEqual(self.get(f"/posts/{post_id}", "maya").status_code, 404)
        self.assertEqual(len(self.get(f"/posts/{post_id}", "jin").json()["data"]["photos"]), 1)
        self.client.put(f"/posts/{post_id}", json={"title": "Morning", "content": "Two views"}, headers=self.auth["jin"])
        with self.session_factory() as db:
            db.query(models.User).filter_by(username="omar").update({"is_operator": True})
            db.commit()
        hidden = self.client.put(f"/posts/{post_id}/hidden", json={"hidden": True, "reason": "Check"}, headers=self.auth["omar"])
        self.assertEqual(hidden.status_code, 200, hidden.text)
        self.assertEqual(self.get(f"/posts/{post_id}", "maya").status_code, 404)

    def test_only_own_unclaimed_photos_can_be_attached(self):
        mine, theirs = self.photo(), self.photo("maya")
        used = self.photo()
        self.assertEqual(self.post([used]).status_code, 201)
        extra = [self.photo() for _ in range(4)]
        for ids in ([theirs], [used], [mine, mine], extra + [mine], ["f" * 32], ["not-hex"]):
            with self.subTest(ids=ids):
                self.assertEqual(self.post(ids).status_code, 422)
        self.assertEqual(self.rows()[mine], (None, 0))

    def test_editing_reorders_keeps_or_drops_photos(self):
        a, b, c = self.photo(), self.photo(), self.photo()
        post_id = self.post([a, b, c]).json()["data"]["id"]
        path, body = f"/posts/{post_id}", {"title": "Morning", "content": "Edited"}
        kept = self.client.put(path, json=body, headers=self.auth["jin"]).json()["data"]["photos"]
        self.assertEqual([p["id"] for p in kept], [a, b, c])
        edited = self.client.put(path, json={**body, "photo_ids": [c, a]}, headers=self.auth["jin"])
        self.assertEqual([p["id"] for p in edited.json()["data"]["photos"]], [c, a])
        self.assertEqual(self.rows(), {c: (post_id, 0), a: (post_id, 1)})
        self.assertEqual(self.files(), sorted([a, c]))
        self.assertEqual(self.client.put(path, json={**body, "photo_ids": [b]}, headers=self.auth["jin"]).status_code, 422)

    def test_deleting_a_post_removes_its_files(self):
        a, b = self.photo(), self.photo()
        post_id = self.post([a]).json()["data"]["id"]
        self.assertEqual(self.client.delete(f"/posts/{post_id}", headers=self.auth["jin"]).status_code, 204)
        self.assertEqual(self.files(), [b])
        self.assertEqual(self.rows(), {b: (None, 0)})

    def test_a_failed_file_delete_leaves_an_unclaimed_row_for_the_sweep(self):
        a = self.photo()
        post_id = self.post([a]).json()["data"]["id"]
        with patch.object(type(get_storage()), "delete", side_effect=StorageError("down")):
            self.assertEqual(self.client.delete(f"/posts/{post_id}", headers=self.auth["jin"]).status_code, 204)
        self.assertEqual(self.rows(), {a: (None, 0)})
        self.assertEqual(self.files(), [a])

    def test_deleting_the_account_removes_every_file(self):
        self.post([self.photo(), self.photo()])
        self.photo()
        kept = self.photo("maya")
        response = self.client.post("/users/me/delete", json={"username": "jin", "password": "photo-test-password"}, headers=self.auth["jin"])
        self.assertEqual(response.status_code, 204, response.text)
        self.assertEqual(self.files(), [kept])
        self.assertEqual(list(self.rows()), [kept])

    def test_a_feed_page_reads_photos_with_one_query(self):
        for _ in range(3):
            self.post([self.photo(), self.photo()])
        statements = []
        listener = lambda *args: statements.append(args[2])  # noqa: E731
        event.listen(self.engine, "before_cursor_execute", listener)
        self.addCleanup(event.remove, self.engine, "before_cursor_execute", listener)
        items = self.get("/posts", "maya").json()["items"]
        self.assertEqual([len(item["photos"]) for item in items], [2, 2, 2])
        self.assertEqual(sum("FROM post_photos" in sql for sql in statements), 1)
