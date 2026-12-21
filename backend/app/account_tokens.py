"""Single-use emailed tokens: issue one, or use one up atomically."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from . import models

VERIFY_LIFETIME = timedelta(hours=24)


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


def use(db: Session, token: str, purpose: str) -> int | None:
    """Mark the token used and return its user ID, or None if it is unknown, used or expired.

    One conditional UPDATE, so two concurrent requests with the same token can't both win.
    The caller commits.
    """
    now = datetime.now(timezone.utc)
    table = models.AccountToken
    return db.execute(
        update(table)
        .where(table.token_hash == digest(token), table.purpose == purpose,
               table.used_at.is_(None), table.expires_at > now)
        .values(used_at=now)
        .returning(table.user_id)
    ).scalar_one_or_none()
