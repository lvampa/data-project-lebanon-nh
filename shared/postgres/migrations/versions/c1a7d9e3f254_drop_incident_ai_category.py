"""drop the AI incident category, which nothing published

Revision ID: c1a7d9e3f254
Revises: b8c4e2f1a975
Create Date: 2026-12-03

The published category is `call_category()`. The downgrade adds the column back empty.
"""

import sqlalchemy as sa
from alembic import op

revision = "c1a7d9e3f254"
down_revision = "b8c4e2f1a975"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index(
        "idx_incident_type_categories_category", table_name="incident_type_categories"
    )
    op.drop_column("incident_type_categories", "category")


def downgrade() -> None:
    op.add_column("incident_type_categories", sa.Column("category", sa.Text()))
    op.create_index(
        "idx_incident_type_categories_category",
        "incident_type_categories",
        ["category"],
    )
