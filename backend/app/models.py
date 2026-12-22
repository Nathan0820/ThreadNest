from datetime import datetime, timezone

from .database import Base
from sqlalchemy import BigInteger, CheckConstraint, LargeBinary, TIMESTAMP, Column, Index, Integer, String, Boolean, ForeignKey, UniqueConstraint, func, true, false, and_
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import deferred, relationship


class Post(Base):
    __tablename__ = "posts"

    id = Column(Integer, primary_key=True, nullable=False)
    author_id = Column(Integer, ForeignKey("users.id", name="fk_posts_author_id_users", ondelete="RESTRICT"), nullable=True, index=True)
    author = relationship("User", back_populates="posts")
    @property
    def author_username(self):
        return self.author.username if self.author is not None else None

    @property
    def author_picture_id(self):
        return self.author.picture_id if self.author is not None else None

    @property
    def author_is_private(self):
        return self.author is not None and self.author.is_private

    title = Column(String, nullable=False)
    content = Column(String, nullable=False)
    published = Column(Boolean, server_default="TRUE", nullable=False)
    # Stays true once members could read the post, so publishing it again keeps its first date.
    ever_published = Column(Boolean, server_default=false(), nullable=False)
    comments_open = Column(Boolean, server_default=true(), nullable=False)
    # Set by an operator; a hidden post is treated like a draft for everyone but its author.
    hidden_at = Column(TIMESTAMP(timezone=True), nullable=True)

    @hybrid_property
    def listed(self):
        """Shown to members other than the author: published and not hidden by an operator."""
        return self.published and self.hidden_at is None

    @listed.expression
    def listed(cls):
        return and_(cls.published.is_(True), cls.hidden_at.is_(None))

    @property
    def hidden(self):
        return self.hidden_at is not None
    # The app sets microseconds itself: SQLite's now() drops them, which breaks feed cursors.
    created_at = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, nullable=False)
    username = Column(String(30), nullable=False, unique=True)
    email = Column(String(254), nullable=False, unique=True)
    posts = relationship("Post", back_populates="author", passive_deletes="all")
    picture_id = Column(String(32), unique=True, index=True)
    picture = deferred(Column(LargeBinary))
    password_hash = Column(String, nullable=False)
    # Granted only by scripts/set_operator.py; never through the API.
    is_operator = Column(Boolean, server_default=false(), nullable=False)
    email_verified_at = Column(TIMESTAMP(timezone=True), nullable=True)
    # Private: following needs the owner's approval (P11).
    is_private = Column(Boolean, server_default=false(), nullable=False)
    created_at = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )

    @property
    def email_verified(self):
        return self.email_verified_at is not None


class Like(Base):
    """One member's like of one post. The composite key allows at most one."""

    __tablename__ = "likes"

    user_id = Column(
        Integer, ForeignKey("users.id", name="fk_likes_user_id_users", ondelete="CASCADE"), primary_key=True
    )
    # Counts group by post, so post_id needs its own index (the key leads with user_id).
    post_id = Column(
        Integer, ForeignKey("posts.id", name="fk_likes_post_id_posts", ondelete="CASCADE"),
        primary_key=True, index=True,
    )
    created_at = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )


class Comment(Base):
    """One level of plain-text comments on a post, oldest first."""

    __tablename__ = "comments"
    __table_args__ = (
        # A retried submission carries the same client_id, so it can only create one comment.
        UniqueConstraint("author_id", "client_id", name="uq_comments_author_id_client_id"),
        Index("ix_comments_post_id_created_at_id", "post_id", "created_at", "id"),
    )

    id = Column(Integer, primary_key=True, nullable=False)
    post_id = Column(
        Integer, ForeignKey("posts.id", name="fk_comments_post_id_posts", ondelete="CASCADE"), nullable=False
    )
    author_id = Column(
        Integer, ForeignKey("users.id", name="fk_comments_author_id_users", ondelete="CASCADE"), nullable=False
    )
    author = relationship("User")

    @property
    def author_username(self):
        return self.author.username

    @property
    def author_picture_id(self):
        return self.author.picture_id

    content = Column(String, nullable=False)
    client_id = Column(String(64), nullable=False)
    # Set by the app, with microseconds, for the same cursor reason as posts.
    created_at = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = Column(TIMESTAMP(timezone=True), nullable=True)


class Follow(Base):
    """One member following another. The composite key allows each direction once."""

    __tablename__ = "follows"
    __table_args__ = (CheckConstraint("follower_id <> followed_id", name="ck_follows_not_self"),)

    # The key leads with follower_id, which serves "who do I follow".
    follower_id = Column(
        Integer, ForeignKey("users.id", name="fk_follows_follower_id_users", ondelete="CASCADE"), primary_key=True
    )
    # "Who follows me" needs followed_id first.
    followed_id = Column(
        Integer, ForeignKey("users.id", name="fk_follows_followed_id_users", ondelete="CASCADE"),
        primary_key=True, index=True,
    )
    follower = relationship("User", foreign_keys=[follower_id])
    followed = relationship("User", foreign_keys=[followed_id])
    # Set by the app, with microseconds, so list cursors never tie on whole seconds.
    created_at = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )


