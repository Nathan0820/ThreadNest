"""Single-use emailed tokens: issue one, or use one up atomically."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from . import models

VERIFY_LIFETIME = timedelta(hours=24)
RESET_LIFETIME = timedelta(minutes=30)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue(db: Session, user_id: int, purpose: str, lifetime: timedelta) -> str:
    """Add a token row (the caller commits) and return the raw token for the email."""
    token = secrets.token_urlsafe(32)
    db.add(models.AccountToken(
        user_id=user_id, purpose=purpose, token_hash=digest(token),
        expires_at=datetime.now(timezone.utc) + lifetime,
    ))
    return token


def live(token: str, purpose: str):
    """Filter for an unused, unexpired token of this purpose."""
    table = models.AccountToken
    return (table.token_hash == digest(token), table.purpose == purpose,
            table.used_at.is_(None), table.expires_at > datetime.now(timezone.utc))


def use(db: Session, token: str, purpose: str) -> int | None:
    """Mark the token used and return its user ID, or None if it is unknown, used or expired.

    One conditional UPDATE, so two concurrent requests with the same token can't both win.
    The caller commits.
    """
    table = models.AccountToken
    return db.execute(
        update(table)
        .where(*live(token, purpose))
        .values(used_at=datetime.now(timezone.utc))
        .returning(table.user_id)
    ).scalar_one_or_none()
