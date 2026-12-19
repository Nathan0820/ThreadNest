import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..dependencies import get_current_user
from ..security import hash_password, verify_password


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
