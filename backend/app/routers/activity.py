"""S5-02: a member's private Activity. Only the recipient can read or mark their entries."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, contains_eager, joinedload

from .. import models, schemas
from ..database import get_db
from ..dependencies import get_current_user
from .posts import page_of, page_params

router = APIRouter(prefix="/users/me/activity", tags=["Activity"])


def visible(query, user: models.User):
    """Your entries, minus those on a post moved to drafts (they come back if it is published again)."""
    return query.outerjoin(models.Post, models.Post.id == models.Activity.post_id).filter(
        models.Activity.recipient_id == user.id,
        or_(models.Activity.post_id.is_(None), models.Post.published.is_(True)),
    )


@router.get("", response_model=schemas.ActivityPage)
def list_activity(
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    # One query for the page (actor, post and comment joined in), one for Follow back.
    # Hidden entries are filtered before the page limit, which keeps pages full.
    query = visible(db.query(models.Activity), user).options(
        contains_eager(models.Activity.post),
        joinedload(models.Activity.actor),
        joinedload(models.Activity.comment),
    )
    result = page_of(query, *page, model=models.Activity)
    actors = {entry.actor_id for entry in result["items"]}
    followed = {
        row[0]
        for row in db.query(models.Follow.followed_id).filter(
            models.Follow.follower_id == user.id, models.Follow.followed_id.in_(actors)
        )
    } if actors else set()
    result["items"] = [
        {
            "id": entry.id,
            "kind": entry.kind,
            "actor_username": entry.actor.username,
            "actor_picture_id": entry.actor.picture_id,
            "followed_by_me": entry.actor_id in followed,
            "post_id": entry.post_id,
            "post_title": entry.post.title if entry.post else None,
            "comment_content": entry.comment.content if entry.comment else None,
            "created_at": entry.created_at,
            "read": entry.read_at is not None,
        }
        for entry in result["items"]
    ]
    return result


@router.get("/unread", response_model=schemas.UnreadCount)
def unread_count(db: Session = Depends(get_db), user=Depends(get_current_user)):
    # Counts only what the list shows, so the badge never promises a hidden entry.
    count = visible(db.query(func.count(models.Activity.id)), user).filter(models.Activity.read_at.is_(None)).scalar()
    return {"count": count}


@router.put("/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_all_read(db: Session = Depends(get_db), user=Depends(get_current_user)):
    # Hidden entries too, so republishing a post doesn't bring back old news as new. Safe to repeat.
    db.query(models.Activity).filter(
        models.Activity.recipient_id == user.id, models.Activity.read_at.is_(None)
    ).update({"read_at": datetime.now(timezone.utc)}, synchronize_session=False)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{activity_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(
    activity_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    # Someone else's entry is a 404, the same as one that doesn't exist.
    entry = db.query(models.Activity).filter_by(id=activity_id, recipient_id=user.id).first()
    if entry is None:
        raise HTTPException(status_code=404, detail="Activity not found")
    if entry.read_at is None:
        entry.read_at = datetime.now(timezone.utc)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
