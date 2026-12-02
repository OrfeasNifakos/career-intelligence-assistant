"""Full-text search column on chunks, for hybrid retrieval.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A generated column keeps the index in step with the text without application code.
    op.execute(
        """
        ALTER TABLE chunks
        ADD COLUMN search_vector tsvector
        GENERATED ALWAYS AS (to_tsvector('english', section || ' ' || content)) STORED
        """
    )
    op.execute("CREATE INDEX ix_chunks_search_vector ON chunks USING gin (search_vector)")


def downgrade() -> None:
    op.execute("DROP INDEX ix_chunks_search_vector")
    op.execute("ALTER TABLE chunks DROP COLUMN search_vector")
