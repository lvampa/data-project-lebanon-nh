"""add sample ballots and the questions read from them

Revision ID: f5c1a8d3e729
Revises: e4b9c2d7a815
Create Date: 2026-12-07

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f5c1a8d3e729"
down_revision = "e4b9c2d7a815"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ballot_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("election_year", sa.Integer(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("pages", postgresql.JSONB(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("scraped_at", sa.DateTime(), nullable=False),
        sa.Column("read_hash", sa.Text()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_url"),
        sa.CheckConstraint(
            "body IN ('city', 'school', 'state')", name="ck_ballot_documents_body"
        ),
    )
    op.create_table(
        "ballot_questions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer()),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("page", sa.Integer()),
        sa.Column("ai_title", sa.Text(), nullable=False),
        sa.Column("ai_summary", sa.Text(), nullable=False),
        sa.Column("threshold", sa.Float()),
        sa.Column("effective", sa.Text()),
        sa.Column("cost_amount", sa.Integer()),
        sa.Column("cost_funding", sa.Text()),
        sa.Column("cost_from_taxes", sa.Boolean()),
        sa.Column("recommendations", postgresql.JSONB()),
        sa.Column("text_hash", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.Text(), nullable=False),
        sa.Column("ai_backend", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("ai_call_id", sa.Text()),
        sa.Column("extracted_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"], ["ballot_documents.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_id", "ordinal", name="uq_ballot_question_ordinal"
        ),
    )


def downgrade() -> None:
    op.drop_table("ballot_questions")
    op.drop_table("ballot_documents")
