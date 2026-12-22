"""First publication: posts.ever_published, so a draft is dated when it is first published."""

from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("posts", sa.Column("ever_published", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.execute("UPDATE posts SET ever_published = published")


def downgrade():
    # Plain DROP COLUMN (SQLite 3.35+): a batch rebuild of posts would trip the foreign keys pointing at it.
    op.drop_column("posts", "ever_published")
