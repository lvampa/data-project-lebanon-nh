import asyncio
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from postgres.models.meeting import Board, Meeting, MeetingBoard, MeetingDocument
from sqlalchemy import func, select

from scripts.models.meeting import MeetingDocumentRecord
from scripts.scrape.govinity_meetings import (
    DOCUMENT_SOURCE,
    LISTING_SOURCE,
    MEETING_SOURCE,
    PORTAL_URL,
    Handling,
    Listing,
    document_pages,
    handling_of,
    mark_removed,
    parse_boards,
    parse_document,
    parse_listing_meeting,
    queued_meetings,
    save_documents,
    save_listing,
    scrape,
)
from scripts.scrape.polite_requests import RequestCapReached
from scripts.tests.test_sample_ballots import pdf

FIXTURES = Path(__file__).parent / "fixtures" / "govinity"
NOW = datetime(2026, 12, 22, 5, 30)


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


LISTING = fixture("listing_page.json")
DETAIL = fixture("meeting_detail.json")
HELD = LISTING["items"][1]


# --- pure parsing ---


def test_a_listed_meeting_keeps_its_fields_and_links_to_the_portal():
    meeting = parse_listing_meeting(HELD, NOW)

    assert meeting.govinity_meeting_id == "meeting-1"
    assert meeting.starts_at == datetime(2026, 12, 14, 23, 30, tzinfo=UTC)
    assert meeting.board_ids == ["board-1", "board-9"]
    assert meeting.has_recording and meeting.has_transcript
    assert meeting.portal_url.startswith(PORTAL_URL)
    assert meeting.source == HELD


def test_a_listed_meeting_records_its_newest_document_update():
    meeting = parse_listing_meeting(HELD, NOW)

    assert meeting.documents_updated_at == datetime(2026, 12, 18, 15, 0, tzinfo=UTC)


def test_every_board_on_a_meeting_is_kept_even_one_not_listed_as_current():
    boards = parse_boards(HELD, NOW)

    assert [(b.govinity_board_id, b.name) for b in boards] == [
        ("board-1", "Planning Board"),
        ("board-9", "Example Disbanded Committee"),
    ]


def test_a_document_keeps_its_fields_but_not_its_signed_url():
    document = parse_document(DETAIL["documents"][0], NOW)

    assert document.govinity_document_id == "doc-1"
    assert document.kind == "minutes"
    assert document.file_name == "Minutes.pdf"
    assert "url" not in document.source
    assert "signature" not in json.dumps(document.source)


@pytest.mark.parametrize(
    ("kind", "handling"),
    [
        ("minutes", Handling.ARCHIVE),
        ("agenda", Handling.ARCHIVE),
        ("agenda_package", Handling.TEXT_ONLY),
        ("transcript", Handling.TEXT_ONLY),
        ("recording", Handling.LINK_ONLY),
        ("a kind nobody has seen", Handling.LINK_ONLY),
        (None, Handling.LINK_ONLY),
    ],
)
def test_each_kind_has_one_handling(kind: str | None, handling: Handling):
    assert handling_of(kind) is handling


def test_a_pdf_keeps_each_page_and_counts_the_ones_with_no_text(tmp_path: Path):
    path = tmp_path / "doc.pdf"
    path.write_bytes(pdf("Call to order", "", "Adjourned"))

    text = document_pages(path, "application/pdf")

    assert text.page_count == 3
    assert text.pages_without_text == 1
    assert text.pages is not None
    assert [page["page"] for page in text.pages] == [1, 2, 3]
    assert text.pages[1]["text"] == ""
    assert text.size_bytes == path.stat().st_size
    assert len(text.sha256) == 64


def test_a_transcript_is_one_page(tmp_path: Path):
    path = tmp_path / "transcript.txt"
    path.write_text("Speaker 1: placeholder words.")

    text = document_pages(path, "text/plain")

    assert text.pages == [{"page": 1, "text": "Speaker 1: placeholder words."}]
    assert text.page_count == 1


@pytest.mark.parametrize("body", [b"<html>not a pdf</html>", b"%PDF-1.4 broken"])
def test_a_file_that_is_not_a_readable_pdf_has_no_pages(tmp_path: Path, body: bytes):
    path = tmp_path / "doc.pdf"
    path.write_bytes(body)

    text = document_pages(path, "application/pdf")

    assert text.pages is None
    assert text.size_bytes == len(body)


# --- database ---


def listing() -> Listing:
    return Listing(meetings=LISTING["items"], total=LISTING["total"])


def test_saving_a_listing_twice_keeps_one_row_per_meeting_and_board(db_session):
    save_listing(db_session, listing(), NOW)
    save_listing(db_session, listing(), NOW)

    assert db_session.scalar(select(func.count()).select_from(Meeting)) == 2
    assert db_session.scalar(select(func.count()).select_from(Board)) == 2
    assert db_session.scalar(select(func.count()).select_from(MeetingBoard)) == 3


def test_a_meeting_missing_from_a_complete_listing_is_flagged_and_kept(db_session):
    save_listing(db_session, listing(), NOW)

    flagged = mark_removed(db_session, {"meeting-2"}, NOW)

    assert flagged == 1
    removed = db_session.scalar(
        select(Meeting).where(Meeting.govinity_meeting_id == "meeting-1")
    )
    assert removed is not None and removed.removed_at == NOW


