import base64
import binascii
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from sqlalchemy import and_, case, delete, func, or_, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .. import models, schemas
from ..database import get_db
from ..dependencies import get_current_user
from ..rate_limits import limit_writes
from ..storage import StorageError, get_storage, photo_key


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/posts", tags=["Posts"])


def readable_by(viewer: models.User):
    """Posts in the viewer's lists (P11): listed, and by the viewer, a public author or one they follow."""
    # One IN over public and followed authors: as fast as no filter, where two EXISTS in the OR were
    # 6x slower on PostgreSQL (backend/docs/private-accounts.md).
    authors = select(models.User.id).where(models.User.is_private.is_(False)).union_all(
        select(models.Follow.followed_id).where(models.Follow.follower_id == viewer.id)
    )
    return and_(models.Post.listed, or_(
        models.Post.author_id.is_(None),
        models.Post.author_id == viewer.id,
        models.Post.author_id.in_(authors),
    ))


def visible_post(
    post_id: int, db: Session, user: models.User, *, lock: bool = False
) -> models.Post:
    allowed = [models.Post.author_id == user.id, readable_by(user)]
    # Operators can still open any published post, hidden or private, so they can review it; drafts stay private.
    if user.is_operator:
        allowed.append(models.Post.published.is_(True))
    query = db.query(models.Post).options(selectinload(models.Post.author)).filter(
        models.Post.id == post_id, or_(*allowed)
    )
    if lock:
        query = query.with_for_update()
    post = query.first()
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return post


def require_author(post: models.Post, user: models.User) -> None:
    if post.author_id != user.id:
        raise HTTPException(status_code=403, detail="Only the author can modify this post")


def with_counts(db: Session, posts: list[models.Post], user: models.User) -> list[models.Post]:
    """Set like and comment counts on every post with one grouped query each, not one per post."""
    likes, comments, photos = {}, {}, {}
    if posts:
        ids = [post.id for post in posts]
        mine = func.max(case((models.Like.user_id == user.id, 1), else_=0))
        likes = {
            post_id: (total, bool(liked))
            for post_id, total, liked in db.query(models.Like.post_id, func.count(), mine)
            .filter(models.Like.post_id.in_(ids))
            .group_by(models.Like.post_id)
        }
        comments = dict(
            db.query(models.Comment.post_id, func.count())
            .filter(models.Comment.post_id.in_(ids))
            .group_by(models.Comment.post_id)
        )
        # Callers pass only posts this viewer may read, so each gets fresh short-lived links.
        storage = get_storage()
        for photo in db.scalars(select(models.PostPhoto).where(models.PostPhoto.post_id.in_(ids))
                                .order_by(models.PostPhoto.position)):
            photos.setdefault(photo.post_id, []).append({
                "id": photo.id, "width": photo.width, "height": photo.height, "url": storage.url(photo_key(photo.id)),
            })
    for post in posts:
        post.like_count, post.liked_by_me = likes.get(post.id, (0, False))
        post.comment_count = comments.get(post.id, 0)
        post.photos = photos.get(post.id, [])
    return posts


def set_photos(db: Session, post: models.Post, photo_ids: list[str] | None) -> list[str]:
    """Attach the author's photos to the post in order; return the ids it no longer uses."""
    if photo_ids is None:
        return []
    claimed = db.scalars(select(models.PostPhoto).where(
        models.PostPhoto.id.in_(photo_ids),
        models.PostPhoto.owner_id == post.author_id,
        or_(models.PostPhoto.post_id.is_(None), models.PostPhoto.post_id == post.id),
    ).with_for_update()).all()
    if len(claimed) != len(photo_ids):
        raise HTTPException(status_code=422, detail="Photo not found. Upload it again.")
    by_id = {photo.id: photo for photo in claimed}
    dropped = db.scalars(select(models.PostPhoto).where(
        models.PostPhoto.post_id == post.id, models.PostPhoto.id.not_in(photo_ids)
    ).with_for_update()).all()
    for photo in dropped:
        photo.post_id, photo.position = None, 0
    for position, photo_id in enumerate(photo_ids):
        by_id[photo_id].post_id, by_id[photo_id].position = post.id, position
    return [photo.id for photo in dropped]


