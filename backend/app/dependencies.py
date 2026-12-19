from hmac import compare_digest

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from . import models
from .database import get_db
from .security import account_binding, decode_access_token


bearer = HTTPBearer(auto_error=False)


def unauthorized():
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> models.User | None:
    if credentials is None:
        if "authorization" in request.headers:
            raise unauthorized()
        return None
    try:
        user_id, binding = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        raise unauthorized() from None
    user = db.get(models.User, user_id)
    if user is None or not compare_digest(binding, account_binding(user.password_hash)):
        raise unauthorized()
    return user


def get_current_user(user: models.User | None = Depends(get_optional_user)) -> models.User:
    if user is None:
        raise unauthorized()
    return user