def test_a_removed_meeting_that_is_listed_again_is_no_longer_flagged(db_session):
    save_listing(db_session, listing(), NOW)
    mark_removed(db_session, {"meeting-2"}, NOW)

    save_listing(db_session, listing(), NOW)

    assert (
        db_session.scalar(
            select(func.count())
            .select_from(Meeting)
            .where(Meeting.removed_at.isnot(None))
        )
        == 0
    )


def test_the_queue_is_meetings_with_changed_documents_newest_first(db_session):
    save_listing(db_session, listing(), NOW)

    assert [m.govinity_meeting_id for m in queued_meetings(db_session)] == [
        "meeting-2",
        "meeting-1",
    ]


def test_saving_a_meetings_documents_takes_it_off_the_queue(db_session):
    save_listing(db_session, listing(), NOW)
    meeting = db_session.scalar(
        select(Meeting).where(Meeting.govinity_meeting_id == "meeting-1")
    )
    assert meeting is not None
    document = MeetingDocumentRecord(
        govinity_document_id="doc-1", kind="minutes", source={}, scraped_at=NOW
    )

    save_documents(db_session, meeting, [document], NOW)
    save_documents(db_session, meeting, [document], NOW)

    assert [m.govinity_meeting_id for m in queued_meetings(db_session)] == ["meeting-2"]
    assert db_session.scalar(select(func.count()).select_from(MeetingDocument)) == 1


# --- the whole run, with a fake Govinity ---


@dataclass
class FakeResponse:
    status: int
    payload: Any = None
    content: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)

    async def json(self) -> Any:
        return self.payload

    async def body(self) -> bytes:
        return self.content


class FakeGovinity:
    """Answers like PoliteRequests, from the fixtures, and stops at its cap."""

    def __init__(self, max_requests: int = 100) -> None:
        self.max_requests = max_requests
        self.sent: list[str] = []

    @property
    def requests_sent(self) -> int:
        return len(self.sent)

    async def get(self, url: str) -> FakeResponse:
        return self._answer(url)

    async def post(self, url: str, data: Any) -> FakeResponse:
        return self._answer(url)

    def _answer(self, url: str) -> FakeResponse:
        if len(self.sent) >= self.max_requests:
            raise RequestCapReached
        self.sent.append(url)
        if url.endswith("/meetings/search"):
            return FakeResponse(200, LISTING)
        if url.endswith("/meetings/meeting-1"):
            return FakeResponse(200, DETAIL)
        if url.endswith("/meetings/meeting-2"):
            return FakeResponse(200, {"id": "meeting-2", "documents": []})
        if "files.example.com/doc-4" in url:
            return FakeResponse(
                200,
                content=b"Speaker 1: placeholder.",
                headers={"content-type": "text/plain"},
            )
        return FakeResponse(
            200,
            content=pdf("Placeholder page"),
            headers={"content-type": "application/pdf"},
        )


@dataclass
class FakeArchive:
    added: list[tuple[str, str]] = field(default_factory=list)

    def add(self, source: str, source_key: str, response: Any) -> None:
        self.added.append((source, source_key))

    def flush(self) -> Any:
        return None


def run_scrape(session, govinity: FakeGovinity, archive: FakeArchive):
    return asyncio.run(
        scrape(session, govinity, archive, NOW)  # pyrefly: ignore[bad-argument-type]
    )


def test_a_run_archives_the_json_and_only_minutes_and_outlines(db_session):
    archive = FakeArchive()

    run_scrape(db_session, FakeGovinity(), archive)

    sources = {source for source, _ in archive.added}
    assert sources == {LISTING_SOURCE, MEETING_SOURCE, DOCUMENT_SOURCE}
    assert (DOCUMENT_SOURCE, "doc-1") in archive.added
    assert (DOCUMENT_SOURCE, "doc-2") not in archive.added
    assert (DOCUMENT_SOURCE, "doc-4") not in archive.added


def test_a_run_never_requests_a_recording(db_session):
    govinity = FakeGovinity()

    run_scrape(db_session, govinity, FakeArchive())

    assert not any("doc-5" in url for url in govinity.sent)


def test_a_package_keeps_its_text_hash_and_size_but_is_not_archived(db_session):
    run_scrape(db_session, FakeGovinity(), FakeArchive())

    package = db_session.scalar(
        select(MeetingDocument).where(MeetingDocument.govinity_document_id == "doc-2")
    )
    assert package is not None
    assert package.pages and package.sha256 and package.size_bytes
    assert package.archived is False


def test_a_run_stopped_by_the_cap_resumes_on_the_next_run(db_session):
    first = run_scrape(db_session, FakeGovinity(max_requests=2), FakeArchive())
    assert first.meetings_left > 0

    second = FakeGovinity()
    run_scrape(db_session, second, FakeArchive())

    assert queued_meetings(db_session) == []
    assert db_session.scalar(select(func.count()).select_from(MeetingDocument)) == 4


def test_a_second_run_with_nothing_changed_sends_only_the_listing(db_session):
    run_scrape(db_session, FakeGovinity(), FakeArchive())

    again = FakeGovinity()
    run_scrape(db_session, again, FakeArchive())

    assert all(url.endswith("/meetings/search") for url in again.sent)


def test_a_run_counts_bytes_by_kind(db_session):
    counts = run_scrape(db_session, FakeGovinity(), FakeArchive())

    assert counts.by_kind["minutes"].bytes_archived > 0
    assert counts.by_kind["agenda_package"].bytes_archived == 0
    assert counts.by_kind["agenda_package"].bytes_in_postgres > 0


def test_a_package_leaves_no_temp_file_behind(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))

    run_scrape(db_session, FakeGovinity(), FakeArchive())

    assert list(tmp_path.iterdir()) == []
