"""house price indexes

Revision ID: b6c1e9f4a2d7
Revises: a9d4c7e1b350
Create Date: 2026-12-29

"""

import sqlalchemy as sa
from alembic import op

revision = "b6c1e9f4a2d7"
down_revision = "a9d4c7e1b350"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "house_price_indexes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("series_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("index_value", sa.Float(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("released_on", sa.Date(), nullable=False),
        sa.Column("scraped_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("series_id", "year", name="uq_house_price_series_year"),
    )


def downgrade() -> None:
    op.drop_table("house_price_indexes")
