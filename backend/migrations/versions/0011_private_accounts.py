"""Private accounts: users.is_private, follow_requests and the follow_request Activity kind."""

from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def kinds(values):
    with op.batch_alter_table("activities") as batch:
        batch.drop_constraint("ck_activities_kind", type_="check")
        batch.create_check_constraint("ck_activities_kind", f"kind IN ({values})")


def upgrade():
    op.add_column("users", sa.Column("is_private", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table(
        "follow_requests",
        sa.Column("requester_id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["requester_id"], ["users.id"], name="fk_follow_requests_requester_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name="fk_follow_requests_owner_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("requester_id", "owner_id", name="pk_follow_requests"),
        sa.CheckConstraint("requester_id <> owner_id", name="ck_follow_requests_not_self"),
    )
    op.create_index("ix_follow_requests_owner_id", "follow_requests", ["owner_id"])
    kinds("'follow', 'follow_request', 'like', 'comment'")


def downgrade():
    op.execute("DELETE FROM activities WHERE kind = 'follow_request'")
    kinds("'follow', 'like', 'comment'")
    op.drop_index("ix_follow_requests_owner_id", table_name="follow_requests")
    op.drop_table("follow_requests")
    # Plain DROP COLUMN (SQLite 3.35+): a batch rebuild of users would trip the foreign keys pointing at it.
    op.drop_column("users", "is_private")
