from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Ward 1, 2 and 3 as the sheet gives them. A blank cell is None.
WardCounts = tuple[int | None, int | None, int | None]
ElectionKind = Literal["city", "primary", "general", "presidential"]


class SheetParseError(ValueError):
    """A sheet whose title or layout the parser cannot read."""


class ParsedResult(BaseModel):
    candidate: str
    party: str | None = None
    term: str | None = None
    is_write_in: bool = False
    wards: WardCounts = (None, None, None)
    total: int | None = None


class ParsedRace(BaseModel):
    ballot: str | None = None
    kind: Literal["office", "question"] = "office"
    office: str
    seats: int | None = None
    term: str | None = None
    results: list[ParsedResult] = Field(default_factory=list)


class ParsedTurnout(BaseModel):
    measure: Literal["checklist", "ballots"]
    grouping: str
    wards: WardCounts = (None, None, None)
    total: int | None = None


class ParsedSheet(BaseModel):
    title: str
    election_date: date
    kind: ElectionKind
    status: Literal["preliminary", "final"] | None = None
    note: str | None = None
    turnout: list[ParsedTurnout] = Field(default_factory=list)
    races: list[ParsedRace] = Field(default_factory=list)


class SheetRecord(BaseModel):
    """A sheet as fetched: where it came from, and what it parsed to."""

    model_config = ConfigDict(str_strip_whitespace=True)

    source_url: str = Field(min_length=1)
    page_url: str = Field(min_length=1)
    label: str
    content_hash: str = Field(min_length=1)
    scraped_at: datetime
    parsed: ParsedSheet
