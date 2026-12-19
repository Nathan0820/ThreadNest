from datetime import datetime, timezone

from .database import Base
from sqlalchemy import LargeBinary, TIMESTAMP, Column, Integer, String, Boolean, ForeignKey, func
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

    title = Column(String, nullable=False)
    content = Column(String, nullable=False)
    published = Column(Boolean, server_default="TRUE", nullable=False)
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
    created_at = Column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
