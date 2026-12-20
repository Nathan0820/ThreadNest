from io import BytesIO

from PIL import Image

from tests.base import ApiTestCase


class PictureTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.headers = {}
        for name in ("mira", "kai"):
            creds = {
                "email": f"{name}@example.com",
                "password": "picture-test-password",
            }
            self.client.post("/users", json={"username": name, **creds})
            token = self.client.post("/login", json=creds).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}

    def upload(self, size=256):
        data = BytesIO()
        Image.new("RGB", (size, size), "teal").save(
            data, "JPEG", comment=b"private metadata"
        )
        return self.client.put(
            "/users/me/picture",
            content=data.getvalue(),
            headers={**self.headers["mira"], "Content-Type": "image/jpeg"},
        )

    def test_public_picture_replacement_and_removal(self):
        auth = self.headers["mira"]
        self.client.post(
            "/posts", headers=auth, json={"title": "Hello", "content": "World"}
        )
        first = self.upload()
        self.assertEqual(first.status_code, 200, first.text)
        key = first.json()["picture_id"]
        path = f"/users/pictures/{key}"
        picture = self.client.get(path)
        self.assertEqual(picture.headers["content-type"], "image/jpeg")
        self.assertNotIn(b"private metadata", picture.content)
        self.assertEqual(Image.open(BytesIO(picture.content)).size, (256, 256))
        self.assertEqual(self.client.get("/posts", headers=self.headers["kai"]).json()["items"][0]["author_picture_id"], key)
        self.assertEqual(
            self.client.get("/users/me", headers=auth).json()["picture_id"], key
        )
        self.assertEqual(
            self.client.delete(
                "/users/me/picture", headers=self.headers["kai"]
            ).status_code,
            204,
        )
        self.assertEqual(self.client.get(path).status_code, 200)
        replacement = self.upload().json()["picture_id"]
        self.assertNotEqual(replacement, key)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(
            self.client.delete("/users/me/picture", headers=auth).status_code, 204
        )
        self.assertIsNone(self.client.get("/posts", headers=self.headers["kai"]).json()["items"][0]["author_picture_id"])
        self.assertEqual(
            self.client.get(f"/users/pictures/{replacement}").status_code, 404
        )

    def test_invalid_uploads(self):
        path = "/users/me/picture"
        self.assertEqual(self.client.delete(path).status_code, 401)
        self.assertEqual(self.client.put(path, content=b"bad").status_code, 401)
        self.assertEqual(self.upload(300).status_code, 422)
        for body, mime, status in [
            (b"bad", "image/jpeg", 422),
            (b"bad", "image/svg+xml", 415),
            (b"x" * 100000, "image/jpeg", 413),
        ]:
            response = self.client.put(
                path,
                content=body,
                headers={**self.headers["mira"], "Content-Type": mime},
            )
            self.assertEqual(response.status_code, status)
