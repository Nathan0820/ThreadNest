import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .. import models, schemas
from ..database import get_db
from ..dependencies import get_current_user
from ..security import hash_password, verify_password
from .posts import page_of, page_params, with_counts


router = APIRouter(prefix="/users", tags=["Access Control"])


@router.get(
    "/me",
    response_model=schemas.UserResponse,
    responses={401: {"description": "Missing or invalid access token"}},
)
def get_me(current_user: models.User = Depends(get_current_user)):
    return current_user


@router.post("/me/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    confirmation: schemas.DeleteAccount,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # A different account may have signed in from another browser tab.
    if confirmation.username != current_user.username:
        raise HTTPException(status_code=409, detail="Account changed")
    user_id, password_hash = current_user.id, current_user.password_hash
    # Return the pooled connection before a possibly queued Argon2 check.
    db.rollback()
    if not verify_password(confirmation.password.get_secret_value(), password_hash):
        raise HTTPException(status_code=403, detail="Incorrect password")
    # Serialize with concurrent writes before removing children and their owner.
    user = db.query(models.User).filter_by(id=user_id).with_for_update().first()
    # A changed hash means the account was replaced while the password was checked.
    if user is None or user.password_hash != password_hash:
        raise HTTPException(status_code=401, detail="Account no longer exists")
    db.query(models.Post).filter_by(author_id=user.id).delete(synchronize_session=False)
    db.delete(user)
    db.commit()


Username = Path(pattern=r"^[A-Za-z0-9_]{3,30}$")


def member(username: str, db: Session) -> models.User:
    # Usernames are stored lowercase; "me" is too short to be one, so /users/me never lands here.
    user = db.query(models.User).filter_by(username=username.lower()).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Member not found")
    return user


def published_by(db: Session, user: models.User):
    return db.query(models.Post).filter(models.Post.author_id == user.id, models.Post.published.is_(True))


@router.get("/{username}", response_model=schemas.ProfileResponse)
def get_profile(
    username: str = Username,
    db: Session = Depends(get_db),
    viewer: models.User = Depends(get_current_user),
):
    user = member(username, db)
    return {"username": user.username, "picture_id": user.picture_id, "post_count": published_by(db, user).count()}


@router.get("/{username}/posts", response_model=schemas.PostPage)
def profile_posts(
    username: str = Username,
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    viewer: models.User = Depends(get_current_user),
):
    query = published_by(db, member(username, db)).options(selectinload(models.Post.author))
    result = page_of(query, *page)
    with_counts(db, result["items"], viewer)
    return result


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=schemas.UserResponse,
    responses={409: {"description": "Username or email already registered"}},
)
def register_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    new_user = models.User(
        username=user.username,
        email=str(user.email),
        password_hash=hash_password(user.password.get_secret_value()),
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # PostgreSQL uniqueness failures use SQLSTATE 23505. SQLite is used in tests.
        is_unique_violation = (
            getattr(exc.orig, "pgcode", None) == "23505"
            or getattr(exc.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_CONSTRAINT_UNIQUE
        )
        if is_unique_violation:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Account already exists"
            ) from None
        raise
    db.refresh(new_user)
    return new_user