def discard_photos(db: Session, photo_ids: list[str]) -> None:
    """After a commit: delete files no post uses. A failure leaves the row for the owner's next sweep."""
    if not photo_ids:
        return
    storage, gone = get_storage(), []
    for photo_id in photo_ids:
        try:
            storage.delete(photo_key(photo_id))
            gone.append(photo_id)
        except StorageError as exc:
            logger.warning("Could not delete a removed photo: %s", exc)
    if gone:
        db.execute(delete(models.PostPhoto).where(
            models.PostPhoto.id.in_(gone), models.PostPhoto.post_id.is_(None)))
        db.commit()


def insert_once(db: Session, model, **values) -> bool:
    """Insert unless the row exists; True when this call added it."""
    # ON CONFLICT DO NOTHING: a repeat, even one racing the first, adds no row and raises nothing.
    insert = postgresql.insert if db.get_bind().dialect.name == "postgresql" else sqlite.insert
    return db.execute(insert(model).values(**values).on_conflict_do_nothing()).rowcount == 1


def notify(db: Session, kind: str, actor_id: int, recipient_id: int | None, **target) -> None:
    """Add an Activity entry in the caller's transaction. Acting on your own (or an authorless) post adds none."""
    if recipient_id is not None and recipient_id != actor_id:
        db.add(models.Activity(kind=kind, actor_id=actor_id, recipient_id=recipient_id, **target))


def add_like(db: Session, user_id: int, post_id: int, author_id: int | None) -> None:
    # Microseconds, like posts and comments, so the history cursor never ties on SQLite's whole seconds.
    if insert_once(db, models.Like, user_id=user_id, post_id=post_id, created_at=datetime.now(timezone.utc)):
        notify(db, "like", user_id, author_id, post_id=post_id)


def remove_like(db: Session, user_id: int, post_id: int) -> None:
    db.query(models.Like).filter_by(user_id=user_id, post_id=post_id).delete(synchronize_session=False)
    db.query(models.Activity).filter_by(kind="like", actor_id=user_id, post_id=post_id).delete(synchronize_session=False)


def encode_cursor(row, tie: str = "id") -> str:
    # Full isoformat keeps microseconds, so tied or close timestamps never skip rows.
    raw = f"{row.created_at.isoformat()}|{getattr(row, tie)}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        stamp, post_id = raw.split("|")
        created_at = datetime.fromisoformat(stamp)
        if created_at.tzinfo is not None:
            created_at = created_at.astimezone(timezone.utc)
        position = created_at, int(post_id)
    except (binascii.Error, UnicodeDecodeError, ValueError, OverflowError):
        position = None
    if position is None or not 1 <= position[1] <= 2147483647:
        raise HTTPException(status_code=422, detail="Invalid cursor")
    return position


def page_of(
    query, limit: int | None, cursor: str | None, model=models.Post, newest_first: bool = True, tie: str = "id"
) -> dict:
    """Page an already filtered query by (created_at, tie), starting strictly after the cursor."""
    limit = limit or 20
    key = getattr(model, tie)
    if cursor is not None:
        created_at, row_id = decode_cursor(cursor)
        if newest_first:
            after = or_(model.created_at < created_at, and_(model.created_at == created_at, key < row_id))
        else:
            after = or_(model.created_at > created_at, and_(model.created_at == created_at, key > row_id))
        query = query.filter(after)
    if newest_first:
        query = query.order_by(model.created_at.desc(), key.desc())
    else:
        query = query.order_by(model.created_at.asc(), key.asc())
    rows = query.limit(limit + 1).all()
    items = rows[:limit]
    return {"items": items, "next_cursor": encode_cursor(items[-1], tie) if len(rows) > limit else None}


def page_params(
    limit: int | None = Query(None, ge=1, le=50),
    cursor: str | None = Query(None, max_length=200),
) -> tuple[int | None, str | None]:
    return limit, cursor


