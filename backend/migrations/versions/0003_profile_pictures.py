"""Store one optional, replaceable thumbnail per user."""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("picture_id", sa.String(32), nullable=True))
    op.add_column("users", sa.Column("picture", sa.LargeBinary(), nullable=True))
    op.create_index("ix_users_picture_id", "users", ["picture_id"], unique=True)


def downgrade():
    op.drop_index("ix_users_picture_id", table_name="users")
    op.drop_column("users", "picture")
    op.drop_column("users", "picture_id")
