import sqlite3
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .. import account_tokens, mail, models, schemas
from ..database import get_db
from ..dependencies import get_current_user
from ..rate_limits import SIGNUP_PER_ADDRESS, VERIFY_EMAILS_PER_ACCOUNT, client_address, hit, limit_writes
from ..security import hash_password, verify_password
from .posts import discard_photos, insert_once, notify, page_of, page_params, with_counts


router = APIRouter(prefix="/users", tags=["Access Control"])


@router.get(
    "/me",
    response_model=schemas.UserResponse,
    responses={401: {"description": "Missing or invalid access token"}},
)
def get_me(current_user: models.User = Depends(get_current_user)):
    return current_user


@router.post(
    "/me/verification",
    status_code=status.HTTP_202_ACCEPTED,
    responses={409: {"description": "Email already verified"}, 429: {"description": "Too many requests"}},
)
def resend_verification(
    background: BackgroundTasks,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.email_verified:
        raise HTTPException(status_code=409, detail="Email already verified")
    hit(db, f"verify:user:{current_user.id}", VERIFY_EMAILS_PER_ACCOUNT)
    token = account_tokens.issue(db, current_user.id, "verify", account_tokens.VERIFY_LIFETIME)
    email = current_user.email
    db.commit()
    send_verification(background, email, token)


@router.post("/me/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    confirmation: schemas.DeleteAccount,
    current_user: models.User = Depends(limit_writes),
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
    photo_ids = [row.id for row in db.query(models.PostPhoto.id).filter_by(owner_id=user.id)]
    db.query(models.Post).filter_by(author_id=user.id).delete(synchronize_session=False)
    # Counters aren't foreign keys: drop this account's, so a reused ID or email starts fresh.
    keys = [
        f"write:user:{user.id}", f"verify:user:{user.id}", f"photo:user:{user.id}",
        f"login:email:{user.email}", f"recovery:email:{user.email}",
    ]
    db.query(models.RateLimit).filter(models.RateLimit.key.in_(keys)).delete(synchronize_session=False)
    db.delete(user)
    db.commit()
    # The rows went with the account, so a file that fails to delete is only logged.
    discard_photos(db, photo_ids)


Username = Path(pattern=r"^[A-Za-z0-9_]{3,30}$")


def member(username: str, db: Session, *, lock: bool = False) -> models.User:
    # Usernames are stored lowercase; "me" is too short to be one, so /users/me never lands here.
    query = db.query(models.User).filter_by(username=username.lower())
    # key_share: two members following each other each hold one row while their new follow checks the
    # other's, which a plain FOR UPDATE turns into a deadlock.
    user = (query.with_for_update(key_share=True) if lock else query).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Member not found")
    return user


def published_by(db: Session, user: models.User):
    return db.query(models.Post).filter(models.Post.author_id == user.id, models.Post.listed)


def require_access(db: Session, user: models.User, viewer: models.User) -> None:
    """A private account's posts and lists are for the owner and approved followers only (P11)."""
    if user.is_private and user.id != viewer.id and db.query(models.Follow).filter_by(
        follower_id=viewer.id, followed_id=user.id
    ).first() is None:
        raise HTTPException(status_code=403, detail="This account is private")


def profile(db: Session, user: models.User, viewer: models.User) -> dict:
    follows = db.query(models.Follow)
    return {
        "username": user.username,
        "picture_id": user.picture_id,
        "post_count": published_by(db, user).count(),
        "follower_count": follows.filter_by(followed_id=user.id).count(),
        "following_count": follows.filter_by(follower_id=user.id).count(),
        "followed_by_me": follows.filter_by(follower_id=viewer.id, followed_id=user.id).count() > 0,
        "follows_me": follows.filter_by(follower_id=user.id, followed_id=viewer.id).count() > 0,
        "is_private": user.is_private,
        "requested_by_me": db.query(models.FollowRequest).filter_by(requester_id=viewer.id, owner_id=user.id).count() > 0,
    }


@router.get("/{username}", response_model=schemas.ProfileResponse)
def get_profile(
    username: str = Username,
    db: Session = Depends(get_db),
    viewer: models.User = Depends(get_current_user),
):
    return profile(db, member(username, db), viewer)


@router.put("/{username}/follow", response_model=schemas.ProfileResponse)
def follow(
    username: str = Username,
    db: Session = Depends(get_db),
    viewer: models.User = Depends(limit_writes),
):
    # Locked so switching to public can't miss a request made at the same moment.
    user = member(username, db, lock=True)
    if user.id == viewer.id:
        raise HTTPException(status_code=400, detail="You can't follow yourself")
    now = datetime.now(timezone.utc)
    following = db.query(models.Follow).filter_by(follower_id=viewer.id, followed_id=user.id).first() is not None
    try:
        if not user.is_private:
            if insert_once(db, models.Follow, follower_id=viewer.id, followed_id=user.id, created_at=now):
                notify(db, "follow", viewer.id, user.id)
        elif not following:
            if insert_once(db, models.FollowRequest, requester_id=viewer.id, owner_id=user.id, created_at=now):
                notify(db, "follow_request", viewer.id, user.id)
        db.commit()
    except IntegrityError:
        # The account was deleted between the lookup and the insert.
        db.rollback()
        raise HTTPException(status_code=404, detail="Member not found")
    return profile(db, user, viewer)


def end_follow(db: Session, follower_id: int, followed_id: int) -> None:
    """Remove a follow or a pending request, and its Activity entry."""
    db.query(models.Follow).filter_by(follower_id=follower_id, followed_id=followed_id).delete(synchronize_session=False)
    db.query(models.FollowRequest).filter_by(requester_id=follower_id, owner_id=followed_id).delete(
        synchronize_session=False
    )
    db.query(models.Activity).filter(
        models.Activity.kind.in_(("follow", "follow_request")),
        models.Activity.actor_id == follower_id,
        models.Activity.recipient_id == followed_id,
    ).delete(synchronize_session=False)


@router.delete("/{username}/follow", response_model=schemas.ProfileResponse)
def unfollow(
    username: str = Username,
    db: Session = Depends(get_db),
    viewer: models.User = Depends(limit_writes),
):
    user = member(username, db)
    end_follow(db, viewer.id, user.id)
    db.commit()
    return profile(db, user, viewer)


def approve(db: Session, owner_id: int, requester_id: int) -> bool:
    """Turn a pending request into a follow. Deleting the request first means only one caller wins it."""
    if not db.query(models.FollowRequest).filter_by(requester_id=requester_id, owner_id=owner_id).delete(
        synchronize_session=False
    ):
        return False
    insert_once(db, models.Follow, follower_id=requester_id, followed_id=owner_id, created_at=datetime.now(timezone.utc))
    # The owner's Activity entry now reads as a new follower.
    db.query(models.Activity).filter_by(kind="follow_request", actor_id=requester_id, recipient_id=owner_id).update(
        {"kind": "follow"}, synchronize_session=False
    )
    return True


@router.put("/me/privacy", response_model=schemas.UserResponse)
def set_privacy(
    body: schemas.PrivacyUpdate,
    db: Session = Depends(get_db),
    viewer: models.User = Depends(limit_writes),
):
    user = db.query(models.User).filter_by(id=viewer.id).with_for_update(key_share=True).one()
    user.is_private = body.private
    if not body.private:
        # Going public lets everyone follow, so waiting requests become follows.
        pending = db.query(models.FollowRequest.requester_id).filter_by(owner_id=user.id).all()
        for (requester_id,) in pending:
            approve(db, user.id, requester_id)
    db.commit()
    db.refresh(user)
    return user


@router.put("/me/follow-requests/{username}", status_code=status.HTTP_204_NO_CONTENT)
def approve_request(
    username: str = Username,
    db: Session = Depends(get_db),
    viewer: models.User = Depends(limit_writes),
):
    requester = member(username, db)
    approved = approve(db, viewer.id, requester.id)
    db.commit()
    # A repeat after approval finds the follow and succeeds; anything else had no request.
    if not approved and db.query(models.Follow).filter_by(follower_id=requester.id, followed_id=viewer.id).first() is None:
        raise HTTPException(status_code=404, detail="No follow request from this member")


@router.delete("/me/follow-requests/{username}", status_code=status.HTTP_204_NO_CONTENT)
def decline_request(
    username: str = Username,
    db: Session = Depends(get_db),
    viewer: models.User = Depends(limit_writes),
):
    requester = member(username, db)
    db.query(models.FollowRequest).filter_by(requester_id=requester.id, owner_id=viewer.id).delete(
        synchronize_session=False
    )
    db.query(models.Activity).filter_by(kind="follow_request", actor_id=requester.id, recipient_id=viewer.id).delete(
        synchronize_session=False
    )
    db.commit()


@router.delete("/me/followers/{username}", status_code=status.HTTP_204_NO_CONTENT)
def remove_follower(
    username: str = Username,
    db: Session = Depends(get_db),
    viewer: models.User = Depends(limit_writes),
):
    end_follow(db, member(username, db).id, viewer.id)
    db.commit()


def connections(
    kind: Literal["followers", "following"],
    username: str,
    page: tuple[int | None, str | None],
    db: Session,
    viewer: models.User,
) -> dict:
    user = member(username, db)
    require_access(db, user, viewer)
    # Followers are the rows pointing at this member; following, the rows leaving them.
    mine, other, person = (
        ("followed_id", "follower_id", models.Follow.follower)
        if kind == "followers"
        else ("follower_id", "followed_id", models.Follow.followed)
    )
    query = db.query(models.Follow).filter(getattr(models.Follow, mine) == user.id).options(selectinload(person))
    result = page_of(query, *page, model=models.Follow, tie=other)
    people = [getattr(row, person.key) for row in result["items"]]
    ids = [person.id for person in people]
    # One query each for the viewer's state on the whole page, not one per row.
    followed = {row[0] for row in db.query(models.Follow.followed_id).filter(
        models.Follow.follower_id == viewer.id, models.Follow.followed_id.in_(ids))}
    follows_me = {row[0] for row in db.query(models.Follow.follower_id).filter(
        models.Follow.followed_id == viewer.id, models.Follow.follower_id.in_(ids))}
    result["items"] = [
        {
            "username": person.username,
            "picture_id": person.picture_id,
            "followed_by_me": person.id in followed,
            "follows_me": person.id in follows_me,
        }
        for person in people
    ]
    return result


# Explicit paths, not /{username}/{kind}, so /users/me/likes still reaches the history router.
@router.get("/{username}/followers", response_model=schemas.ConnectionPage)
def followers(
    username: str = Username,
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    viewer: models.User = Depends(get_current_user),
):
    return connections("followers", username, page, db, viewer)


@router.get("/{username}/following", response_model=schemas.ConnectionPage)
def following(
    username: str = Username,
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    viewer: models.User = Depends(get_current_user),
):
    return connections("following", username, page, db, viewer)


@router.get("/{username}/posts", response_model=schemas.PostPage)
def profile_posts(
    username: str = Username,
    page: tuple[int | None, str | None] = Depends(page_params),
    db: Session = Depends(get_db),
    viewer: models.User = Depends(get_current_user),
):
    user = member(username, db)
    require_access(db, user, viewer)
    query = published_by(db, user).options(selectinload(models.Post.author))
    result = page_of(query, *page)
    with_counts(db, result["items"], viewer)
    return result


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=schemas.UserResponse,
    responses={409: {"description": "Username or email already registered"}},
)
def register_user(
    user: schemas.UserCreate, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)
):
    address = client_address(request)
    if address:
        hit(db, f"signup:address:{address}", SIGNUP_PER_ADDRESS)
    new_user = models.User(
        username=user.username,
        email=str(user.email),
        password_hash=hash_password(user.password.get_secret_value()),
    )
    db.add(new_user)
    try:
        db.flush()
        token = account_tokens.issue(db, new_user.id, "verify", account_tokens.VERIFY_LIFETIME)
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
    send_verification(background, new_user.email, token)
    return new_user


def send_verification(background: BackgroundTasks, email: str, token: str) -> None:
    # Sent after the response: a slow or failed delivery never fails the request.
    background.add_task(
        mail.send, email, "Verify your Threadnest email",
        "Open this link to verify your email address. It works once and expires in 24 hours.\n\n"
        f"{mail.app_link('/verify-email', token)}\n\nIf you didn’t create a Threadnest account, ignore this email.",
    )
