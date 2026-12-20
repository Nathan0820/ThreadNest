"""Record each member's Activity: new followers, and likes and comments on their posts."""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "activities",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("recipient_id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("post_id", sa.Integer(), nullable=True),
        sa.Column("comment_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("read_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["recipient_id"], ["users.id"], name="fk_activities_recipient_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], name="fk_activities_actor_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], name="fk_activities_post_id_posts", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["comment_id"], ["comments.id"], name="fk_activities_comment_id_comments", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_activities"),
        sa.CheckConstraint("kind IN ('follow', 'like', 'comment')", name="ck_activities_kind"),
        sa.CheckConstraint("actor_id <> recipient_id", name="ck_activities_not_self"),
    )
    op.create_index("ix_activities_recipient_id_created_at_id", "activities", ["recipient_id", "created_at", "id"])
    op.create_index("ix_activities_post_id", "activities", ["post_id"])
    op.create_index("ix_activities_comment_id", "activities", ["comment_id"])
    # Existing follows, likes and comments arrive as already read, so nobody opens a wall of old news.
    op.execute(
        "INSERT INTO activities (recipient_id, actor_id, kind, created_at, read_at) "
        "SELECT followed_id, follower_id, 'follow', created_at, created_at FROM follows"
    )
    op.execute(
        "INSERT INTO activities (recipient_id, actor_id, kind, post_id, created_at, read_at) "
        "SELECT posts.author_id, likes.user_id, 'like', likes.post_id, likes.created_at, likes.created_at "
        "FROM likes JOIN posts ON posts.id = likes.post_id "
        "WHERE posts.author_id IS NOT NULL AND posts.author_id <> likes.user_id"
    )
    op.execute(
        "INSERT INTO activities (recipient_id, actor_id, kind, post_id, comment_id, created_at, read_at) "
        "SELECT posts.author_id, comments.author_id, 'comment', comments.post_id, comments.id, "
        "comments.created_at, comments.created_at "
        "FROM comments JOIN posts ON posts.id = comments.post_id "
        "WHERE posts.author_id IS NOT NULL AND posts.author_id <> comments.author_id"
    )


def downgrade():
    op.drop_index("ix_activities_comment_id", table_name="activities")
    op.drop_index("ix_activities_post_id", table_name="activities")
    op.drop_index("ix_activities_recipient_id_created_at_id", table_name="activities")
    op.drop_table("activities")
