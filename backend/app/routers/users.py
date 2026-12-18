import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..dependencies import get_current_user
from ..security import hash_password


router = APIRouter(prefix="/users", tags=["Access Control"])


@router.get(
    "/me",
    response_model=schemas.UserResponse,
    responses={401: {"description": "Missing or invalid access token"}},
)
def get_me(current_user: models.User = Depends(get_current_user)):
    return current_user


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
