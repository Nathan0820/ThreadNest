from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from .. import account_tokens, models, schemas
from ..database import get_db
from ..rate_limits import LOGIN_PER_ADDRESS, LOGIN_PER_EMAIL, clear, client_address, hit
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
    responses={
        401: {"description": "Incorrect email or password"},
        429: {"description": "Too many attempts; see Retry-After"},
    },
)
def login(
    credentials: schemas.UserLogin,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    # Counted before Argon2, so throttled attempts cost no hashing.
    address = client_address(request)
    if address:
        hit(db, f"login:address:{address}", LOGIN_PER_ADDRESS)
    email_key = f"login:email:{str(credentials.email).lower()}"
    hit(db, email_key, LOGIN_PER_EMAIL)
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
    clear(db, email_key)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return schemas.TokenResponse(
        access_token=create_access_token(user.id, user.password_hash),
        token_type="bearer",
        expires_in=ACCESS_TOKEN_EXPIRE_SECONDS,
    )


@router.post(
    "/email-verification",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={400: {"description": "Link is invalid, used or expired"}},
)
def verify_email(body: schemas.EmailVerification, db: Session = Depends(get_db)):
    # No sign-in needed: the link may be opened on another device. The token alone proves the mailbox.
    user_id = account_tokens.use(db, body.token, "verify")
    if user_id is None:
        raise HTTPException(status_code=400, detail="This link is invalid or has expired")
    db.query(models.User).filter(models.User.id == user_id, models.User.email_verified_at.is_(None)).update(
        {"email_verified_at": datetime.now(timezone.utc)}, synchronize_session=False
    )
    db.commit()
