"""S3-03: one level of comments on a post, and the author's switch to close them (PRD P3-P4)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .. import models, schemas
from ..database import get_db
from ..dependencies import get_current_user
from ..rate_limits import limit_writes
from .posts import insert_once, notify, page_of, page_params, require_author, visible_post, with_counts


router = APIRouter(prefix="/posts/{post_id}", tags=["Comments"])
PostId = Path(ge=1, le=2147483647)


def own_comment(db: Session, post: models.Post, comment_id: int, user: models.User) -> models.Comment:
    comment = (
        db.query(models.Comment)
        .options(selectinload(models.Comment.author))
        .filter_by(id=comment_id, post_id=post.id)
        .first()
    )
    if comment is None:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.author_id != user.id:
        raise HTTPException(status_code=403, detail="Only the author can change this comment")
    return comment


@router.get("/comments", response_model=schemas.CommentPage)
def list_comments(
    post_id: int = PostId,
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    post = visible_post(post_id, db, user)
    query = (
        db.query(models.Comment)
        .options(selectinload(models.Comment.author))
        .filter(models.Comment.post_id == post.id)
    )
    return page_of(query, *page, model=models.Comment, newest_first=False)


@router.post("/comments", status_code=status.HTTP_201_CREATED, response_model=schemas.CommentEnvelope)
def add_comment(
    comment: schemas.CommentCreate,
    post_id: int = PostId,
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    post = visible_post(post_id, db, user)
    if not post.published:
        raise HTTPException(status_code=409, detail="Publish the post before anyone can comment")
    if not post.comments_open:
        raise HTTPException(status_code=409, detail="Comments are closed")
    try:
        if insert_once(
            db, models.Comment, post_id=post.id, author_id=user.id, content=comment.content,
            client_id=comment.client_id, created_at=datetime.now(timezone.utc),
        ):
            comment_id = db.query(models.Comment.id).filter_by(author_id=user.id, client_id=comment.client_id).scalar()
            notify(db, "comment", user.id, post.author_id, post_id=post.id, comment_id=comment_id)
        db.commit()
    except IntegrityError:
        # The post was deleted between the visibility check and the insert.
        db.rollback()
        raise HTTPException(status_code=404, detail="Post not found")
    # A retry finds the comment the first attempt created.
    saved = (
        db.query(models.Comment)
        .options(selectinload(models.Comment.author))
        .filter_by(author_id=user.id, client_id=comment.client_id)
        .one()
    )
    if saved.post_id != post.id:
        raise HTTPException(status_code=409, detail="This comment was already sent to another post")
    return {"data": saved}


@router.put("/comments/{comment_id}", response_model=schemas.CommentEnvelope)
def edit_comment(
    change: schemas.CommentUpdate,
    post_id: int = PostId,
    comment_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    post = visible_post(post_id, db, user)
    comment = own_comment(db, post, comment_id, user)
    if not post.comments_open:
        raise HTTPException(status_code=409, detail="Comments are closed")
    comment.content = change.content
    comment.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(comment)
    return {"data": comment}


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_comment(
    post_id: int = PostId,
    comment_id: int = Path(ge=1, le=2147483647),
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    # Allowed even when comments are closed (PRD P4).
    comment = own_comment(db, visible_post(post_id, db, user), comment_id, user)
    db.delete(comment)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/comments-open", response_model=schemas.PostEnvelope)
def set_comments_open(
    settings: schemas.CommentSettings,
    post_id: int = PostId,
    db: Session = Depends(get_db),
    user=Depends(limit_writes),
):
    post = visible_post(post_id, db, user, lock=True)
    require_author(post, user)
    post.comments_open = settings.open
    db.commit()
    db.refresh(post)
    return {"data": with_counts(db, [post], user)[0]}
