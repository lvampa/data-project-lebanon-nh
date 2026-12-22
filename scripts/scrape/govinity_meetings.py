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
import gzip
import hashlib
import json
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import logfire
from bootstrap import bootstrap
from mongo.archive import (
    MAX_COMPRESSED_BYTES,
    ArchivedResponse,
    RawArchive,
    archive_collection,
)
from mongo.client import get_db
from playwright.async_api import Error as PlaywrightError
from postgres import get_engine, open_session, utc_now
from postgres.lock import MEETINGS, advisory_lock
from postgres.models.meeting import Board, Meeting, MeetingBoard, MeetingDocument
from pypdf import PdfReader
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from scripts.models.meeting import BoardRecord, MeetingDocumentRecord, MeetingRecord
from scripts.scrape.polite_requests import (
    PoliteRequests,
    RequestCapReached,
    SourceRefused,
)

PORTAL_URL = "https://public.govinity.com/portal/lebanonnh"
API_BASE = "https://api-public.govinity.com/governments/lebanonnh"
SEARCH_URL = f"{API_BASE}/meetings/search"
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


# Keyed by Govinity's own document types, as recorded in the fixtures.
# A kind missing here is link only, so a new kind is a decision, not a large download.
# A recording is not a document: it is the meeting's `playbackUrl`, which is never fetched.
HANDLING: dict[str, Handling] = {
    "minutes": Handling.ARCHIVE,
    "agenda_outline": Handling.ARCHIVE,
    "agenda_package": Handling.TEXT_ONLY,
    "public_notice": Handling.TEXT_ONLY,
    "other": Handling.TEXT_ONLY,
    "transcript": Handling.TEXT_ONLY,
}

# The detail gives a file extension, not a content type.
CONTENT_TYPES = {"pdf": "application/pdf", "txt": "text/plain"}
TRANSCRIPT_KIND = "transcript"
SIGNED_URL_KEY = "signedUrl"
HASH_CHUNK_BYTES = 1024 * 1024
BROWSER_TIMEOUT_MS = 30_000
# A 29 MB agenda package can take longer than the browser default.
DOCUMENT_TIMEOUT_MS = 180_000


class FetchFailed(Exception):
    """A request or a document for one meeting failed, so the meeting stays queued."""


@dataclass(frozen=True)
class Listing:
    meetings: list[dict[str, Any]]
    total: int

    @property
    def complete(self) -> bool:
        # Paging by a date that is not unique can repeat one meeting and skip another,
        # so the count of distinct ids is what has to match.
        listed_ids = {str(raw["id"]) for raw in self.meetings}
        return len(listed_ids) == len(self.meetings) == self.total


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
    meetings_failed: int = 0
    listing_complete: bool = True
    refused: bool = False


# --- pure parsing ---


def parse_listing_meeting(raw: Mapping[str, Any], now: datetime) -> MeetingRecord:
    meeting_id = str(raw["id"])
    documents = raw.get("meetingEventDocuments") or []
    updated_times = [datetime.fromisoformat(d["updatedAt"]) for d in documents]
    chosen_place = raw.get("selectedLocation") or {}
    return MeetingRecord(
        govinity_meeting_id=meeting_id,
        portal_url=f"{PORTAL_URL}/meetings/{meeting_id}",
        source=dict(raw),
        scraped_at=now,
        board_ids=[str(body["id"]) for body in raw.get("meetingBodies") or []],
        title=raw.get("title"),
        starts_at=datetime.fromisoformat(raw["date"]) if raw.get("date") else None,
        # Most meetings have no typed location, only a place picked from the city's list.
        location=raw.get("location") or chosen_place.get("name"),
        status=raw.get("status"),
        has_recording=bool(raw.get("hasMediaArchive")),
        has_transcript=any(d.get("type") == TRANSCRIPT_KIND for d in documents),
        documents_updated_at=max(updated_times, default=None),
    )


