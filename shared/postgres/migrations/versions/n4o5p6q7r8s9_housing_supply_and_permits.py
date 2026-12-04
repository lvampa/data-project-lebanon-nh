"""add NH OPD housing supply and Census building permits

Revision ID: n4o5p6q7r8s9
Revises: e4b9c2d7a815
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op

revision = "n4o5p6q7r8s9"
down_revision = "e4b9c2d7a815"
branch_labels = None
depends_on = None

TEXT_COLUMNS = (
    "county_code",
    "census_place_code",
    "fips_place_code",
    "fips_mcd_code",
)
OTHER_TEXT_COLUMNS = (
    "csa_code",
    "cbsa_code",
    "footnote_code",
    "central_city",
    "zip_code",
    "region_code",
    "division_code",
)
STRUCTURES = ("1", "2", "3_4", "5_plus")
FIELDS = ("bldgs", "units", "value")
COUNT_COLUMNS = [
    f"{prefix}{field}_{structure}"
    for prefix in ("", "rep_")
    for structure in STRUCTURES
    for field in FIELDS
]


def count_type(name: str) -> sa.BigInteger | sa.Integer:
    # Dollar values pass 2^31 for the largest places, such as Brooklyn in 2015.
    return sa.BigInteger() if "value" in name else sa.Integer()


def upgrade() -> None:
    op.create_table(
        "housing_supply",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cousub", sa.Text(), nullable=False),
        sa.Column("town", sa.Text(), nullable=False),
        sa.Column("county", sa.Text(), nullable=False),
        sa.Column("region", sa.Text(), nullable=False),
        sa.Column("region_name", sa.Text(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("measure", sa.Text(), nullable=False),
        sa.Column("structure", sa.Text(), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("scraped_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "cousub", "year", "measure", "structure", name="uq_housing_supply_figure"
        ),
    )
    op.create_table(
        "building_permits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("state_code", sa.Text(), nullable=False),
        sa.Column("place_id", sa.Text(), nullable=False),
        *[sa.Column(name, sa.Text(), nullable=True) for name in TEXT_COLUMNS],
        sa.Column("place_name", sa.Text(), nullable=False),
        sa.Column("population", sa.Integer(), nullable=True),
        *[sa.Column(name, sa.Text(), nullable=True) for name in OTHER_TEXT_COLUMNS],
        sa.Column("months_reported", sa.Integer(), nullable=True),
        sa.Column("source_code", sa.Integer(), nullable=True),
        *[sa.Column(name, count_type(name), nullable=True) for name in COUNT_COLUMNS],
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("scraped_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "year", "month", "state_code", "place_id", name="uq_building_permits_place"
        ),
    )


def downgrade() -> None:
    op.drop_table("building_permits")
    op.drop_table("housing_supply")
