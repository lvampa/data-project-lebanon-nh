"""add elections, results, turnout and population estimates

Revision ID: m3n4o5p6q7r8
Revises: f3a6c0d94e57
Create Date: 2026-12-01
"""

import sqlalchemy as sa
from alembic import op

revision = "m3n4o5p6q7r8"
down_revision = "f3a6c0d94e57"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "population_estimates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("geoid", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("population", sa.Integer(), nullable=False),
        sa.Column("vintage", sa.Integer(), nullable=False),
        sa.Column("estimates_base", sa.Integer(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("scraped_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "geoid", "year", "vintage", name="uq_population_geoid_year"
        ),
    )
    op.create_table(
        "elections",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("election_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('city', 'primary', 'general', 'presidential')",
            name="ck_elections_kind",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("election_date"),
    )
    op.create_table(
        "election_sheets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("election_id", sa.Integer(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("page_url", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("scraped_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('preliminary', 'final')", name="ck_election_sheets_status"
        ),
        sa.ForeignKeyConstraint(["election_id"], ["elections.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_url"),
    )
    op.create_index(
        "idx_election_sheets_election_id", "election_sheets", ["election_id"]
    )
    op.create_table(
        "election_turnout",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sheet_id", sa.Integer(), nullable=False),
        sa.Column("measure", sa.Text(), nullable=False),
        sa.Column("grouping", sa.Text(), nullable=False),
        sa.Column("ward_1", sa.Integer(), nullable=True),
        sa.Column("ward_2", sa.Integer(), nullable=True),
        sa.Column("ward_3", sa.Integer(), nullable=True),
        sa.Column("total", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "measure IN ('checklist', 'ballots')", name="ck_election_turnout_measure"
        ),
        sa.ForeignKeyConstraint(
            ["sheet_id"], ["election_sheets.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sheet_id", "measure", "grouping", name="uq_turnout_row"),
    )
    op.create_table(
        "election_races",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sheet_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("ballot", sa.Text(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("office", sa.Text(), nullable=False),
        sa.Column("seats", sa.Integer(), nullable=True),
        sa.Column("term", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('office', 'question')", name="ck_election_races_kind"
        ),
        sa.ForeignKeyConstraint(
            ["sheet_id"], ["election_sheets.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sheet_id", "position", name="uq_race_position"),
    )
    op.create_table(
        "election_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("race_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("candidate", sa.Text(), nullable=False),
        sa.Column("party", sa.Text(), nullable=True),
        sa.Column("term", sa.Text(), nullable=True),
        sa.Column("is_write_in", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("ward_1", sa.Integer(), nullable=True),
        sa.Column("ward_2", sa.Integer(), nullable=True),
        sa.Column("ward_3", sa.Integer(), nullable=True),
        sa.Column("total", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["race_id"], ["election_races.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("race_id", "position", name="uq_result_position"),
    )


def downgrade() -> None:
    op.drop_table("election_results")
    op.drop_table("election_races")
    op.drop_table("election_turnout")
    op.drop_index("idx_election_sheets_election_id", table_name="election_sheets")
    op.drop_table("election_sheets")
    op.drop_table("elections")
    op.drop_table("population_estimates")
