from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from sqlalchemy.orm import Session, selectinload

from .. import models, schemas
from ..database import get_db
from ..dependencies import get_current_user, get_optional_user


router = APIRouter(prefix="/posts", tags=["Posts"])


def visible_post(
    post_id: int, db: Session, user: models.User | None, *, lock: bool = False
) -> models.Post:
    query = db.query(models.Post).options(selectinload(models.Post.author)).filter(models.Post.id == post_id)
    if lock:
        query = query.with_for_update()
    post = query.first()
    if post is None or (not post.published and (user is None or post.author_id != user.id)):
        raise HTTPException(status_code=404, detail="Post not found")
    return post


def require_author(post: models.Post, user: models.User) -> None:
    if post.author_id != user.id:
        raise HTTPException(status_code=403, detail="Only the author can modify this post")


@router.get("", response_model=list[schemas.PostResponse])
def list_posts(
    db: Session = Depends(get_db), user=Depends(get_optional_user)
):
    return (
        db.query(models.Post)
        .options(selectinload(models.Post.author))
        .filter(models.Post.published.is_(True))
        .order_by(models.Post.created_at.desc(), models.Post.id.desc())
        .all()
    )


@router.get("/mine", response_model=list[schemas.PostResponse])
def my_posts(
    published: bool | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    query = db.query(models.Post).options(selectinload(models.Post.author)).filter(
        models.Post.author_id == user.id
    )
    if published is not None:
        query = query.filter(models.Post.published.is_(published))
    return query.order_by(models.Post.created_at.desc(), models.Post.id.desc()).all()


@router.get("/latest", response_model=schemas.PostEnvelope)
def latest_post(
    db: Session = Depends(get_db), user=Depends(get_optional_user)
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
    user=Depends(get_optional_user),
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