def parse_boards(raw: Mapping[str, Any], now: datetime) -> list[BoardRecord]:
    return [
        BoardRecord(
            govinity_board_id=str(body["id"]), name=body["name"], scraped_at=now
        )
        for body in raw.get("meetingBodies") or []
    ]


def parse_document(raw: Mapping[str, Any], now: datetime) -> MeetingDocumentRecord:
    updated_at = raw.get("updatedAt")
    return MeetingDocumentRecord(
        govinity_document_id=str(raw["id"]),
        source={key: value for key, value in raw.items() if key != SIGNED_URL_KEY},
        scraped_at=now,
        kind=raw.get("type"),
        file_name=raw.get("name"),
        content_type=CONTENT_TYPES.get(raw.get("extension") or ""),
        govinity_updated_at=datetime.fromisoformat(updated_at) if updated_at else None,
    )


def handling_of(kind: str | None) -> Handling:
    return HANDLING.get(kind or "", Handling.LINK_ONLY)


def document_pages(path: Path, content_type: str | None) -> DocumentText:
    sha256, size_bytes = hash_file(path)
    pages: list[dict[str, Any]] | None = None
    if content_type == "application/pdf":
        pages = pdf_pages(path)
    elif content_type == "text/plain":
        pages = [{"page": 1, "text": path.read_text(errors="replace")}]
    return DocumentText(
        pages=pages,
        page_count=len(pages) if pages is not None else None,
        pages_without_text=(
            sum(1 for page in pages if not page["text"].strip())
            if pages is not None
            else None
        ),
        sha256=sha256,
        size_bytes=size_bytes,
    )


def hash_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as file:
        while chunk := file.read(HASH_CHUNK_BYTES):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def pdf_pages(path: Path) -> list[dict[str, Any]] | None:
    # Whatever is wrong with the file, it is stored with no pages and never repaired.
    try:
        reader = PdfReader(path)
        return [
            {"page": number, "text": page.extract_text() or ""}
            for number, page in enumerate(reader.pages, start=1)
        ]
    except Exception as error:
        logfire.warning("pdf unreadable: {error}", error=repr(error))
        return None


# --- network ---


def archive_json(
    archive: RawArchive, source: str, key: str, url: str, payload: Any
) -> None:
    archive.add(
        source,
        key,
        ArchivedResponse(
            url=url,
            status=200,
            content_type="application/json",
            body=json.dumps(payload).encode(),
            fetched_at=datetime.now(UTC),
            spider=SPIDER,
        ),
    )


async def fetch_listing(requests: PoliteRequests, archive: RawArchive) -> Listing:
    meetings: list[dict[str, Any]] = []
    while True:
        offset = len(meetings)
        body = {
            "limit": PAGE_SIZE,
            "offset": offset,
            "orderBy": "date",
            "orderDirection": "desc",
        }
        response = await requests.post(SEARCH_URL, body)
        if response.status != 200:
            raise FetchFailed(f"listing answered {response.status}")
        payload = await response.json()
        archive_json(archive, LISTING_SOURCE, f"offset={offset}", SEARCH_URL, payload)
        records = payload["records"]
        meetings += records
        if len(records) < PAGE_SIZE or len(meetings) >= payload["count"]:
            return Listing(meetings=meetings, total=payload["count"])


async def fetch_detail(
    requests: PoliteRequests, archive: RawArchive, govinity_meeting_id: str
) -> dict[str, Any]:
    url = f"{API_BASE}/meetings/{govinity_meeting_id}"
    response = await requests.get(url)
    if response.status != 200:
        raise FetchFailed(f"meeting {govinity_meeting_id} answered {response.status}")
    payload = await response.json()
    archive_json(archive, MEETING_SOURCE, govinity_meeting_id, url, payload)
    return payload


