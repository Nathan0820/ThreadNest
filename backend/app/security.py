from datetime import datetime, timedelta, timezone
import hmac
import os
import threading

import jwt
from fastapi import HTTPException
from pwdlib import PasswordHash


_password_hash = PasswordHash.recommended()
# Each Argon2 call uses 64 MiB; cap concurrent calls so login bursts can't exhaust the 512 MB task.
# shortcut: queues instead of rejecting, so a login flood still slows sign-in; replace with per-IP rate limiting (PRD P6)
_hash_slots = threading.BoundedSemaphore(2)
# Give up well before the gateway's 10 s timeout so waiting requests can't pile up and hold threads.
HASH_WAIT_SECONDS = 5


def _argon2(operation, *args):
    if not _hash_slots.acquire(timeout=HASH_WAIT_SECONDS):
        raise HTTPException(503, "Too many sign-in attempts right now. Please try again.")
    try:
        return operation(*args)
    finally:
        _hash_slots.release()
ACCESS_TOKEN_EXPIRE_SECONDS = 30 * 60
JWT_ALGORITHM = "HS256"
JWT_ISSUER = "social-api"
JWT_AUDIENCE = "social-api"


def hash_password(password: str) -> str:
    return _argon2(_password_hash.hash, password)


def verify_password(password: str, hashed_password: str) -> bool:
    return _argon2(_password_hash.verify, password, hashed_password)


# Unknown accounts still perform Argon2 verification before login is rejected.
DUMMY_PASSWORD_HASH = hash_password("dummy-password-used-only-for-timing")


def get_jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET_KEY", "")
    if not secret.strip() or len(secret.encode("utf-8")) < 32:
        raise RuntimeError(
            "Set JWT_SECRET_KEY to a random secret of at least 32 bytes before starting the API"
        )
    return secret


def account_binding(password_hash: str) -> str:
    # The salted hash changes even when a deleted ID and password are reused.
    return hmac.digest(get_jwt_secret().encode(), b"account:" + password_hash.encode(), "sha256").hex()


def create_access_token(user_id: int, password_hash: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user_id),
            "account": account_binding(password_hash),
            "iat": now,
            "exp": now + timedelta(seconds=ACCESS_TOKEN_EXPIRE_SECONDS),
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
            "token_type": "access",
        },
        get_jwt_secret(),
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> tuple[int, str]:
    secret = get_jwt_secret()
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={"require": ["sub", "iat", "exp", "iss", "aud", "token_type"]},
        )
        subject = claims["sub"]
        if (
            claims["token_type"] != "access"
            or not isinstance(subject, str)
            or not 1 <= len(subject) <= 10
            or not subject.isascii()
            or not subject.isdecimal()
        ):
            raise jwt.InvalidTokenError("Invalid access token")
        user_id = int(subject)
        if not 1 <= user_id <= 2147483647 or str(user_id) != subject:
            raise jwt.InvalidTokenError("Invalid subject")
        binding = claims.get("account")
        if not isinstance(binding, str) or not binding.isascii():
            raise jwt.InvalidTokenError("Invalid account binding")
        return user_id, binding
    except (TypeError, ValueError, OverflowError) as exc:
        raise jwt.InvalidTokenError("Invalid access token") from exc