class FollowRequest(Base):
    """A pending follow of a private account. Kept apart from follows, which always means approved."""

    __tablename__ = "follow_requests"
    __table_args__ = (CheckConstraint("requester_id <> owner_id", name="ck_follow_requests_not_self"),)

    requester_id = Column(
        Integer, ForeignKey("users.id", name="fk_follow_requests_requester_id_users", ondelete="CASCADE"),
        primary_key=True,
    )
    # The owner's pending requests, and going public, need owner_id first.
    owner_id = Column(
        Integer, ForeignKey("users.id", name="fk_follow_requests_owner_id_users", ondelete="CASCADE"),
        primary_key=True, index=True,
    )
    created_at = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )


class Activity(Base):
    """One entry in a member's private Activity: a new follower, or a like or comment on their post.

    Written in the same transaction as the action. Undoing a like or follow deletes the entry in code;
    every foreign key cascades, so deleting the comment, post or either account removes it too.
    """

    __tablename__ = "activities"
    __table_args__ = (
        CheckConstraint("kind IN ('follow', 'follow_request', 'like', 'comment')", name="ck_activities_kind"),
        CheckConstraint("actor_id <> recipient_id", name="ck_activities_not_self"),
        # A member's Activity, newest first, paged with the (created_at, id) cursor.
        Index("ix_activities_recipient_id_created_at_id", "recipient_id", "created_at", "id"),
    )

    id = Column(Integer, primary_key=True, nullable=False)
    recipient_id = Column(
        Integer, ForeignKey("users.id", name="fk_activities_recipient_id_users", ondelete="CASCADE"), nullable=False
    )
    # shortcut: no index on actor_id, so deleting an account scans activities; add one if that gets slow.
    actor_id = Column(
        Integer, ForeignKey("users.id", name="fk_activities_actor_id_users", ondelete="CASCADE"), nullable=False
    )
    kind = Column(String(16), nullable=False)
    # Indexed so deleting a post or comment, and undoing a like, find their entries without a scan.
    post_id = Column(
        Integer, ForeignKey("posts.id", name="fk_activities_post_id_posts", ondelete="CASCADE"), index=True
    )
    comment_id = Column(
        Integer, ForeignKey("comments.id", name="fk_activities_comment_id_comments", ondelete="CASCADE"), index=True
    )
    created_at = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now(),
        default=lambda: datetime.now(timezone.utc),
    )
    read_at = Column(TIMESTAMP(timezone=True), nullable=True)
    actor = relationship("User", foreign_keys=[actor_id])
    post = relationship("Post")
    comment = relationship("Comment")


class ModerationAction(Base):
    """Audit log: one row per hide or un-hide. Kept when the post or the operator is deleted."""

    __tablename__ = "moderation_actions"
    __table_args__ = (CheckConstraint("action IN ('hide', 'unhide')", name="ck_moderation_actions_action"),)

    id = Column(Integer, primary_key=True)
    operator_id = Column(Integer, ForeignKey("users.id", name="fk_moderation_actions_operator_id_users", ondelete="SET NULL"), nullable=True, index=True)
    post_id = Column(Integer, ForeignKey("posts.id", name="fk_moderation_actions_post_id_posts", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(8), nullable=False)
    reason = Column(String(500), nullable=False)
    operator = relationship("User")
    post = relationship("Post")
    created_at = Column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now(), default=lambda: datetime.now(timezone.utc))


class RateLimit(Base):
    """One fixed-window counter per key, such as "login:email:maya@example.com"."""

    __tablename__ = "rate_limits"

    key = Column(String(400), primary_key=True)
    hits = Column(Integer, nullable=False)
    # Unix seconds; BigInteger so the column outlives 2038.
    expires_at = Column(BigInteger, nullable=False)


class AccountToken(Base):
    """A single-use emailed link. Only the SHA-256 of the token is stored."""

    __tablename__ = "account_tokens"
    __table_args__ = (
        CheckConstraint("purpose IN ('verify', 'reset')", name="ck_account_tokens_purpose"),
        UniqueConstraint("token_hash", name="uq_account_tokens_token_hash"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", name="fk_account_tokens_user_id_users", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    purpose = Column(String(8), nullable=False)
    token_hash = Column(String(64), nullable=False)
    expires_at = Column(TIMESTAMP(timezone=True), nullable=False)
    used_at = Column(TIMESTAMP(timezone=True), nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now(), default=lambda: datetime.now(timezone.utc))


class PostPhoto(Base):
    """A re-encoded JPEG in media storage under photo_key(id). post_id stays empty until a post claims it."""

    __tablename__ = "post_photos"
    __table_args__ = (CheckConstraint("position BETWEEN 0 AND 3", name="ck_post_photos_position"),)

    id = Column(String(32), primary_key=True)
    owner_id = Column(
        Integer, ForeignKey("users.id", name="fk_post_photos_owner_id_users", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    post_id = Column(
        Integer, ForeignKey("posts.id", name="fk_post_photos_post_id_posts", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    position = Column(Integer, nullable=False, server_default="0")
    width = Column(Integer, nullable=False)
    height = Column(Integer, nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now(), default=lambda: datetime.now(timezone.utc))
