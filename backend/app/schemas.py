from datetime import datetime
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints, field_validator


class PostBase(BaseModel):
    title: str
    content: str
    published: bool = True


class PostCreate(PostBase):
    # Limits live here, not in PostBase, so responses for older posts still serialize.
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class PostResponse(PostBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    author_id: int | None
    author_username: str | None = None
    author_picture_id: str | None = None
    created_at: datetime
    like_count: int = 0
    liked_by_me: bool = False


class PostEnvelope(BaseModel):
    data: PostResponse


class PostPage(BaseModel):
    items: list[PostResponse]
    next_cursor: str | None


class OwnerPostPage(PostPage):
    published_total: int
    draft_total: int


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
