from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from postgres.base import Base


class BallotDocument(Base):
    """One sample ballot PDF from the city's site, with the text of each page."""

    __tablename__ = "ballot_documents"
    __table_args__ = (
        CheckConstraint(
            "body IN ('city', 'school', 'state')", name="ck_ballot_documents_body"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    election_year: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    # One string per page. A page with no text layer is an empty string.
    pages: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class BallotQuestion(Base):
    """A question read from a sample ballot. The title and summary are AI-written."""

    __tablename__ = "ballot_questions"
    __table_args__ = (
        UniqueConstraint("document_id", "ordinal", name="uq_ballot_question_ordinal"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("ballot_documents.id", ondelete="CASCADE"), nullable=False
    )
    # Order among the document's questions, from 1.
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    # The article or question number as printed, when it has one.
    number: Mapped[int | None] = mapped_column(Integer)
    # The ballot's wording, a substring of the page text.
    text: Mapped[str] = mapped_column(Text, nullable=False)
    page: Mapped[int | None] = mapped_column(Integer)
    ai_title: Mapped[str] = mapped_column(Text, nullable=False)
    ai_summary: Mapped[str] = mapped_column(Text, nullable=False)
    threshold: Mapped[float | None] = mapped_column(Float)
    effective: Mapped[str | None] = mapped_column(Text)
    cost_amount: Mapped[int | None] = mapped_column(Integer)
    cost_funding: Mapped[str | None] = mapped_column(Text)
    cost_from_taxes: Mapped[bool | None] = mapped_column()
    recommendations: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    # Where the answer came from: the hash of the text it read, and the call that made it.
    text_hash: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_version: Mapped[str] = mapped_column(Text, nullable=False)
    ai_backend: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    ai_call_id: Mapped[str | None] = mapped_column(Text)
    extracted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class CouncilRosterMember(Base):
    """A councilor as the city's council page lists them on one scrape."""

    __tablename__ = "council_roster"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    # "Mayor", "Assistant Mayor" or "Councilor".
    role: Mapped[str] = mapped_column(Text, nullable=False)
    # "Ward 1", "Ward 2", "Ward 3" or "At-large".
    seat: Mapped[str] = mapped_column(Text, nullable=False)
    # YYYY-MM, from "Term Expires: 3/27".
    term_ends: Mapped[str] = mapped_column(Text, nullable=False)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
