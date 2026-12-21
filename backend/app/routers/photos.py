"""Photo uploads: re-encode to a metadata-free JPEG and keep it in media storage until a post claims it."""

import logging
from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import uuid4

import hmac
import time

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.responses import FileResponse
from PIL import Image, ImageOps
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..rate_limits import PHOTOS_PER_ACCOUNT, hit, limit_writes
from ..storage import LocalStorage, StorageError, get_storage, local_signature, photo_key

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/photos", tags=["Photos"])
media_router = APIRouter(tags=["Photos"])
MAX_BYTES = 10 * 1024 * 1024
MAX_SIDE = 6000
LONG_EDGE = 2048
FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
UNCLAIMED_FOR = timedelta(days=1)


async def read_photo(request: Request):
    kind = FORMATS.get(request.headers.get("content-type", "").split(";")[0].strip().lower())
    if kind is None:
        raise HTTPException(415, "Expected a JPEG, PNG or WebP image")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Photo too large")
        data.extend(chunk)
    return kind, bytes(data)


def reencode(kind: str, data: bytes):
    """Return a JPEG of at most LONG_EDGE px with no metadata, upright per its EXIF orientation."""
    try:
        with Image.open(BytesIO(data), formats=[kind]) as source:
            if max(source.size) > MAX_SIDE:
                raise ValueError
            source.draft("RGB", (LONG_EDGE, LONG_EDGE))  # JPEG only: decode at a smaller scale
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
    user: models.User = Depends(limit_writes),
    upload=Depends(read_photo),
    db: Session = Depends(get_db),
    storage=Depends(get_storage),
):
    hit(db, f"photo:user:{user.id}", PHOTOS_PER_ACCOUNT)
    data, (width, height) = reencode(*upload)
    sweep(db, storage, user.id)
    photo = models.PostPhoto(id=uuid4().hex, owner_id=user.id, width=width, height=height)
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
def local_photo(
    name: str = Path(pattern=r"^[0-9a-f]{32}\.jpg$"),
    expires: int = Query(),
    signature: str = Query(max_length=64),
    storage=Depends(get_storage),
):
    """Serve a signed link from the local folder. Hosted photos come straight from S3 instead."""
    key, remaining = f"posts/{name}", expires - int(time.time())
    path = storage.root / key if isinstance(storage, LocalStorage) else None
    if remaining <= 0 or not hmac.compare_digest(signature.encode(), local_signature(key, expires).encode()) or path is None or not path.is_file():
        raise HTTPException(404, "Photo not found")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": f"private, max-age={remaining}"})
