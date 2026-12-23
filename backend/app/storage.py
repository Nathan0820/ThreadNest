"""Where post photos live: Vercel Blob, S3, or a local folder (Compose and tests)."""

import hashlib
import hmac
import os
import time
from functools import cache
from pathlib import Path

from .security import get_jwt_secret

LINK_SECONDS = 300


class StorageError(Exception):
    """The store could not save or delete an object."""


def photo_key(photo_id: str) -> str:
    # The API's S3 role covers only this prefix.
    return f"posts/{photo_id}.jpg"


def local_signature(key: str, expires: int) -> str:
    return hmac.digest(get_jwt_secret().encode(), f"media:{key}:{expires}".encode(), hashlib.sha256).hex()


def signed_path(key: str) -> str:
    """An API path that serves the file until it expires (GET /media/...)."""
    expires = int(time.time()) + LINK_SECONDS
    return f"/media/{key}?expires={expires}&signature={local_signature(key, expires)}"


class LocalStorage:
    url = staticmethod(signed_path)

    def __init__(self, root):
        self.root = Path(root)

    def put(self, key: str, data: bytes) -> None:
        try:
            path = self.root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        except OSError as exc:
            raise StorageError(type(exc).__name__) from exc

    def delete(self, key: str) -> None:
        try:
            (self.root / key).unlink(missing_ok=True)
        except OSError as exc:
            raise StorageError(type(exc).__name__) from exc

    def read(self, key: str) -> bytes | None:
        try:
            return (self.root / key).read_bytes()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise StorageError(type(exc).__name__) from exc


class BlobStorage:
    """A private Vercel Blob store. Its Python SDK can't sign links, so the API serves the files itself."""

    url = staticmethod(signed_path)

    def _call(self, operation, *args, **options):
        import httpx2
        from vercel.blob import BlobError

        try:
            return operation(*args, **options)
        except (BlobError, httpx2.HTTPError) as exc:
            raise StorageError(type(exc).__name__) from exc

    def put(self, key: str, data: bytes) -> None:
        from vercel.blob import sync as blob

        self._call(blob.put_blob, key, data, access="private", content_type="image/jpeg")

    def delete(self, key: str) -> None:
        from vercel.blob import sync as blob

        # Deleting a missing file succeeds, so a retry is harmless.
        self._call(blob.delete_blob, key)

    def read(self, key: str) -> bytes | None:
        from vercel.blob import BlobNotFoundError
        from vercel.blob import sync as blob

        try:
            return self._call(blob.get_blob, key, access="private").body
        except StorageError as exc:
            if isinstance(exc.__cause__, BlobNotFoundError):
                return None
            raise


class S3Storage:
    def __init__(self, bucket: str, client=None):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        # boto3 signs links with SigV2 by default, which S3 refuses for new buckets.
        self.client = client or boto3.client(
            "s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))

    def _call(self, operation, **params):
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            operation(Bucket=self.bucket, **params)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(type(exc).__name__) from exc

    def put(self, key: str, data: bytes) -> None:
        self._call(self.client.put_object, Key=key, Body=data, ContentType="image/jpeg")

    def delete(self, key: str) -> None:
        # S3 answers 204 for a missing key, so a retried delete is harmless.
        self._call(self.client.delete_object, Key=key)

    def read(self, key: str) -> None:
        """Browsers fetch S3 links directly, never through the API."""

    def url(self, key: str) -> str:
        # Signed locally with the task's credentials: no request to S3.
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=LINK_SECONDS)


@cache
def get_storage():
    # Vercel sets this token when the store is connected to the project.
    if os.environ.get("BLOB_READ_WRITE_TOKEN"):
        return BlobStorage()
    bucket = os.environ.get("MEDIA_BUCKET")
    return S3Storage(bucket) if bucket else LocalStorage(os.environ.get("MEDIA_DIR", "media"))
