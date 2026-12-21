"""Post photos: post_photos rows for JPEGs kept in media storage."""

from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "post_photos",
        sa.Column("id", sa.String(32), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("post_id", sa.Integer(), nullable=True),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name="fk_post_photos_owner_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], name="fk_post_photos_post_id_posts", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_post_photos"),
        sa.CheckConstraint("position BETWEEN 0 AND 3", name="ck_post_photos_position"),
    )
    op.create_index("ix_post_photos_owner_id", "post_photos", ["owner_id"])
    op.create_index("ix_post_photos_post_id", "post_photos", ["post_id"])


def downgrade():
    # Rows only: objects left in storage are removed by hand (see backend/README.md).
    op.drop_index("ix_post_photos_post_id", table_name="post_photos")
    op.drop_index("ix_post_photos_owner_id", table_name="post_photos")
    op.drop_table("post_photos")
