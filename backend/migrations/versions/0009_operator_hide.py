"""Operators can hide and un-hide posts; every decision goes into moderation_actions."""

from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("is_operator", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("posts", sa.Column("hidden_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.create_table(
        "moderation_actions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("operator_id", sa.Integer(), nullable=True),
        sa.Column("post_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=8), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["operator_id"], ["users.id"], name="fk_moderation_actions_operator_id_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], name="fk_moderation_actions_post_id_posts", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_moderation_actions"),
        sa.CheckConstraint("action IN ('hide', 'unhide')", name="ck_moderation_actions_action"),
    )
    op.create_index("ix_moderation_actions_operator_id", "moderation_actions", ["operator_id"])
    op.create_index("ix_moderation_actions_post_id", "moderation_actions", ["post_id"])


def downgrade():
    op.drop_index("ix_moderation_actions_post_id", table_name="moderation_actions")
    op.drop_index("ix_moderation_actions_operator_id", table_name="moderation_actions")
    op.drop_table("moderation_actions")
    # Plain DROP COLUMN (SQLite 3.35+): a batch rebuild of users would trip the foreign keys pointing at it.
    op.drop_column("posts", "hidden_at")
    op.drop_column("users", "is_operator")