def archive_document(
    archive: RawArchive, document_id: str, content_type: str | None, body: bytes
) -> None:
    # The archive stores a version with no body over this size, which is no archive.
    if (
        len(body) > MAX_COMPRESSED_BYTES
        and len(gzip.compress(body)) > MAX_COMPRESSED_BYTES
    ):
        raise FetchFailed(f"document {document_id} is too large to archive")
    stored = archive.add(
        DOCUMENT_SOURCE,
        document_id,
        ArchivedResponse(
            # The signed URL expires, so the key is the document id and not the URL.
            url=f"{API_BASE}/documents/{document_id}",
            status=200,
            content_type=content_type,
            body=body,
            fetched_at=datetime.now(UTC),
            spider=SPIDER,
        ),
    )
    # The archive never raises. With a batch size of 1 it reports whether it wrote.
    if stored is not True:
        raise FetchFailed(f"document {document_id} was not archived")


async def fetch_document(
    requests: PoliteRequests,
    archive: RawArchive,
    raw_document: Mapping[str, Any],
    handling: Handling,
) -> DocumentText | None:
    if handling is Handling.LINK_ONLY:
        return None
    document_id = str(raw_document["id"])
    signed_url = raw_document.get(SIGNED_URL_KEY)
    if not signed_url:
        # Documents that are not public come with no download link.
        raise FetchFailed(
            f"document {document_id} has no download link,"
            f" security level {raw_document.get('securityLevel')}"
        )
    response = await requests.get(signed_url, timeout_ms=DOCUMENT_TIMEOUT_MS)
    if response.status != 200:
        raise FetchFailed(f"document {document_id} answered {response.status}")
    body = await response.body()
    content_type = CONTENT_TYPES.get(raw_document.get("extension") or "")
    archived = handling is Handling.ARCHIVE
    if archived:
        archive_document(archive, document_id, content_type, body)
    # The file exists only while it is read, and goes even when the read fails.
    with tempfile.NamedTemporaryFile() as file:
        file.write(body)
        file.flush()
        with logfire.span("read document", document_id=document_id):
            return document_pages(Path(file.name), content_type)


# --- database ---


def save_listing(session: Session, listing: Listing, now: datetime) -> None:
    for raw in listing.meetings:
        meeting_id = upsert_meeting(session, parse_listing_meeting(raw, now))
        board_ids = [upsert_board(session, b) for b in parse_boards(raw, now)]
        session.execute(
            delete(MeetingBoard).where(
                MeetingBoard.meeting_id == meeting_id,
                MeetingBoard.board_id.not_in(board_ids),
            )
        )
        if board_ids:
            session.execute(
                pg_insert(MeetingBoard)
                .values([{"meeting_id": meeting_id, "board_id": b} for b in board_ids])
                .on_conflict_do_nothing()
            )


def upsert_meeting(session: Session, meeting: MeetingRecord) -> int:
    values = meeting.model_dump(exclude={"board_ids"})
    # A meeting that is listed is not removed, whatever an earlier run decided.
    update = {k: v for k, v in values.items() if k != "govinity_meeting_id"}
    update["removed_at"] = None
    return session.execute(
        pg_insert(Meeting)
        .values(**values)
        .on_conflict_do_update(index_elements=["govinity_meeting_id"], set_=update)
        .returning(Meeting.id)
    ).scalar_one()


def upsert_board(session: Session, board: BoardRecord) -> int:
    return session.execute(
        pg_insert(Board)
        .values(**board.model_dump())
        .on_conflict_do_update(
            index_elements=["govinity_board_id"],
            set_={"name": board.name, "scraped_at": board.scraped_at},
        )
        .returning(Board.id)
    ).scalar_one()


def mark_removed(session: Session, listed_ids: set[str], now: datetime) -> int:
    missing = session.scalars(
        select(Meeting).where(
            Meeting.govinity_meeting_id.not_in(listed_ids),
            Meeting.removed_at.is_(None),
        )
    ).all()
    for meeting in missing:
        meeting.removed_at = now
    return len(missing)


def queued_meetings(session: Session) -> list[Meeting]:
    return list(
        session.scalars(
            select(Meeting)
            .where(
                Meeting.removed_at.is_(None),
                Meeting.details_fetched_for.is_distinct_from(
                    Meeting.documents_updated_at
                ),
            )
            .order_by(Meeting.starts_at.desc().nulls_last(), Meeting.id.desc())
        )
    )


