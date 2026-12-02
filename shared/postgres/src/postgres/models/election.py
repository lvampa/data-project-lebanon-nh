from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from postgres.base import Base


class Election(Base):
    __tablename__ = "elections"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('city', 'primary', 'general', 'presidential')",
            name="ck_elections_kind",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    election_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)


class ElectionSheet(Base):
    """One published Google Sheet. A day can have several, such as municipal and school."""

    __tablename__ = "election_sheets"
    __table_args__ = (
        CheckConstraint(
            "status IN ('preliminary', 'final')", name="ck_election_sheets_status"
        ),
        Index("idx_election_sheets_election_id", "election_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    election_id: Mapped[int] = mapped_column(
        ForeignKey("elections.id", ondelete="CASCADE"), nullable=False
    )
    source_url: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    page_url: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str | None] = mapped_column(Text)
    # Footnotes the clerk added, such as "Revised after Recount".
    note: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class ElectionTurnout(Base):
    """Names on the checklist or ballots cast, for one group of voters, as the sheet gives them."""

    __tablename__ = "election_turnout"
    __table_args__ = (
        UniqueConstraint("sheet_id", "measure", "grouping", name="uq_turnout_row"),
        CheckConstraint(
            "measure IN ('checklist', 'ballots')", name="ck_election_turnout_measure"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sheet_id: Mapped[int] = mapped_column(
        ForeignKey("election_sheets.id", ondelete="CASCADE"), nullable=False
    )
    measure: Mapped[str] = mapped_column(Text, nullable=False)
    # "total", or a party the sheet breaks the count out by.
    grouping: Mapped[str] = mapped_column(Text, nullable=False)
    ward_1: Mapped[int | None] = mapped_column(Integer)
    ward_2: Mapped[int | None] = mapped_column(Integer)
    ward_3: Mapped[int | None] = mapped_column(Integer)
    # The sheet's own total column. NULL when the sheet has none.
    total: Mapped[int | None] = mapped_column(Integer)


class ElectionRace(Base):
    __tablename__ = "election_races"
    __table_args__ = (
        UniqueConstraint("sheet_id", "position", name="uq_race_position"),
        CheckConstraint(
            "kind IN ('office', 'question')", name="ck_election_races_kind"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sheet_id: Mapped[int] = mapped_column(
        ForeignKey("election_sheets.id", ondelete="CASCADE"), nullable=False
    )
    # Order on the sheet, for the whole sheet.
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # The ballot a side-by-side primary sheet puts the race on, such as "Democratic".
    ballot: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    office: Mapped[str] = mapped_column(Text, nullable=False)
    seats: Mapped[int | None] = mapped_column(Integer)
    term: Mapped[str | None] = mapped_column(Text)


class ElectionResult(Base):
    __tablename__ = "election_results"
    __table_args__ = (
        UniqueConstraint("race_id", "position", name="uq_result_position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    race_id: Mapped[int] = mapped_column(
        ForeignKey("election_races.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # The cell as printed. A question's candidates are "Yes" and "No".
    candidate: Mapped[str] = mapped_column(Text, nullable=False)
    party: Mapped[str | None] = mapped_column(Text)
    term: Mapped[str | None] = mapped_column(Text)
    is_write_in: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    ward_1: Mapped[int | None] = mapped_column(Integer)
    ward_2: Mapped[int | None] = mapped_column(Integer)
    ward_3: Mapped[int | None] = mapped_column(Integer)
    total: Mapped[int | None] = mapped_column(Integer)
