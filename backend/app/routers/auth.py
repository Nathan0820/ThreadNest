from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from .. import account_tokens, mail, models, schemas
from ..database import get_db
from ..rate_limits import (
    LOGIN_PER_ADDRESS, LOGIN_PER_EMAIL, RECOVERY_PER_ADDRESS, RECOVERY_PER_EMAIL, clear, client_address, hit,
)
from ..security import (
    ACCESS_TOKEN_EXPIRE_SECONDS,
    DUMMY_PASSWORD_HASH,
    create_access_token,
    hash_password,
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


@router.post(
    "/password-recovery",
    status_code=status.HTTP_202_ACCEPTED,
    responses={429: {"description": "Too many requests; see Retry-After"}},
)
def request_password_reset(
    body: schemas.PasswordRecovery, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)
):
    """Always the same 202, so the answer never tells whether an account exists or is verified."""
    address = client_address(request)
    if address:
        hit(db, f"recovery:address:{address}", RECOVERY_PER_ADDRESS)
    hit(db, f"recovery:email:{body.email}", RECOVERY_PER_EMAIL)
    user = db.query(models.User).filter(
        models.User.email == str(body.email), models.User.email_verified_at.is_not(None)
    ).first()
    if user is not None:
        token = account_tokens.issue(db, user.id, "reset", account_tokens.RESET_LIFETIME)
        email = user.email
        db.commit()
        # Sent after the response, so delivery time can't reveal the account either.
        background.add_task(
            mail.send, email, "Reset your Threadnest password",
            "Open this link to choose a new password. It works once and expires in 30 minutes.\n\n"
            f"{mail.app_link('/reset-password', token)}\n\n"
            "If you didn’t ask for this, ignore this email. Your password stays the same.",
        )
    return {"detail": "If that email belongs to a verified account, a reset link is on its way."}


@router.post(
    "/password-reset",
    response_model=schemas.PasswordResetResponse,
    responses={400: {"description": "Link is invalid, used or expired"}},
)
def reset_password(body: schemas.PasswordReset, db: Session = Depends(get_db)):
    invalid = HTTPException(status_code=400, detail="This link is invalid or has expired")
    # Cheap check first, so made-up tokens never cost an Argon2 hash.
    if db.query(models.AccountToken.id).filter(*account_tokens.live(body.token, "reset")).first() is None:
        raise invalid
    # Return the pooled connection before a possibly queued Argon2 hash.
    db.rollback()
    password_hash = hash_password(body.password.get_secret_value())
    user_id = account_tokens.use(db, body.token, "reset")
    if user_id is None:
        raise invalid
    # A new hash changes the account binding, so every earlier access token stops working.
    user = db.query(models.User).filter_by(id=user_id).one()
    user.password_hash = password_hash
    db.query(models.AccountToken).filter_by(user_id=user_id, purpose="reset", used_at=None).update(
        {"used_at": datetime.now(timezone.utc)}, synchronize_session=False
    )
    email = user.email
    db.commit()
    # Failed sign-ins before the reset shouldn't keep the member out with their new password.
    clear(db, f"login:email:{email}")
    # The token proved the mailbox, so its holder may learn the address and sign straight in.
    return {"email": email}