def saved_update_times(
    session: Session, meeting: Meeting
) -> dict[str, datetime | None]:
    rows = session.execute(
        select(
            MeetingDocument.govinity_document_id, MeetingDocument.govinity_updated_at
        ).where(MeetingDocument.meeting_id == meeting.id)
    )
    return dict(rows.tuples().all())


def save_documents(
    session: Session,
    meeting: Meeting,
    documents: Sequence[MeetingDocumentRecord],
    detail_document_ids: set[str],
    now: datetime,
) -> None:
    for document in documents:
        values = document.model_dump() | {"meeting_id": meeting.id}
        changes = {k: v for k, v in values.items() if k != "govinity_document_id"}
        session.execute(
            pg_insert(MeetingDocument)
            .values(**values)
            .on_conflict_do_update(
                index_elements=["govinity_document_id"], set_=changes
            )
        )
    this_meetings = MeetingDocument.meeting_id == meeting.id
    listed = MeetingDocument.govinity_document_id.in_(detail_document_ids)
    session.execute(
        update(MeetingDocument)
        .where(this_meetings, listed, MeetingDocument.removed_at.is_not(None))
        .values(removed_at=None)
    )
    session.execute(
        update(MeetingDocument)
        .where(this_meetings, ~listed, MeetingDocument.removed_at.is_(None))
        .values(removed_at=now)
    )
    meeting.details_fetched_for = meeting.documents_updated_at
    meeting.details_fetched_at = now


# --- the run ---


async def scrape(
    session: Session, requests: PoliteRequests, archive: RawArchive, now: datetime
) -> RunCounts:
    counts = RunCounts()
    try:
        await scrape_listing(session, requests, archive, now, counts)
        queue = queued_meetings(session)
        counts.meetings_left = len(queue)
        for meeting in queue:
            await scrape_meeting(session, requests, archive, meeting, now, counts)
    except RequestCapReached:
        session.rollback()
        logfire.info(
            "request cap reached after {sent} requests", sent=requests.requests_sent
        )
    except SourceRefused as refusal:
        session.rollback()
        counts.refused = True
        logfire.error("govinity refused: {error}", error=str(refusal))
    return counts


async def scrape_listing(
    session: Session,
    requests: PoliteRequests,
    archive: RawArchive,
    now: datetime,
    counts: RunCounts,
) -> None:
    # Stays False if the cap or a refusal cuts the listing short.
    counts.listing_complete = False
    listing = await fetch_listing(requests, archive)
    with logfire.span("save listing", meetings=len(listing.meetings)):
        save_listing(session, listing, now)
        if listing.complete:
            listed_ids = {str(raw["id"]) for raw in listing.meetings}
            removed = mark_removed(session, listed_ids, now)
            logfire.info("meetings no longer listed: {removed}", removed=removed)
        else:
            logfire.error(
                "listing read {read} meetings but reports {total}",
                read=len(listing.meetings),
                total=listing.total,
            )
        session.commit()
        counts.listing_complete = listing.complete


async def scrape_meeting(
    session: Session,
    requests: PoliteRequests,
    archive: RawArchive,
    meeting: Meeting,
    now: datetime,
    counts: RunCounts,
) -> None:
    try:
        detail = await fetch_detail(requests, archive, meeting.govinity_meeting_id)
        saved_times = saved_update_times(session, meeting)
        raw_documents = detail.get("meetingEventDocuments") or []
        records = []
        for raw in raw_documents:
            record = parse_document(raw, now)
            saved_time = saved_times.get(record.govinity_document_id)
            if saved_time is not None and saved_time == record.govinity_updated_at:
                continue
            record = await read_document(archive, requests, raw, record, counts)
            count_pages_without_text(detail, record, counts)
            records.append(record)
        with logfire.span("save meeting", meeting_id=meeting.govinity_meeting_id):
            detail_ids = {str(raw["id"]) for raw in raw_documents}
            save_documents(session, meeting, records, detail_ids, now)
            session.commit()
    except (FetchFailed, PlaywrightError, ValueError) as failure:
        # The meeting stays queued, so the next run tries it again. Playwright's errors
        # include its timeouts, and a bad date or document is a ValueError.
        session.rollback()
        counts.meetings_failed += 1
        logfire.warning(
            "meeting {meeting_id} skipped: {error}",
            meeting_id=meeting.govinity_meeting_id,
            error=repr(failure),
        )
        return
    counts.meetings_saved += 1
    counts.meetings_left -= 1


