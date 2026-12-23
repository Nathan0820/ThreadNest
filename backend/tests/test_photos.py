import asyncio
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from threading import get_ident
from unittest.mock import Mock, patch

from botocore.stub import Stubber
import boto3
from fastapi.testclient import TestClient
import httpx2
from PIL import Image
from vercel.blob import BlobError, BlobNotFoundError

from app import models
from app.main import app
from app.routers import photos
from app.storage import BlobStorage, S3Storage, StorageError, get_storage, photo_key
from tests.base import ApiTestCase


def image_bytes(fmt, size=(300, 200), mode="RGB", **save):
    data = BytesIO()
    Image.new(mode, size, "teal").save(data, fmt, **save)
    return data.getvalue()


class BrokenStorage:
    def put(self, key, data):
        raise StorageError("down")

    def delete(self, key):
        raise StorageError("down")


class PhotoTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.root = Path(self.media_root)
        self.storage = get_storage()
        self.headers = {}
        for name in ("mira", "kai"):
            creds = {"email": f"{name}@example.com", "password": "photo-test-password"}
            self.client.post("/users", json={"username": name, **creds})
            token = self.client.post("/login", json=creds).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}

    def upload(self, data, content_type="image/jpeg", who="mira"):
        return self.client.post("/photos", content=data, headers={**self.headers[who], "Content-Type": content_type})

    def stored(self):
        return sorted(path.name for path in self.root.rglob("*") if path.is_file())

    def rows(self):
        with self.session_factory() as db:
            return db.query(models.PostPhoto).all()

    def test_jpeg_is_rotated_shrunk_and_stripped(self):
        exif = Image.Exif()
        exif[0x0112] = 6  # rotate 90° clockwise to display
        gps = exif.get_ifd(0x8825)
        gps[1], gps[2] = "N", (51.0, 30.0, 0.0)
        data = image_bytes("JPEG", (3000, 2000), exif=exif, comment=b"camera serial", icc_profile=b"private icc")
        response = self.upload(data)
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual((body["width"], body["height"]), (1365, 2048))
        self.assertEqual(self.stored(), [f"{body['id']}.jpg"])
        with Image.open(self.root / photo_key(body["id"])) as saved:
            self.assertEqual((saved.format, saved.mode, saved.size), ("JPEG", "RGB", (1365, 2048)))
            self.assertEqual(dict(saved.getexif()), {})
            for key in ("exif", "comment", "icc_profile"):
                self.assertNotIn(key, saved.info)
        raw = (self.root / photo_key(body["id"])).read_bytes()
        self.assertNotIn(b"camera serial", raw)
        self.assertNotIn(b"private icc", raw)
        [row] = self.rows()
        self.assertEqual((row.id, row.owner_id, row.post_id, row.width, row.height), (body["id"], 1, None, 1365, 2048))

    def test_png_with_transparency_and_webp_become_jpegs(self):
        for data, kind in (
            (image_bytes("PNG", mode="RGBA"), "image/png"),
            (image_bytes("PNG", mode="P", transparency=0), "image/png"),
            (image_bytes("WEBP"), "image/webp"),
        ):
            response = self.upload(data, kind)
            self.assertEqual(response.status_code, 201, response.text)
            with Image.open(self.root / photo_key(response.json()["id"])) as saved:
                self.assertEqual((saved.format, saved.mode, saved.size), ("JPEG", "RGB", (300, 200)))

    def test_bad_uploads_store_nothing(self):
        jpeg = image_bytes("JPEG")
        cases = [
            (image_bytes("GIF"), "image/gif", 415),
            (jpeg, "application/octet-stream", 415),
            (b"\0" * (10 * 1024 * 1024 + 1), "image/jpeg", 413),
            (image_bytes("PNG", (6001, 1)), "image/png", 422),
            (image_bytes("PNG", (4000, 2001)), "image/png", 422),
            (image_bytes("WEBP", (4000, 2001)), "image/webp", 422),
            (jpeg[: len(jpeg) // 2], "image/jpeg", 422),
            (b"not an image", "image/jpeg", 422),
            (image_bytes("PNG"), "image/jpeg", 422),
        ]
        for data, kind, status in cases:
            with self.subTest(kind=kind, status=status):
                self.assertEqual(self.upload(data, kind).status_code, status)
        self.assertEqual(self.client.post("/photos", content=jpeg, headers={"Content-Type": "image/jpeg"}).status_code, 401)
        self.assertEqual(self.stored(), [])
        self.assertEqual(self.rows(), [])

    def test_uploads_count_before_the_body_is_read(self):
        for _ in range(30):
            self.assertEqual(self.upload(b"x", "image/gif").status_code, 415)
        self.assertEqual(self.upload(b"x", "image/gif").status_code, 429)

    def test_a_wide_jpeg_is_decoded_at_half_size(self):
        decoded = []
        real = photos.ImageOps.exif_transpose
        with patch.object(photos.ImageOps, "exif_transpose", lambda image: decoded.append(image.size) or real(image)):
            self.assertEqual(photos.reencode("JPEG", image_bytes("JPEG", (6000, 4000)))[1], (2048, 1365))
        self.assertEqual(decoded, [(3000, 2000)])

    def test_every_photo_is_encoded_on_the_same_thread(self):
        threads = set()

        def encode(*upload):
            threads.add(get_ident())
            return b"jpg", (1, 1)

        with patch.object(photos, "reencode", encode), ThreadPoolExecutor(4) as pool:
            for _ in pool.map(lambda _: photos.ENCODER.submit(photos.reencode, "JPEG", b"").result(), range(8)):
                pass
            self.assertEqual(self.upload(b"x").status_code, 201)
        self.assertEqual(len(threads), 1)

    def test_storage_outage_answers_503_and_saves_no_row(self):
        app.dependency_overrides[get_storage] = BrokenStorage
        response = self.upload(image_bytes("JPEG"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.rows(), [])

    def test_upload_sweeps_own_photos_left_unclaimed_for_a_day(self):
        old = datetime.now(timezone.utc) - timedelta(days=2)
        with self.session_factory() as db:
            for photo_id, owner, created in (("a" * 32, 1, old), ("b" * 32, 1, datetime.now(timezone.utc)), ("c" * 32, 2, old)):
                db.add(models.PostPhoto(id=photo_id, owner_id=owner, width=1, height=1, created_at=created))
                self.storage.put(photo_key(photo_id), b"x")
            db.commit()
        new = self.upload(image_bytes("JPEG")).json()["id"]
        self.assertEqual(sorted(row.id for row in self.rows()), sorted(["b" * 32, "c" * 32, new]))
        self.assertEqual(self.stored(), sorted(f"{photo_id}.jpg" for photo_id in ("b" * 32, "c" * 32, new)))

    def test_uploads_are_limited_per_account(self):
        data = image_bytes("JPEG", (20, 20))
        for _ in range(30):
            self.assertEqual(self.upload(data).status_code, 201)
        limited = self.upload(data)
        self.assertEqual(limited.status_code, 429)
        self.assertIn("Retry-After", limited.headers)
        self.assertEqual(self.upload(data, who="kai").status_code, 201)


class UploadMemoryTests(unittest.IsolatedAsyncioTestCase):
    def request(self, stream):
        return Mock(headers={"content-type": "image/jpeg"}, stream=stream)

    async def test_a_fifth_upload_is_not_read_until_a_slot_frees(self):
        reading = []

        async def body():
            reading.append(1)
            yield b"jpg"

        with patch.object(photos, "UPLOADS", asyncio.Semaphore(4)):
            uploads = [photos.read_photo(self.request(body), member) for member in range(5)]
            for upload in uploads[:4]:
                await anext(upload)
            fifth = asyncio.ensure_future(anext(uploads[4]))
            await asyncio.sleep(0.01)
            self.assertEqual((len(reading), fifth.done()), (4, False))
            await uploads[0].aclose()
            self.assertEqual(await fifth, ("JPEG", b"jpg"))
            for upload in uploads[1:]:
                await upload.aclose()

    async def test_a_member_holds_one_slot_and_others_still_get_in(self):
        async def body():
            yield b"jpg"

        with patch.object(photos, "UPLOADS", asyncio.Semaphore(2)):
            first, second, other = (photos.read_photo(self.request(body), member) for member in (1, 1, 2))
            await anext(first)
            waiting = asyncio.ensure_future(anext(second))
            await asyncio.sleep(0.01)
            self.assertEqual(await asyncio.wait_for(anext(other), 1), ("JPEG", b"jpg"))
            self.assertFalse(waiting.done())
            await first.aclose()
            await waiting
            await second.aclose()
            await other.aclose()

    async def test_a_stalled_upload_gives_up_its_slot(self):
        async def body():
            await asyncio.sleep(60)
            yield b""

        slots = asyncio.Semaphore(1)
        with patch.object(photos, "UPLOADS", slots), patch.object(photos, "READ_SECONDS", 0.01):
            with self.assertRaises(photos.HTTPException) as caught:
                await anext(photos.read_photo(self.request(body), 1))
        self.assertEqual(caught.exception.status_code, 408)
        self.assertFalse(slots.locked())


class BlobStorageTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"BLOB_READ_WRITE_TOKEN": "test", "JWT_SECRET_KEY": "k" * 32}))
        get_storage.cache_clear()
        self.addCleanup(get_storage.cache_clear)
        self.storage = get_storage()

    def test_a_connected_store_is_used_and_kept_private(self):
        self.assertIsInstance(self.storage, BlobStorage)
        with patch("vercel.blob.sync.put_blob") as put, patch("vercel.blob.sync.delete_blob") as delete:
            self.storage.put("posts/a.jpg", b"jpg")
            self.storage.delete("posts/a.jpg")
        put.assert_called_once_with("posts/a.jpg", b"jpg", access="private", content_type="image/jpeg")
        delete.assert_called_once_with("posts/a.jpg")
        self.assertRegex(self.storage.url("posts/a.jpg"), r"^/media/posts/a\.jpg\?expires=\d+&signature=[0-9a-f]{64}$")

    def test_the_link_serves_the_file_and_hides_why_it_failed(self):
        name = "a" * 32 + ".jpg"
        client = TestClient(app)
        url = self.storage.url(f"posts/{name}")
        for outcome, status in (
            ({"return_value": Mock(body=b"jpg")}, 200),
            ({"side_effect": BlobNotFoundError()}, 404),
            ({"side_effect": BlobError("secret detail")}, 503),
            ({"side_effect": httpx2.ConnectError("secret detail")}, 503),
        ):
            with self.subTest(status=status), patch("vercel.blob.sync.get_blob", **outcome):
                response = client.get(url)
                self.assertEqual(response.status_code, status)
                self.assertNotIn("secret", response.text)

    def test_wraps_errors(self):
        with patch("vercel.blob.sync.put_blob", side_effect=BlobError("no")), self.assertRaises(StorageError):
            self.storage.put("posts/a.jpg", b"jpg")


