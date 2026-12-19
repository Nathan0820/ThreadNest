from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..security import (
    ACCESS_TOKEN_EXPIRE_SECONDS,
    DUMMY_PASSWORD_HASH,
    create_access_token,
    verify_password,
)


router = APIRouter(tags=["Access Control"])


@router.post(
    "/login",
    response_model=schemas.TokenResponse,
    responses={401: {"description": "Incorrect email or password"}},
)
def login(
    credentials: schemas.UserLogin,
    response: Response,
    db: Session = Depends(get_db),
):
    user = (
        db.query(models.User.id, models.User.password_hash)
        .filter(models.User.email == str(credentials.email))
        .first()
    )
    # Return the pooled connection before a possibly queued Argon2 check.
    db.rollback()
    password_valid = verify_password(
        credentials.password.get_secret_value(),
        user.password_hash if user is not None else DUMMY_PASSWORD_HASH,
    )
    if user is None or not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return schemas.TokenResponse(
        access_token=create_access_token(user.id, user.password_hash),
        token_type="bearer",
        expires_in=ACCESS_TOKEN_EXPIRE_SECONDS,
    )
