"""drop the AI title of a ballot question

Revision ID: a9d4c7e1b350
Revises: d9e5a3b72c48
Create Date: 2026-12-29

"""

import sqlalchemy as sa
from alembic import op

revision = "a9d4c7e1b350"
down_revision = "d9e5a3b72c48"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("ballot_questions", "ai_title")


def downgrade() -> None:
    # The titles are gone, so rows that exist get an empty one.
    op.add_column(
        "ballot_questions",
        sa.Column("ai_title", sa.Text(), nullable=False, server_default=""),
    )
