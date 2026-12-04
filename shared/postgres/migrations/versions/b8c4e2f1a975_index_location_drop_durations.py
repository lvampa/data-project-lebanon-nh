"""index log_entries.location, and drop the two unread duration columns

Revision ID: b8c4e2f1a975
Revises: a4b7d1e08c93
Create Date: 2026-12-03

`response_seconds` and `scene_seconds` were worked out from the dispatch timestamps and
read by nothing. The downgrade adds them back empty.
"""

import sqlalchemy as sa
from alembic import op

revision = "b8c4e2f1a975"
down_revision = "a4b7d1e08c93"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("idx_log_entries_location", "log_entries", ["location"])
    op.drop_column("log_entries", "response_seconds")
    op.drop_column("log_entries", "scene_seconds")


def downgrade() -> None:
    op.add_column("log_entries", sa.Column("scene_seconds", sa.Integer()))
    op.add_column("log_entries", sa.Column("response_seconds", sa.Integer()))
    op.drop_index("idx_log_entries_location", table_name="log_entries")
