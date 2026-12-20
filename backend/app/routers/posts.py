import base64
import binascii
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from sqlalchemy import and_, case, func, or_
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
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


def with_likes(db: Session, posts: list[models.Post], user: models.User) -> list[models.Post]:
    """Set like_count and liked_by_me on every post with one grouped query, not one per post."""
    counts = {}
    if posts:
        mine = func.max(case((models.Like.user_id == user.id, 1), else_=0))
        counts = {
            post_id: (total, bool(liked))
            for post_id, total, liked in db.query(models.Like.post_id, func.count(), mine)
            .filter(models.Like.post_id.in_([post.id for post in posts]))
            .group_by(models.Like.post_id)
        }
    for post in posts:
        post.like_count, post.liked_by_me = counts.get(post.id, (0, False))
    return posts


def add_like(db: Session, user_id: int, post_id: int) -> None:
    # ON CONFLICT DO NOTHING: a repeated like, even one racing the first, adds no row and raises nothing.
    insert = postgresql.insert if db.get_bind().dialect.name == "postgresql" else sqlite.insert
    db.execute(insert(models.Like).values(user_id=user_id, post_id=post_id).on_conflict_do_nothing())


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
    # shortcut: paged=true is accepted and ignored so the Sprint 2 frontend keeps working mid-deploy; drop it in Sprint 4.
    paged: Literal["true"] | None = None,
    limit: int | None = Query(None, ge=1, le=50),
    cursor: str | None = Query(None, max_length=200),
) -> tuple[int | None, str | None]:
    return limit, cursor


def ordered(query):
    return query.order_by(models.Post.created_at.desc(), models.Post.id.desc())


@router.get("", response_model=schemas.PostPage)
def list_posts(
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    query = db.query(models.Post).options(selectinload(models.Post.author)).filter(
        models.Post.published.is_(True)
    )
    result = page_of(query, *page)
    with_likes(db, result["items"], user)
    return result


@router.get("/mine", response_model=schemas.OwnerPostPage)
def my_posts(
    published: bool | None = None,
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    query = db.query(models.Post).options(selectinload(models.Post.author)).filter(
        models.Post.author_id == user.id
    )
    if published is not None:
        query = query.filter(models.Post.published.is_(published))
    # Totals ignore the published filter, so every tab shows both complete counts.
    counts = dict(
        db.query(models.Post.published, func.count())
        .filter(models.Post.author_id == user.id)
        .group_by(models.Post.published)
    )
    result = page_of(query, *page)
    with_likes(db, result["items"], user)
    return {
        **result,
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
    return {"data": with_likes(db, [post], user)[0]}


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
    return {"data": with_likes(db, [visible_post(post_id, db, user)], user)[0]}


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
    return {"data": with_likes(db, [existing], user)[0]}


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


@router.put("/{post_id}/like", response_model=schemas.PostEnvelope)
def like_post(
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    post = visible_post(post_id, db, user)
    try:
        add_like(db, user.id, post.id)
        db.commit()
    except IntegrityError:
        # The post was deleted between the visibility check and the insert.
        db.rollback()
        raise HTTPException(status_code=404, detail="Post not found")
    return {"data": with_likes(db, [post], user)[0]}


@router.delete("/{post_id}/like", response_model=schemas.PostEnvelope)
def unlike_post(
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    post = visible_post(post_id, db, user)
    db.query(models.Like).filter_by(user_id=user.id, post_id=post.id).delete(synchronize_session=False)
    db.commit()
    return {"data": with_likes(db, [post], user)[0]}
