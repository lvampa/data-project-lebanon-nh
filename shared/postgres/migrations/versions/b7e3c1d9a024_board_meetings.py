"""board meetings from Govinity

boards, meetings, meeting_boards and meeting_documents hold every board's meetings and
documents, keyed on Govinity ids. meeting_text_checks records whether a clerk-typed title
or location names a private person. The planning tables stay until the CivicClerk job is
retired.

`public_meetings` and `public_meeting_documents` are what the export reads. A title or a
location publishes only when a check says it names no one, so an unchecked value stays off
the site. No view has a column for document text, a file name or a transcript.

Revision ID: b7e3c1d9a024
Revises: n4o5p6q7r8s9
Create Date: 2026-12-22 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b7e3c1d9a024"
down_revision: str | Sequence[str] | None = "n4o5p6q7r8s9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PUBLIC_MEETINGS = """
CREATE VIEW public_meetings AS
SELECT
    m.id,
    m.govinity_meeting_id,
    CASE WHEN title_check.names_person = false THEN m.title END AS title,
    (m.starts_at AT TIME ZONE 'America/New_York') AS starts_at,
    CASE WHEN location_check.names_person = false THEN m.location END AS location,
    m.status,
    m.portal_url,
    m.has_recording,
    m.has_transcript,
    ARRAY(
        SELECT b.name
        FROM meeting_boards mb
        JOIN boards b ON b.id = mb.board_id
        WHERE mb.meeting_id = m.id
        ORDER BY b.name
    ) AS boards,
    -- Document types the listing names, which are known before the detail is fetched.
    ARRAY(
        SELECT DISTINCT d ->> 'type'
        FROM jsonb_array_elements(
            CASE WHEN jsonb_typeof(m.source -> 'meetingEventDocuments') = 'array'
                 THEN m.source -> 'meetingEventDocuments' ELSE '[]'::jsonb END
        ) AS d
        WHERE d ->> 'type' IS NOT NULL
        ORDER BY 1
    ) AS listing_document_kinds
FROM meetings m
LEFT JOIN meeting_text_checks title_check ON title_check.raw_text = m.title
LEFT JOIN meeting_text_checks location_check ON location_check.raw_text = m.location
WHERE m.removed_at IS NULL
"""

_PUBLIC_MEETING_DOCUMENTS = """
CREATE VIEW public_meeting_documents AS
SELECT d.meeting_id, d.kind, d.govinity_updated_at
FROM meeting_documents d
JOIN meetings m ON m.id = d.meeting_id
WHERE m.removed_at IS NULL AND d.removed_at IS NULL
"""


def upgrade() -> None:
    op.create_table(
        "boards",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("govinity_board_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("scraped_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("govinity_board_id"),
    )
    op.create_table(
        "meetings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("govinity_meeting_id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("portal_url", sa.Text(), nullable=False),
        sa.Column(
            "has_recording", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column(
            "has_transcript", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column("source", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("documents_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("details_fetched_for", sa.DateTime(timezone=True), nullable=True),
        sa.Column("details_fetched_at", sa.DateTime(), nullable=True),
        sa.Column("removed_at", sa.DateTime(), nullable=True),
        sa.Column("scraped_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("govinity_meeting_id"),
    )
    op.create_index("idx_meetings_starts_at", "meetings", ["starts_at"])
    op.create_index(
        "idx_meetings_documents_updated_at", "meetings", ["documents_updated_at"]
    )
    op.create_table(
        "meeting_boards",
        sa.Column("meeting_id", sa.Integer(), nullable=False),
        sa.Column("board_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["meeting_id"], ["meetings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["board_id"], ["boards.id"]),
        sa.PrimaryKeyConstraint("meeting_id", "board_id"),
    )
    op.create_index(op.f("ix_meeting_boards_board_id"), "meeting_boards", ["board_id"])
    op.create_table(
        "meeting_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("govinity_document_id", sa.Text(), nullable=False),
        sa.Column("meeting_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=True),
        sa.Column("file_name", sa.Text(), nullable=True),
        sa.Column("content_type", sa.Text(), nullable=True),
        sa.Column("govinity_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("pages", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("pages_without_text", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.Text(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("archived", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("removed_at", sa.DateTime(), nullable=True),
        sa.Column("scraped_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["meeting_id"], ["meetings.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("govinity_document_id"),
    )
    op.create_index(
        op.f("ix_meeting_documents_meeting_id"), "meeting_documents", ["meeting_id"]
    )
    op.create_table(
        "meeting_text_checks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("names_person", sa.Boolean(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("ai_call_id", sa.Text(), nullable=True),
        sa.Column("failed_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "source IN ('ai', 'human')", name="ck_meeting_text_checks_source"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("raw_text"),
    )
    op.execute(_PUBLIC_MEETINGS)
    op.execute(_PUBLIC_MEETING_DOCUMENTS)


def downgrade() -> None:
    op.execute("DROP VIEW public_meeting_documents")
    op.execute("DROP VIEW public_meetings")
    op.drop_table("meeting_text_checks")
    op.drop_index(
        op.f("ix_meeting_documents_meeting_id"), table_name="meeting_documents"
    )
    op.drop_table("meeting_documents")
    op.drop_index(op.f("ix_meeting_boards_board_id"), table_name="meeting_boards")
    op.drop_table("meeting_boards")
    op.drop_index("idx_meetings_documents_updated_at", table_name="meetings")
    op.drop_index("idx_meetings_starts_at", table_name="meetings")
    op.drop_table("meetings")
    op.drop_table("boards")
