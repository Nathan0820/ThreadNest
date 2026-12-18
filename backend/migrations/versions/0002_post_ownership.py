"""Preserve existing posts and add nullable author ownership."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("posts") as batch:
        batch.add_column(sa.Column("author_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_posts_author_id_users", "users", ["author_id"], ["id"], ondelete="RESTRICT")
        batch.create_index("ix_posts_author_id", ["author_id"])


def downgrade():
    with op.batch_alter_table("posts") as batch:
        batch.drop_index("ix_posts_author_id")
        batch.drop_constraint("fk_posts_author_id_users", type_="foreignkey")
        batch.drop_column("author_id")
