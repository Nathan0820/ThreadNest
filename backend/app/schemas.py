from datetime import datetime
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints, field_validator

# PostgreSQL can't store NUL characters, so they are a 422 here instead of a 500 there.
NO_NUL = r"^[^\x00]*$"


class PostBase(BaseModel):
    title: str
    content: str
    published: bool = True


class PostCreate(PostBase):
    # Limits live here, not in PostBase, so responses for older posts still serialize.
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=NO_NUL)]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, pattern=NO_NUL)]
    # Photos from POST /photos, in display order. On an edit, leaving it out keeps the current ones.
    photo_ids: list[Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]] | None = Field(default=None, max_length=4)

    @field_validator("photo_ids")
    @classmethod
    def distinct_photos(cls, value):
        if value is not None and len(set(value)) != len(value):
            raise ValueError("Each photo can appear once")
        return value


class PostPhoto(BaseModel):
    id: str
    width: int
    height: int
    url: str


class PostResponse(PostBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    author_id: int | None
    author_username: str | None = None
    author_picture_id: str | None = None
    author_is_private: bool = False
    created_at: datetime
    like_count: int = 0
    liked_by_me: bool = False
    comment_count: int = 0
    comments_open: bool = True
    hidden: bool = False
    photos: list[PostPhoto] = []


class HiddenSetting(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hidden: bool
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500, pattern=NO_NUL)]


class ModerationItem(BaseModel):
    id: int
    action: Literal["hide", "unhide"]
    reason: str
    created_at: datetime
    operator_username: str | None
    post_id: int | None
    post_title: str | None
    post_author_username: str | None
    post_hidden: bool


class ModerationPage(BaseModel):
    items: list[ModerationItem]
    next_cursor: str | None


class PostEnvelope(BaseModel):
    data: PostResponse


class PostPage(BaseModel):
    items: list[PostResponse]
    next_cursor: str | None


class OwnerPostPage(PostPage):
    published_total: int
    draft_total: int


CommentText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000, pattern=NO_NUL)]


class CommentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: CommentText


class CommentCreate(CommentUpdate):
    # Chosen by the browser once per comment and reused on retry, so a retry can't post twice.
    client_id: str = Field(pattern=r"^[A-Za-z0-9-]{8,64}$")


class CommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    post_id: int
    author_id: int
    author_username: str
    author_picture_id: str | None = None
    content: str
    created_at: datetime
    updated_at: datetime | None = None


class CommentEnvelope(BaseModel):
    data: CommentResponse


class CommentPage(BaseModel):
    items: list[CommentResponse]
    next_cursor: str | None


class CommentSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    open: bool


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    email: EmailStr = Field(max_length=254)
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        if re.fullmatch(r"[A-Za-z0-9_]{3,30}", value) is None:
            raise ValueError("Username must contain only ASCII letters, digits, or underscores")
        return value.lower()

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("Password must contain a non-whitespace character")
        return value


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    picture_id: str | None = None
    email: EmailStr
    created_at: datetime
    is_operator: bool = False
    email_verified: bool = False
    is_private: bool = False


class PrivacyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    private: bool


class ProfileResponse(BaseModel):
    # Public to signed-in members: never the email, and drafts are not counted.
    username: str
    picture_id: str | None = None
    post_count: int
    follower_count: int
    following_count: int
    followed_by_me: bool
    follows_me: bool
    is_private: bool
    # A follow request from the viewer is waiting for this member's approval.
    requested_by_me: bool


class Connection(BaseModel):
    username: str
    picture_id: str | None = None
    followed_by_me: bool
    follows_me: bool


class ConnectionPage(BaseModel):
    items: list[Connection]
    next_cursor: str | None


class ActivityItem(BaseModel):
    id: int
    kind: Literal["follow", "follow_request", "like", "comment"]
    actor_username: str
    actor_picture_id: str | None = None
    # Whether you follow the actor, for Follow back on new followers.
    followed_by_me: bool
    post_id: int | None = None
    post_title: str | None = None
    comment_content: str | None = None
    created_at: datetime
    read: bool


class ActivityPage(BaseModel):
    items: list[ActivityItem]
    next_cursor: str | None


class UnreadCount(BaseModel):
    count: int


class EmailVerification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=128)


class PasswordRecovery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class PasswordResetResponse(BaseModel):
    email: EmailStr


class PasswordReset(EmailVerification):
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        return UserCreate.validate_password(value)


class DeleteAccount(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=30)
    password: SecretStr = Field(min_length=1, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr = Field(max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"]
    expires_in: int


class LikedPost(BaseModel):
    """A row in the member's private history. post_title is None while the post is hidden from them."""

    post_id: int
    post_title: str | None
    created_at: datetime


class LikedPostPage(BaseModel):
    items: list[LikedPost]
    next_cursor: str | None


class MyComment(LikedPost):
    id: int
    content: str


class MyCommentPage(BaseModel):
    items: list[MyComment]
    next_cursor: str | None


class PhotoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    width: int
    height: int
