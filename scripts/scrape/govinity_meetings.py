"""Scrape every Lebanon board's meetings and documents from Govinity's public portal API.

The API refuses script clients, so requests go through a Playwright browser context that
has loaded the portal first, as the CivicClerk scraper did. No login and no API key.

Each run reads the whole listing, then fetches the detail of each meeting whose documents
changed since its last fetch, newest first, until the request cap. A meeting is done only
in the commit that saves its documents, so the next run resumes where this one stopped.

    uv run python -m scripts.scrape.govinity_meetings --max-requests 600
"""

import argparse
import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from mongo.archive import RawArchive
from postgres.models.meeting import Meeting
from sqlalchemy.orm import Session

from scripts.models.meeting import BoardRecord, MeetingDocumentRecord, MeetingRecord
from scripts.scrape.polite_requests import PoliteRequests

PORTAL_URL = "https://public.govinity.com/portal/lebanonnh"
API_BASE = "https://api-public.govinity.com/governments/lebanonnh"
PAGE_SIZE = 100
DEFAULT_MAX_REQUESTS = 600

LISTING_SOURCE = "govinity_listing"
MEETING_SOURCE = "govinity_meeting"
DOCUMENT_SOURCE = "govinity_document"
SPIDER = "govinity_meetings"


class Handling(StrEnum):
    ARCHIVE = "archive"
    TEXT_ONLY = "text_only"
    LINK_ONLY = "link_only"


# Keyed by Govinity's own kind names, which task 1 confirms from the recorded fixtures.
# A kind missing here is link only, so a new kind is a decision, not a large download.
HANDLING: dict[str, Handling] = {
    "minutes": Handling.ARCHIVE,
    "agenda": Handling.ARCHIVE,
    "agenda_package": Handling.TEXT_ONLY,
    "attachment": Handling.TEXT_ONLY,
    "transcript": Handling.TEXT_ONLY,
    "recording": Handling.LINK_ONLY,
}


@dataclass(frozen=True)
class Listing:
    meetings: list[dict[str, Any]]
    total: int

    @property
    def complete(self) -> bool:
        return len(self.meetings) == self.total


@dataclass(frozen=True)
class DocumentText:
    pages: list[dict[str, Any]] | None
    page_count: int | None
    pages_without_text: int | None
    sha256: str
    size_bytes: int


@dataclass
class KindCounts:
    files: int = 0
    bytes_downloaded: int = 0
    bytes_archived: int = 0
    bytes_in_postgres: int = 0


@dataclass
class RunCounts:
    by_kind: dict[str, KindCounts] = field(default_factory=dict)
    pages_without_text_by_board: dict[str, int] = field(default_factory=dict)
    meetings_saved: int = 0
    meetings_left: int = 0


# --- pure parsing ---


def parse_listing_meeting(raw: Mapping[str, Any], now: datetime) -> MeetingRecord:
    raise NotImplementedError


def parse_boards(raw: Mapping[str, Any], now: datetime) -> list[BoardRecord]:
    raise NotImplementedError


def parse_document(raw: Mapping[str, Any], now: datetime) -> MeetingDocumentRecord:
    raise NotImplementedError


def handling_of(kind: str | None) -> Handling:
    raise NotImplementedError


def document_pages(path: Path, content_type: str | None) -> DocumentText:
    raise NotImplementedError


# --- network ---


async def fetch_listing(requests: PoliteRequests, archive: RawArchive) -> Listing:
    raise NotImplementedError


async def fetch_detail(
    requests: PoliteRequests, archive: RawArchive, govinity_meeting_id: str
) -> dict[str, Any]:
    raise NotImplementedError


async def fetch_document(
    requests: PoliteRequests,
    archive: RawArchive,
    raw_document: Mapping[str, Any],
    handling: Handling,
) -> DocumentText | None:
    raise NotImplementedError


# --- database ---


def save_listing(session: Session, listing: Listing, now: datetime) -> None:
    raise NotImplementedError


def mark_removed(session: Session, listed_ids: set[str], now: datetime) -> int:
    raise NotImplementedError


def queued_meetings(session: Session) -> list[Meeting]:
    raise NotImplementedError


def save_documents(
    session: Session,
    meeting: Meeting,
    documents: Sequence[MeetingDocumentRecord],
    now: datetime,
) -> None:
    raise NotImplementedError


async def scrape(
    session: Session, requests: PoliteRequests, archive: RawArchive, now: datetime
) -> RunCounts:
    raise NotImplementedError


def log_counts(counts: RunCounts) -> None:
    raise NotImplementedError


async def run(max_requests: int) -> int:
    raise NotImplementedError


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="govinity_meetings", description=__doc__)
    parser.add_argument(
        "--max-requests",
        type=int,
        default=DEFAULT_MAX_REQUESTS,
        help="the most requests this run may send to Govinity",
    )
    args = parser.parse_args(argv)
    return asyncio.run(run(args.max_requests))


if __name__ == "__main__":
    raise SystemExit(main())