async def read_document(
    archive: RawArchive,
    requests: PoliteRequests,
    raw: Mapping[str, Any],
    record: MeetingDocumentRecord,
    counts: RunCounts,
) -> MeetingDocumentRecord:
    handling = handling_of(record.kind)
    if handling is Handling.LINK_ONLY:
        logfire.info("document kind not downloaded: {kind}", kind=record.kind)
        return record
    text = await fetch_document(requests, archive, raw, handling)
    if text is None:
        return record
    kind_counts = counts.by_kind.setdefault(record.kind or "", KindCounts())
    kind_counts.files += 1
    kind_counts.bytes_downloaded += text.size_bytes
    if handling is Handling.ARCHIVE:
        kind_counts.bytes_archived += text.size_bytes
    if text.pages is not None:
        kind_counts.bytes_in_postgres += sum(len(p["text"]) for p in text.pages)
    return record.model_copy(
        update={
            "pages": text.pages,
            "page_count": text.page_count,
            "pages_without_text": text.pages_without_text,
            "sha256": text.sha256,
            "size_bytes": text.size_bytes,
            "archived": handling is Handling.ARCHIVE,
        }
    )


def count_pages_without_text(
    detail: Mapping[str, Any], document: MeetingDocumentRecord, counts: RunCounts
) -> None:
    if not document.pages_without_text:
        return
    for body in detail.get("meetingBodies") or []:
        board = body["name"]
        total = counts.pages_without_text_by_board.get(board, 0)
        counts.pages_without_text_by_board[board] = total + document.pages_without_text


def log_counts(counts: RunCounts) -> None:
    for kind, kind_counts in counts.by_kind.items():
        logfire.info(
            "{kind}: {files} files, {downloaded} bytes downloaded, {archived} in mongo,"
            " {postgres} in postgres, {average} average",
            kind=kind,
            files=kind_counts.files,
            downloaded=kind_counts.bytes_downloaded,
            archived=kind_counts.bytes_archived,
            postgres=kind_counts.bytes_in_postgres,
            average=kind_counts.bytes_downloaded // kind_counts.files,
        )
    for board, pages in sorted(counts.pages_without_text_by_board.items()):
        logfire.info(
            "{board}: {pages} pages with no text layer", board=board, pages=pages
        )
    logfire.info(
        "meetings: {saved} saved, {left} left, {failed} failed",
        saved=counts.meetings_saved,
        left=counts.meetings_left,
        failed=counts.meetings_failed,
    )


async def run(max_requests: int) -> int:
    bootstrap("govinity-meetings")
    with advisory_lock(get_engine(), MEETINGS) as acquired:
        if not acquired:
            print("Another govinity_meetings run is in progress.", file=sys.stderr)
            return 1
        counts = await run_in_browser(max_requests)
    log_counts(counts)
    if counts.refused:
        print("Govinity refused a request; stopped.", file=sys.stderr)
    return 0 if counts.listing_complete and not counts.refused else 1


async def run_in_browser(max_requests: int) -> RunCounts:
    from playwright.async_api import async_playwright

    archive = RawArchive(archive_collection(get_db()), batch_size=1)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            context = await browser.new_context()
            page = await context.new_page()
            # The API refuses script clients until the portal has set its cookies.
            await page.goto(
                PORTAL_URL, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT_MS
            )
            requests = PoliteRequests(context.request, max_requests)
            with open_session() as session:
                try:
                    return await scrape(session, requests, archive, utc_now())
                finally:
                    archive.flush()
        finally:
            await browser.close()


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
