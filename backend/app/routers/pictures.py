"""Public thumbnails with authenticated replacement and removal."""

from io import BytesIO
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from PIL import Image
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models import User

router = APIRouter(prefix="/users", tags=["Profile pictures"])
MAX_BYTES = 96 * 1024


async def read_picture(request: Request):
    if request.headers.get("content-type") != "image/jpeg":
        raise HTTPException(415, "Expected a JPEG thumbnail")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Thumbnail too large")
        data.extend(chunk)
    return bytes(data)


@router.put("/me/picture")
def upload_picture(
    user: User = Depends(get_current_user),
    data: bytes = Depends(read_picture),
    db: Session = Depends(get_db),
):
    # Decode only fixed-size JPEGs and discard metadata before serving publicly.
    try:
        with Image.open(BytesIO(data), formats=["JPEG"]) as image:
            if image.size != (256, 256):
                raise ValueError
            clean = image.convert("RGB")
            clean.info.clear()
            output = BytesIO()
            clean.save(output, "JPEG", quality=88)
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        raise HTTPException(422, "Invalid profile picture") from None
    user.picture_id = uuid4().hex
    user.picture = output.getvalue()
    db.commit()
    return {"picture_id": user.picture_id}


@router.delete("/me/picture", status_code=204)
def remove_picture(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    user.picture_id = None
    user.picture = None
    db.commit()


@router.get("/pictures/{picture_id}", response_class=Response)
def get_picture(
    picture_id: str = Path(pattern=r"^[0-9a-f]{32}$"),
    db: Session = Depends(get_db),
):
    picture = db.query(User.picture).filter_by(picture_id=picture_id).scalar()
    if not picture:
        raise HTTPException(404, "Picture not found")
    return Response(
        content=picture,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
