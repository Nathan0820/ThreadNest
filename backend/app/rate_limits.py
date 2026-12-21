"""Fixed-window rate limits stored in Postgres, so every API task shares one count."""

import hmac
import os
import time

from fastapi import Depends, HTTPException, Request
from sqlalchemy import case
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from . import models
from .database import get_db
from .dependencies import get_current_user

# (allowed hits, window in seconds)
LOGIN_PER_EMAIL = (5, 15 * 60)  # failed attempts; a successful sign-in clears it
LOGIN_PER_ADDRESS = (20, 15 * 60)
SIGNUP_PER_ADDRESS = (5, 60 * 60)
WRITES_PER_ACCOUNT = (60, 60)
PHOTOS_PER_ACCOUNT = (30, 60 * 60)
VERIFY_EMAILS_PER_ACCOUNT = (3, 15 * 60)
RECOVERY_PER_EMAIL = (3, 15 * 60)
RECOVERY_PER_ADDRESS = (10, 15 * 60)


def hit(db: Session, key: str, limit: tuple[int, int]) -> None:
    """Count one attempt and commit it; raise 429 once the window is over the limit."""
    allowed, seconds = limit
    now = int(time.time())
    insert = postgresql.insert if db.get_bind().dialect.name == "postgresql" else sqlite.insert
    table = models.RateLimit
    live = table.expires_at > now
    # One atomic upsert, so concurrent requests can't both read the same count.
    statement = (
        insert(table)
        .values(key=key, hits=1, expires_at=now + seconds)
        .on_conflict_do_update(
            index_elements=[table.key],
            set_={
                "hits": case((live, table.hits + 1), else_=1),
                "expires_at": case((live, table.expires_at), else_=now + seconds),
            },
        )
        .returning(table.hits, table.expires_at)
    )
    hits, expires_at = db.execute(statement).one()
    # shortcut: expired rows stay until their key is hit again; add a periodic DELETE if the table grows
    db.commit()
    if hits > allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Please try again later.",
            headers={"Retry-After": str(max(1, expires_at - now))},
        )


def clear(db: Session, key: str) -> None:
    db.query(models.RateLimit).filter(models.RateLimit.key == key).delete()
    db.commit()


def client_address(request: Request) -> str | None:
    """The browser's address as reported by the Next.js gateway, or None when it can't be trusted.

    The API only ever sees the gateway's own address, so the gateway forwards the browser's with a
    shared secret. Without GATEWAY_SECRET, per-address limits are skipped rather than lumping every
    member into one bucket.
    """
    secret = os.environ.get("GATEWAY_SECRET", "")
    given = request.headers.get("x-gateway-secret", "")
    if len(secret) < 32 or not hmac.compare_digest(secret.encode(), given.encode()):
        return None
    # An IPv6 address is at most 45 characters; the cap keeps a forged value inside rate_limits.key.
    return request.headers.get("x-client-address", "")[:64] or None


def limit_writes(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)) -> models.User:
    """get_current_user for write routes: also counts the write against the account."""
    hit(db, f"write:user:{user.id}", WRITES_PER_ACCOUNT)
    return user