@router.get("", response_model=schemas.PostPage)
def list_posts(
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    query = db.query(models.Post).options(selectinload(models.Post.author)).filter(readable_by(user))
    result = page_of(query, *page)
    with_counts(db, result["items"], user)
    return result


@router.get("/following", response_model=schemas.PostPage)
def following_feed(
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    # Filter to followed authors' published posts before page_of adds the cursor and LIMIT,
    # so a page never counts a row the reader can't see. A follows row is an approved follow,
    # so listed posts by these authors are readable even when the account is private.
    query = (
        db.query(models.Post)
        .join(models.Follow, models.Follow.followed_id == models.Post.author_id)
        .options(selectinload(models.Post.author))
        .filter(models.Follow.follower_id == user.id, models.Post.listed)
    )
    result = page_of(query, *page)
    with_counts(db, result["items"], user)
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
    with_counts(db, result["items"], user)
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
        .filter(readable_by(user))
        .order_by(models.Post.created_at.desc(), models.Post.id.desc())
        .first()
    )
    if post is None:
        raise HTTPException(status_code=404, detail="No posts found")
    return {"data": with_counts(db, [post], user)[0]}


@router.post("", status_code=status.HTTP_201_CREATED, response_model=schemas.PostEnvelope)
def create_post(
    post: schemas.PostCreate,
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    new_post = models.Post(**post.model_dump(exclude={"photo_ids"}), author_id=user.id, ever_published=post.published)
    db.add(new_post)
    db.flush()
    set_photos(db, new_post, post.photo_ids or [])
    db.commit()
    db.refresh(new_post)
    return {"data": with_counts(db, [new_post], user)[0]}


@router.get("/{post_id}", response_model=schemas.PostEnvelope)
def get_post(
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return {"data": with_counts(db, [visible_post(post_id, db, user)], user)[0]}


@router.put("/{post_id}", response_model=schemas.PostEnvelope)
def update_post(
    post: schemas.PostCreate,
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    existing = visible_post(post_id, db, user, lock=True)
    require_author(existing, user)
    seen_before = existing.ever_published or existing.published
    if post.published and not seen_before:
        # A draft joins the feeds as new. Publishing it again later can't move it back to the top.
        existing.created_at = datetime.now(timezone.utc)
    existing.ever_published = seen_before or post.published
    for field, value in post.model_dump(exclude={"photo_ids"}).items():
        setattr(existing, field, value)
    dropped = set_photos(db, existing, post.photo_ids)
    db.commit()
    discard_photos(db, dropped)
    db.refresh(existing)
    return {"data": with_counts(db, [existing], user)[0]}


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    post = visible_post(post_id, db, user, lock=True)
    require_author(post, user)
    dropped = set_photos(db, post, [])  # detach first, so a failed file delete leaves a row to retry
    db.delete(post)
    db.commit()
    discard_photos(db, dropped)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{post_id}/like", response_model=schemas.PostEnvelope)
def like_post(
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    post = visible_post(post_id, db, user)
    try:
        add_like(db, user.id, post.id, post.author_id)
        db.commit()
    except IntegrityError:
        # The post was deleted between the visibility check and the insert.
        db.rollback()
        raise HTTPException(status_code=404, detail="Post not found")
    return {"data": with_counts(db, [post], user)[0]}


@router.delete("/{post_id}/like", response_model=schemas.PostEnvelope)
def unlike_post(
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    post = visible_post(post_id, db, user)
    remove_like(db, user.id, post.id)
    db.commit()
    return {"data": with_counts(db, [post], user)[0]}


@router.put("/{post_id}/hidden", response_model=schemas.PostEnvelope)
def set_hidden(
    setting: schemas.HiddenSetting,
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    """Operators hide or un-hide a post with a reason. Repeating the current state changes nothing."""
    if not user.is_operator:
        raise HTTPException(status_code=403, detail="Only operators can hide posts")
    post = visible_post(post_id, db, user)
    # Conditional UPDATE: of two operators acting at once, only the one that changes the state is logged.
    changed = (
        db.query(models.Post)
        .filter(models.Post.id == post.id, models.Post.hidden_at.is_(None) if setting.hidden else models.Post.hidden_at.isnot(None))
        .update({"hidden_at": datetime.now(timezone.utc) if setting.hidden else None}, synchronize_session=False)
    )
    if changed:
        db.add(models.ModerationAction(
            operator_id=user.id, post_id=post.id, action="hide" if setting.hidden else "unhide", reason=setting.reason
        ))
    db.commit()
    db.refresh(post)
    return {"data": with_counts(db, [post], user)[0]}
