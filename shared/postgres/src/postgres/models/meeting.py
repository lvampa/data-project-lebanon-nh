from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from postgres.base import Base


class Board(Base):
    __tablename__ = "boards"

    id: Mapped[int] = mapped_column(primary_key=True)
    govinity_board_id: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class Meeting(Base):
    __tablename__ = "meetings"
    __table_args__ = (
        Index("idx_meetings_starts_at", "starts_at"),
        # The queue: meetings whose documents changed since their detail was fetched.
        Index("idx_meetings_documents_updated_at", "documents_updated_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    govinity_meeting_id: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    location: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(Text)
    portal_url: Mapped[str] = mapped_column(Text, nullable=False)
    has_recording: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    has_transcript: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    source: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    documents_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    details_fetched_for: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    details_fetched_at: Mapped[datetime | None] = mapped_column(DateTime)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class MeetingBoard(Base):
    __tablename__ = "meeting_boards"

    meeting_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True
    )
    board_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("boards.id"), primary_key=True, index=True
    )


class MeetingDocument(Base):
    __tablename__ = "meeting_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    govinity_document_id: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    meeting_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("meetings.id"), nullable=False, index=True
    )
    kind: Mapped[str | None] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(Text)
    content_type: Mapped[str | None] = mapped_column(Text)
    govinity_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    # The detail's entry for the document, without its signed download URL.
    source: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # [{"page": 1, "text": "..."}], with "" for a page that has no text layer.
    pages: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    page_count: Mapped[int | None] = mapped_column(Integer)
    pages_without_text: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    archived: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    # Set when Govinity's detail no longer lists the document, cleared if it returns.
    removed_at: Mapped[datetime | None] = mapped_column(DateTime)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class MeetingTextCheck(Base):
    """Whether a clerk-typed meeting title or location names a private person.

    The public view publishes a title or a location only when a check says it does not, so
    a value nobody has checked yet stays off the site.
    """

    __tablename__ = "meeting_text_checks"
    __table_args__ = (
        CheckConstraint(
            "source IN ('ai', 'human')", name="ck_meeting_text_checks_source"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    raw_text: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    names_person: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    ai_call_id: Mapped[str | None] = mapped_column(Text)
    # A value the model could not answer is kept hidden (names_person true) and counted here,
    # so the job stops asking after a few tries.
    failed_attempts: Mapped[int] = mapped_column(
        Integer, server_default="0", nullable=False
    )
    checked_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