class S3StorageTests(unittest.TestCase):
    def test_puts_and_deletes_under_the_bucket_and_wraps_errors(self):
        client = boto3.client("s3", region_name="ap-southeast-1", aws_access_key_id="x", aws_secret_access_key="x")
        storage = S3Storage("media-bucket", client)
        with Stubber(client) as stub:
            stub.add_response("put_object", {}, {"Bucket": "media-bucket", "Key": "posts/a.jpg", "Body": b"jpg", "ContentType": "image/jpeg"})
            stub.add_response("delete_object", {}, {"Bucket": "media-bucket", "Key": "posts/a.jpg"})
            stub.add_client_error("put_object", "AccessDenied")
            storage.put("posts/a.jpg", b"jpg")
            storage.delete("posts/a.jpg")
            with self.assertRaises(StorageError):
                storage.put("posts/a.jpg", b"jpg")
            stub.assert_no_pending_responses()

    def test_links_are_sigv4_on_the_regional_host(self):
        env = {"AWS_DEFAULT_REGION": "ap-southeast-1", "AWS_ACCESS_KEY_ID": "x", "AWS_SECRET_ACCESS_KEY": "x"}
        with patch.dict(os.environ, env):
            os.environ.pop("AWS_PROFILE", None)
            url = S3Storage("media-bucket").url("posts/a.jpg")
        self.assertTrue(url.startswith("https://media-bucket.s3.ap-southeast-1.amazonaws.com/posts/a.jpg?"), url)
        self.assertIn("X-Amz-Algorithm=AWS4-HMAC-SHA256", url)
        self.assertIn("X-Amz-Expires=300", url)
