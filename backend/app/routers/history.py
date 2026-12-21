"""S3-04: a member's private history of likes and comments (PRD "Member unpublishes a post").

Members can remove their own likes and comments here even while the post is hidden from them,
and the history never shows a hidden post's title or content.
"""
from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..dependencies import get_current_user
from ..rate_limits import limit_writes
from .posts import page_of, page_params, readable_by, remove_like


router = APIRouter(prefix="/users/me", tags=["History"])


def with_titles(db: Session, page: dict, user: models.User, fields) -> dict:
    """Turn a page of likes or comments into history rows, with one query for their posts."""
    ids = {row.post_id for row in page["items"]}
    # A title only when the member could open the post now: not a draft, hidden or private one.
    titles = dict(db.query(models.Post.id, models.Post.title).filter(
        models.Post.id.in_(ids), or_(models.Post.author_id == user.id, readable_by(user))
    )) if ids else {}

    def title(post_id):
        return titles.get(post_id)

    items = [
        {"post_id": row.post_id, "post_title": title(row.post_id), "created_at": row.created_at,
         **{field: getattr(row, field) for field in fields}}
        for row in page["items"]
    ]
    return {"items": items, "next_cursor": page["next_cursor"]}


@router.get("/likes", response_model=schemas.LikedPostPage)
def my_likes(
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    query = db.query(models.Like).filter(models.Like.user_id == user.id)
    return with_titles(db, page_of(query, *page, model=models.Like, tie="post_id"), user, ())


@router.delete("/likes/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_my_like(
    post_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    # Always 204: whether the post exists or is hidden is not revealed.
    remove_like(db, user.id, post_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/comments", response_model=schemas.MyCommentPage)
def my_comments(
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    query = db.query(models.Comment).filter(models.Comment.author_id == user.id)
    return with_titles(db, page_of(query, *page, model=models.Comment), user, ("id", "content"))


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_my_comment(
    comment_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    # Allowed while the post is hidden or comments are closed; other members' comments are a 404.
    removed = db.query(models.Comment).filter_by(id=comment_id, author_id=user.id).delete(synchronize_session=False)
    db.commit()
    if not removed:
        raise HTTPException(status_code=404, detail="Comment not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
