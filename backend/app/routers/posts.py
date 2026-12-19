import base64
import binascii
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, selectinload

from .. import models, schemas
from ..database import get_db
from ..dependencies import get_current_user


router = APIRouter(prefix="/posts", tags=["Posts"])


def visible_post(
    post_id: int, db: Session, user: models.User, *, lock: bool = False
) -> models.Post:
    query = db.query(models.Post).options(selectinload(models.Post.author)).filter(models.Post.id == post_id)
    if lock:
        query = query.with_for_update()
    post = query.first()
    if post is None or (not post.published and post.author_id != user.id):
        raise HTTPException(status_code=404, detail="Post not found")
    return post


def require_author(post: models.Post, user: models.User) -> None:
    if post.author_id != user.id:
        raise HTTPException(status_code=403, detail="Only the author can modify this post")


def encode_cursor(post: models.Post) -> str:
    # Full isoformat keeps microseconds, so tied or close timestamps never skip posts.
    raw = f"{post.created_at.isoformat()}|{post.id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        stamp, post_id = raw.split("|")
        position = datetime.fromisoformat(stamp), int(post_id)
    except (binascii.Error, UnicodeDecodeError, ValueError):
        position = None
    if position is None or not 1 <= position[1] <= 2147483647:
        raise HTTPException(status_code=422, detail="Invalid cursor")
    return position


def page_of(query, limit: int | None, cursor: str | None) -> dict:
    """Page an already filtered query newest first, starting strictly after the cursor."""
    limit = limit or 20
    if cursor is not None:
        created_at, post_id = decode_cursor(cursor)
        query = query.filter(or_(
            models.Post.created_at < created_at,
            and_(models.Post.created_at == created_at, models.Post.id < post_id),
        ))
    rows = ordered(query).limit(limit + 1).all()
    items = rows[:limit]
    return {"items": items, "next_cursor": encode_cursor(items[-1]) if len(rows) > limit else None}


def page_params(
    paged: Literal["true"] | None = None,
    limit: int | None = Query(None, ge=1, le=50),
    cursor: str | None = Query(None, max_length=200),
) -> tuple[int | None, str | None] | None:
    """Return (limit, cursor) for a paged request, or None for the legacy array."""
    if paged:
        return limit, cursor
    if limit is not None or cursor is not None:
        # A caller that drops paged=true must not silently get every post.
        raise HTTPException(status_code=422, detail="limit and cursor need paged=true")
    return None


def ordered(query):
    return query.order_by(models.Post.created_at.desc(), models.Post.id.desc())


@router.get("", response_model=list[schemas.PostResponse] | schemas.PostPage)
def list_posts(
    page: tuple[int | None, str | None] | None = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    query = db.query(models.Post).options(selectinload(models.Post.author)).filter(
        models.Post.published.is_(True)
    )
    return page_of(query, *page) if page else ordered(query).all()


@router.get("/mine", response_model=list[schemas.PostResponse] | schemas.OwnerPostPage)
def my_posts(
    published: bool | None = None,
    page: tuple[int | None, str | None] | None = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    query = db.query(models.Post).options(selectinload(models.Post.author)).filter(
        models.Post.author_id == user.id
    )
    if published is not None:
        query = query.filter(models.Post.published.is_(published))
    if not page:
        return ordered(query).all()
    # Totals ignore the published filter, so every tab shows both complete counts.
    counts = dict(
        db.query(models.Post.published, func.count())
        .filter(models.Post.author_id == user.id)
        .group_by(models.Post.published)
    )
    return {
        **page_of(query, *page),
        "published_total": counts.get(True, 0),
        "draft_total": counts.get(False, 0),
    }


@router.get("/latest", response_model=schemas.PostEnvelope)
def latest_post(
    db: Session = Depends(get_db), user=Depends(get_current_user)
):
    post = (
        db.query(models.Post)
        .options(selectinload(models.Post.author))
        .filter(models.Post.published.is_(True))
        .order_by(models.Post.created_at.desc(), models.Post.id.desc())
        .first()
    )
    if post is None:
        raise HTTPException(status_code=404, detail="No posts found")
    return {"data": post}


@router.post("", status_code=status.HTTP_201_CREATED, response_model=schemas.PostEnvelope)
def create_post(
    post: schemas.PostCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    new_post = models.Post(**post.model_dump(), author_id=user.id)
    db.add(new_post)
    db.commit()
    db.refresh(new_post)
    return {"data": new_post}


@router.get("/{post_id}", response_model=schemas.PostEnvelope)
def get_post(
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return {"data": visible_post(post_id, db, user)}


@router.put("/{post_id}", response_model=schemas.PostEnvelope)
def update_post(
    post: schemas.PostCreate,
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    existing = visible_post(post_id, db, user, lock=True)
    require_author(existing, user)
    for field, value in post.model_dump().items():
        setattr(existing, field, value)
    db.commit()
    db.refresh(existing)
    return {"data": existing}


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    post = visible_post(post_id, db, user, lock=True)
    require_author(post, user)
    db.delete(post)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
