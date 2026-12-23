"""Photo uploads: re-encode to a metadata-free JPEG and keep it in media storage until a post claims it."""

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import uuid4
from weakref import WeakValueDictionary

import hmac
import time

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.responses import Response
from PIL import Image, ImageOps
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..rate_limits import PHOTOS_PER_ACCOUNT, hit, limit_writes
from ..storage import StorageError, get_storage, local_signature, photo_key

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/photos", tags=["Photos"])
media_router = APIRouter(tags=["Photos"])
MAX_BYTES = 10 * 1024 * 1024
MAX_SIDE = 6000
MAX_PIXELS = 8_000_000  # PNG and WebP, which decode at full size
LONG_EDGE = 2048
READ_SECONDS = 30
# The API has 512 MB: see docs/photo-uploads.md before raising either limit.
UPLOADS = asyncio.Semaphore(4)
MEMBERS = WeakValueDictionary()  # one lock per uploading member, so nobody holds more than one slot
ENCODER = ThreadPoolExecutor(1)  # one thread, not a lock: each thread's heap keeps its freed image memory
FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
UNCLAIMED_FOR = timedelta(days=1)


def count_photo(user: models.User = Depends(limit_writes), db: Session = Depends(get_db)) -> int:
    """Count the upload before its body is read; return only the id, so waiting holds no connection."""
    user_id = user.id
    hit(db, f"photo:user:{user_id}", PHOTOS_PER_ACCOUNT)
    return user_id


async def read_photo(request: Request, user_id: int = Depends(count_photo)):
    kind = FORMATS.get(request.headers.get("content-type", "").split(";")[0].strip().lower())
    if kind is None:
        raise HTTPException(415, "Expected a JPEG, PNG or WebP image")
    # Later uploads wait here, before their body is in memory, until an earlier one is stored.
    async with MEMBERS.setdefault(user_id, asyncio.Lock()), UPLOADS:
        data = bytearray()
        try:
            async with asyncio.timeout(READ_SECONDS):
                async for chunk in request.stream():
                    if len(data) + len(chunk) > MAX_BYTES:
                        raise HTTPException(413, "Photo too large")
                    data.extend(chunk)
        except TimeoutError:
            raise HTTPException(408, "Photo upload took too long") from None
        yield kind, data


def reencode(kind: str, data: bytes | bytearray):
    """Return a JPEG of at most LONG_EDGE px with no metadata, upright per its EXIF orientation."""
    try:
        with Image.open(BytesIO(data), formats=[kind]) as source:
            if max(source.size) > MAX_SIDE or (kind != "JPEG" and source.width * source.height > MAX_PIXELS):
                raise ValueError
            # JPEG only: halve or quarter while decoding. The box has the photo's shape, or a wide one stays full size.
            longest = max(source.size)
            source.draft("RGB", tuple(max(1, side * LONG_EDGE // longest) for side in source.size))
            image = ImageOps.exif_transpose(source)
            if "A" in image.getbands() or "transparency" in image.info:
                rgba = image.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            else:
                image = image.convert("RGB")
            image.thumbnail((LONG_EDGE, LONG_EDGE))
            image.info = {}  # Pillow carries comments and ICC text into the save otherwise
            output = BytesIO()
            image.save(output, "JPEG", quality=85, optimize=True)
            return output.getvalue(), image.size
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        raise HTTPException(422, "Invalid photo") from None


def sweep(db: Session, storage, owner_id: int) -> None:
    """Delete this member's photos that no post claimed within a day."""
    cutoff = datetime.now(timezone.utc) - UNCLAIMED_FOR
    stale = db.scalars(select(models.PostPhoto.id).where(
        models.PostPhoto.owner_id == owner_id,
        models.PostPhoto.post_id.is_(None),
        models.PostPhoto.created_at < cutoff,
    )).all()
    gone = []
    for photo_id in stale:
        try:
            storage.delete(photo_key(photo_id))
            gone.append(photo_id)
        except StorageError as exc:
            logger.warning("Could not delete an unclaimed photo: %s", exc)
    if gone:
        db.execute(delete(models.PostPhoto).where(
            models.PostPhoto.id.in_(gone), models.PostPhoto.post_id.is_(None)))


@router.post("", status_code=201, response_model=schemas.PhotoResponse)
def upload_photo(
    user_id: int = Depends(count_photo),
    upload=Depends(read_photo),
    db: Session = Depends(get_db),
    storage=Depends(get_storage),
):
    data, (width, height) = ENCODER.submit(reencode, *upload).result()
    sweep(db, storage, user_id)
    photo = models.PostPhoto(id=uuid4().hex, owner_id=user_id, width=width, height=height)
    try:
        storage.put(photo_key(photo.id), data)
    except StorageError as exc:
        logger.error("Photo upload to storage failed: %s", exc)
        raise HTTPException(503, "Photo storage is unavailable. Try again.") from None
    db.add(photo)
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            storage.delete(photo_key(photo.id))
        except StorageError:
            logger.warning("Could not remove a photo whose row failed to save")
        raise
    return photo


@media_router.get("/media/posts/{name}", include_in_schema=False)
def signed_photo(
    name: str = Path(pattern=r"^[0-9a-f]{32}\.jpg$"),
    expires: int = Query(),
    signature: str = Query(max_length=64),
    storage=Depends(get_storage),
):
    """Serve a signed link from the local folder or Vercel Blob. S3 links never come here."""
    key, remaining = f"posts/{name}", expires - int(time.time())
    if remaining <= 0 or not hmac.compare_digest(signature.encode(), local_signature(key, expires).encode()):
        raise HTTPException(404, "Photo not found")
    try:
        data = storage.read(key)
    except StorageError as exc:
        logger.error("Photo download from storage failed: %s", exc)
        raise HTTPException(503, "Photo storage is unavailable. Try again.") from None
    if data is None:
        raise HTTPException(404, "Photo not found")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": f"private, max-age={remaining}"})
