"""tax rates by year

`tax_rates` holds Lebanon's property tax rate for each tax year, one row per year, filled by
`uv run tax-rates` from a seed file. `public_tax_rates` is what the export reads.

Revision ID: d9e5a3b72c48
Revises: c8d4f2a61b37
Create Date: 2026-12-26 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d9e5a3b72c48"
down_revision: str | Sequence[str] | None = "c8d4f2a61b37"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tax_rates",
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("municipal", sa.Numeric(6, 2), nullable=False),
        sa.Column("county", sa.Numeric(6, 2), nullable=False),
        sa.Column("local_school", sa.Numeric(6, 2), nullable=False),
        sa.Column("state_school", sa.Numeric(6, 2), nullable=False),
        sa.Column("total", sa.Numeric(6, 2), nullable=False),
        sa.Column("ratio", sa.Numeric(5, 2), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("year"),
    )
    op.execute(
        "CREATE VIEW public_tax_rates AS"
        " SELECT year, municipal, county, local_school, state_school, total, ratio"
        " FROM tax_rates"
    )


def downgrade() -> None:
    op.execute("DROP VIEW public_tax_rates")
    op.drop_table("tax_rates")
