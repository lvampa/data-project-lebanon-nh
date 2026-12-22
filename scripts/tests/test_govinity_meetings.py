import asyncio
import json
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from playwright.async_api import TimeoutError as PlaywrightTimeout
from postgres.models.meeting import Board, Meeting, MeetingBoard, MeetingDocument
from sqlalchemy import func, select

from scripts.models.meeting import MeetingDocumentRecord
from scripts.scrape.govinity_meetings import (
    DOCUMENT_SOURCE,
    DOCUMENT_TIMEOUT_MS,
    LISTING_SOURCE,
    MEETING_SOURCE,
    PORTAL_URL,
    FetchFailed,
    Handling,
    Listing,
    archive_document,
    document_pages,
    handling_of,
    log_counts,
    mark_removed,
    parse_boards,
    parse_document,
    parse_listing_meeting,
    queued_meetings,
    save_documents,
    save_listing,
    scrape,
)
from scripts.scrape.polite_requests import RequestCapReached, SourceRefused
from scripts.tests.test_sample_ballots import pdf

FIXTURES = Path(__file__).parent / "fixtures" / "govinity"
NOW = datetime(2026, 12, 22, 5, 30)


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


LISTING = fixture("listing_page.json")
DETAILS = {
    meeting_id: fixture(f"meeting_detail_{meeting_id}.json")
    for meeting_id in (2572, 7858, 9825)
}
JOINT = LISTING["records"][0]  # 9825, two boards, scheduled
PLANNING = LISTING["records"][1]  # 2572, minutes and a transcript
CANCELLED = LISTING["records"][3]  # 7920, no documents
PLANNING_DETAIL = DETAILS[2572]
DOCUMENTS_IN_FIXTURES = sum(len(d["meetingEventDocuments"]) for d in DETAILS.values())


# --- pure parsing ---


def test_a_listed_meeting_keeps_its_fields_and_links_to_the_portal():
    meeting = parse_listing_meeting(PLANNING, NOW)

    assert meeting.govinity_meeting_id == "2572"
    assert meeting.title == "Planning Board"
    assert meeting.starts_at == datetime(2026, 10, 12, 22, 30, tzinfo=UTC)
    assert meeting.status == "ended"
    assert meeting.board_ids == ["151"]
    assert meeting.has_recording and meeting.has_transcript
    assert meeting.portal_url.startswith(PORTAL_URL)
    assert meeting.source == PLANNING


def test_a_meeting_with_no_typed_location_gets_the_place_picked_for_it():
    meeting = parse_listing_meeting(PLANNING, NOW)

    assert meeting.location == "Council Chambers, City Hall"


def test_a_meeting_with_no_recording_or_transcript_has_neither_flag():
    meeting = parse_listing_meeting(CANCELLED, NOW)

    assert not meeting.has_recording
    assert not meeting.has_transcript
    assert meeting.status == "cancelled"
    assert meeting.documents_updated_at is None


def test_a_listed_meeting_records_its_newest_document_update():
    meeting = parse_listing_meeting(PLANNING, NOW)

    assert meeting.documents_updated_at == datetime(
        2026, 11, 16, 16, 40, 3, 161000, tzinfo=UTC
    )


def test_every_board_on_a_meeting_is_kept():
    boards = parse_boards(JOINT, NOW)

    assert [(b.govinity_board_id, b.name) for b in boards] == [
        ("75", "Economic Development Commission"),
        ("153", "West Lebanon Revitalization Advisory Committee"),
    ]


def test_a_document_keeps_its_fields_but_not_its_signed_url():
    minutes = PLANNING_DETAIL["meetingEventDocuments"][3]

    document = parse_document(minutes, NOW)

    assert document.govinity_document_id == "19786"
    assert document.kind == "minutes"
    assert document.file_name == "2026-10-12_PlnBrd_Minutes-FINAL.pdf"
    assert document.content_type == "application/pdf"
    assert "signedUrl" not in document.source
    assert "signature" not in json.dumps(document.source)
    assert document.source["securityLevel"] == "public"


def test_a_transcript_is_plain_text():
    transcript = PLANNING_DETAIL["meetingEventDocuments"][4]

    assert parse_document(transcript, NOW).content_type == "text/plain"


@pytest.mark.parametrize(
    ("kind", "handling"),
    [
        ("minutes", Handling.ARCHIVE),
        ("agenda_outline", Handling.ARCHIVE),
        ("agenda_package", Handling.TEXT_ONLY),
        ("public_notice", Handling.TEXT_ONLY),
        ("other", Handling.TEXT_ONLY),
        ("transcript", Handling.TEXT_ONLY),
        ("a kind nobody has seen", Handling.LINK_ONLY),
        (None, Handling.LINK_ONLY),
    ],
)
def test_each_kind_has_one_handling(kind: str | None, handling: Handling):
    assert handling_of(kind) is handling


def test_every_kind_in_the_fixtures_is_a_known_one():
    kinds = {
        document["type"]
        for detail in DETAILS.values()
        for document in detail["meetingEventDocuments"]
    }

    assert all(handling_of(kind) is not Handling.LINK_ONLY for kind in kinds)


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
    assert text.page_count is None
    assert text.size_bytes == len(body)


def test_a_file_of_another_type_has_no_pages(tmp_path: Path):
    path = tmp_path / "doc.bin"
    path.write_bytes(b"bytes")

    assert document_pages(path, None).pages is None


# --- database ---


def listing() -> Listing:
    return Listing(meetings=LISTING["records"], total=LISTING["count"])


def meeting_row(db_session, govinity_meeting_id: str) -> Meeting:
    row = db_session.scalar(
        select(Meeting).where(Meeting.govinity_meeting_id == govinity_meeting_id)
    )
    assert row is not None
    return row


def test_saving_a_listing_twice_keeps_one_row_per_meeting_and_board(db_session):
    save_listing(db_session, listing(), NOW)
    save_listing(db_session, listing(), NOW)

    assert db_session.scalar(select(func.count()).select_from(Meeting)) == 4
    assert db_session.scalar(select(func.count()).select_from(Board)) == 5
    assert db_session.scalar(select(func.count()).select_from(MeetingBoard)) == 5


def test_a_meeting_dropped_from_a_board_loses_the_link(db_session):
    save_listing(db_session, listing(), NOW)
    changed = deepcopy(LISTING["records"])
    changed[0]["meetingBodies"] = changed[0]["meetingBodies"][:1]

    save_listing(db_session, Listing(changed, len(changed)), NOW)

    assert db_session.scalar(select(func.count()).select_from(MeetingBoard)) == 4


def test_a_meeting_missing_from_a_complete_listing_is_flagged_and_kept(db_session):
    save_listing(db_session, listing(), NOW)

    flagged = mark_removed(db_session, {"9825", "2572", "7858"}, NOW)

    assert flagged == 1
    assert meeting_row(db_session, "7920").removed_at == NOW


def test_a_removed_meeting_that_is_listed_again_is_no_longer_flagged(db_session):
    save_listing(db_session, listing(), NOW)
    mark_removed(db_session, {"9825"}, NOW)

    save_listing(db_session, listing(), NOW)

    removed = db_session.scalar(
        select(func.count()).select_from(Meeting).where(Meeting.removed_at.isnot(None))
    )
    assert removed == 0


def test_the_queue_is_meetings_with_documents_newest_first(db_session):
    save_listing(db_session, listing(), NOW)

    assert [m.govinity_meeting_id for m in queued_meetings(db_session)] == [
        "9825",
        "2572",
        "7858",
    ]


def test_a_removed_meeting_is_not_queued(db_session):
    save_listing(db_session, listing(), NOW)
    mark_removed(db_session, {"2572", "7858"}, NOW)

    assert [m.govinity_meeting_id for m in queued_meetings(db_session)] == [
        "2572",
        "7858",
    ]


def test_saving_a_meetings_documents_takes_it_off_the_queue(db_session):
    save_listing(db_session, listing(), NOW)
    meeting = meeting_row(db_session, "2572")
    document = MeetingDocumentRecord(
        govinity_document_id="19786", kind="minutes", source={}, scraped_at=NOW
    )

    save_documents(db_session, meeting, [document], {"19786"}, NOW)
    save_documents(db_session, meeting, [document], {"19786"}, NOW)

    assert [m.govinity_meeting_id for m in queued_meetings(db_session)] == [
        "9825",
        "7858",
    ]
    assert db_session.scalar(select(func.count()).select_from(MeetingDocument)) == 1
    assert meeting.details_fetched_at == NOW


def test_a_listing_with_newer_documents_queues_the_meeting_again(db_session):
    save_listing(db_session, listing(), NOW)
    meeting = meeting_row(db_session, "2572")
    save_documents(db_session, meeting, [], set(), NOW)
    assert "2572" not in [m.govinity_meeting_id for m in queued_meetings(db_session)]
    changed = deepcopy(LISTING["records"])
    changed[1]["meetingEventDocuments"][3]["updatedAt"] = "2026-12-01T00:00:00.000Z"

    save_listing(db_session, Listing(changed, len(changed)), NOW)

    assert "2572" in [m.govinity_meeting_id for m in queued_meetings(db_session)]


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

    def __init__(
        self,
        max_requests: int = 100,
        listing: dict[str, Any] | None = None,
        details: dict[int, dict[str, Any]] | None = None,
        refuse_after: int | None = None,
    ) -> None:
        self.max_requests = max_requests
        self.listing = listing or LISTING
        self.details = details or DETAILS
        self.refuse_after = refuse_after
        self.sent: list[str] = []
        self.timeouts: list[float | None] = []

    @property
    def requests_sent(self) -> int:
        return len(self.sent)

    async def get(self, url: str, timeout_ms: float | None = None) -> FakeResponse:
        self.timeouts.append(timeout_ms)
        return self._answer(url)

    async def post(self, url: str, data: Any) -> FakeResponse:
        return self._answer(url)

    def _answer(self, url: str) -> FakeResponse:
        if len(self.sent) >= self.max_requests:
            raise RequestCapReached
        if self.refuse_after is not None and len(self.sent) >= self.refuse_after:
            raise SourceRefused(url, 429)
        self.sent.append(url)
        if url.endswith("/meetings/search"):
            return FakeResponse(200, self.listing)
        if "/meetings/" in url:
            return FakeResponse(200, self.details[int(url.rsplit("/", 1)[1])])
        if ".txt" in url:
            return FakeResponse(200, content=b"Speaker 1: placeholder.")
        return FakeResponse(200, content=pdf("Placeholder page"))


@dataclass
class FakeArchive:
    added: list[tuple[str, str]] = field(default_factory=list)
    refuses: bool = False

    def add(self, source: str, source_key: str, response: Any) -> bool:
        self.added.append((source, source_key))
        return not self.refuses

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
    assert (DOCUMENT_SOURCE, "19786") in archive.added
    assert (DOCUMENT_SOURCE, "9771") in archive.added
    assert (DOCUMENT_SOURCE, "9772") not in archive.added
    assert (DOCUMENT_SOURCE, "15385") not in archive.added


def test_a_run_sends_the_listing_then_each_detail_newest_first(db_session):
    govinity = FakeGovinity()

    run_scrape(db_session, govinity, FakeArchive())

    meeting_urls = [url for url in govinity.sent if "/meetings/" in url]
    assert [url.rsplit("/", 1)[1] for url in meeting_urls] == [
        "search",
        "9825",
        "2572",
        "7858",
    ]


def test_a_document_of_an_unknown_kind_is_stored_but_not_downloaded(db_session):
    details = deepcopy(DETAILS)
    odd = deepcopy(details[2572]["meetingEventDocuments"][0])
    odd.update(id=999, type="a_new_kind", signedUrl="https://downloads.example.com/999")
    details[2572]["meetingEventDocuments"].append(odd)
    govinity = FakeGovinity(details=details)

    run_scrape(db_session, govinity, FakeArchive())

    stored = db_session.scalar(
        select(MeetingDocument).where(MeetingDocument.govinity_document_id == "999")
    )
    assert stored is not None and stored.pages is None
    assert not any(url.endswith("/999") for url in govinity.sent)


def test_a_package_keeps_its_text_hash_and_size_but_is_not_archived(db_session):
    run_scrape(db_session, FakeGovinity(), FakeArchive())

    package = db_session.scalar(
        select(MeetingDocument).where(MeetingDocument.govinity_document_id == "9772")
    )
    assert package is not None
    assert package.pages and package.sha256 and package.size_bytes
    assert package.archived is False


def test_minutes_are_marked_archived(db_session):
    run_scrape(db_session, FakeGovinity(), FakeArchive())

    minutes = db_session.scalar(
        select(MeetingDocument).where(MeetingDocument.govinity_document_id == "19786")
    )
    assert minutes is not None and minutes.archived is True


def test_a_transcript_is_stored_as_one_page(db_session):
    run_scrape(db_session, FakeGovinity(), FakeArchive())

    transcript = db_session.scalar(
        select(MeetingDocument).where(MeetingDocument.govinity_document_id == "15385")
    )
    assert transcript is not None
    assert transcript.pages == [{"page": 1, "text": "Speaker 1: placeholder."}]


def test_a_run_stopped_by_the_cap_resumes_on_the_next_run(db_session):
    first = run_scrape(db_session, FakeGovinity(max_requests=3), FakeArchive())
    assert first.meetings_left > 0
    assert queued_meetings(db_session)

    run_scrape(db_session, FakeGovinity(), FakeArchive())

    assert queued_meetings(db_session) == []
    count = db_session.scalar(select(func.count()).select_from(MeetingDocument))
    assert count == DOCUMENTS_IN_FIXTURES


def test_a_second_run_with_nothing_changed_sends_only_the_listing(db_session):
    run_scrape(db_session, FakeGovinity(), FakeArchive())

    again = FakeGovinity()
    run_scrape(db_session, again, FakeArchive())

    assert all(url.endswith("/meetings/search") for url in again.sent)


def test_a_changed_document_is_the_only_one_downloaded_again(db_session):
    run_scrape(db_session, FakeGovinity(), FakeArchive())
    listing_page = deepcopy(LISTING)
    details = deepcopy(DETAILS)
    listing_page["records"][1]["meetingEventDocuments"][3]["updatedAt"] = (
        "2026-12-01T00:00:00.000Z"
    )
    details[2572]["meetingEventDocuments"][3]["updatedAt"] = "2026-12-01T00:00:00.000Z"
    again = FakeGovinity(listing=listing_page, details=details)

    run_scrape(db_session, again, FakeArchive())

    downloads = [url for url in again.sent if "/meetings/" not in url]
    assert len(downloads) == 1
    assert downloads[0].endswith("/19786.pdf?signature=placeholder")


def test_a_failed_download_leaves_the_meeting_queued(db_session):
    class FailingGovinity(FakeGovinity):
        def _answer(self, url: str) -> FakeResponse:
            if url.endswith("/9772.pdf?signature=placeholder"):
                self.sent.append(url)
                return FakeResponse(500)
            return super()._answer(url)

    counts = run_scrape(db_session, FailingGovinity(), FakeArchive())

    assert counts.meetings_failed == 1
    assert "2572" in [m.govinity_meeting_id for m in queued_meetings(db_session)]
    assert meeting_row(db_session, "7858").details_fetched_at is not None


def test_a_refusal_stops_the_run_and_keeps_what_was_committed(db_session):
    govinity = FakeGovinity(
        refuse_after=1 + 1 + 3
    )  # listing, first detail, its 3 files

    counts = run_scrape(db_session, govinity, FakeArchive())

    assert counts.refused
    assert meeting_row(db_session, "9825").details_fetched_at is not None
    assert meeting_row(db_session, "2572").details_fetched_at is None
    assert len(govinity.sent) == 5


def test_a_short_listing_is_saved_but_removes_nothing_and_is_flagged(db_session):
    run_scrape(db_session, FakeGovinity(), FakeArchive())
    short = {"records": LISTING["records"][:2], "count": 3}

    counts = run_scrape(db_session, FakeGovinity(listing=short), FakeArchive())

    assert counts.listing_complete is False
    removed = db_session.scalar(
        select(func.count()).select_from(Meeting).where(Meeting.removed_at.isnot(None))
    )
    assert removed == 0


def test_a_complete_listing_flags_a_meeting_it_no_longer_has(db_session):
    run_scrape(db_session, FakeGovinity(), FakeArchive())
    smaller = {"records": LISTING["records"][:3], "count": 3}

    run_scrape(db_session, FakeGovinity(listing=smaller), FakeArchive())

    assert meeting_row(db_session, "7920").removed_at == NOW


def test_a_run_counts_bytes_by_kind(db_session):
    counts = run_scrape(db_session, FakeGovinity(), FakeArchive())

    assert counts.by_kind["minutes"].bytes_archived > 0
    assert counts.by_kind["agenda_package"].bytes_archived == 0
    assert counts.by_kind["agenda_package"].bytes_in_postgres > 0
    assert counts.by_kind["transcript"].files == 2
    log_counts(counts)


def test_a_package_leaves_no_temp_file_behind(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))

    run_scrape(db_session, FakeGovinity(), FakeArchive())

    assert list(tmp_path.iterdir()) == []


def test_an_unreadable_package_still_leaves_no_temp_file_behind(
    db_session, tmp_path, monkeypatch
):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))

    class BrokenPdfs(FakeGovinity):
        def _answer(self, url: str) -> FakeResponse:
            if url.endswith(".pdf?signature=placeholder"):
                self.sent.append(url)
                return FakeResponse(200, content=b"%PDF-1.4 broken")
            return super()._answer(url)

    run_scrape(db_session, BrokenPdfs(), FakeArchive())

    assert list(tmp_path.iterdir()) == []
    package = db_session.scalar(
        select(MeetingDocument).where(MeetingDocument.govinity_document_id == "9772")
    )
    assert package is not None and package.pages is None


# --- one meeting's failure never stops the run ---


def meeting_ids_left(db_session) -> list[str]:
    return [m.govinity_meeting_id for m in queued_meetings(db_session)]


def test_a_download_timeout_leaves_only_that_meeting_queued(db_session):
    class SlowGovinity(FakeGovinity):
        def _answer(self, url: str) -> FakeResponse:
            if url.endswith("/9772.pdf?signature=placeholder"):
                raise PlaywrightTimeout("Timeout 180000ms exceeded")
            return super()._answer(url)

    counts = run_scrape(db_session, SlowGovinity(), FakeArchive())

    assert counts.meetings_failed == 1
    assert counts.meetings_saved == 2
    assert meeting_ids_left(db_session) == ["2572"]


def test_documents_are_downloaded_with_the_long_timeout(db_session):
    govinity = FakeGovinity()

    run_scrape(db_session, govinity, FakeArchive())

    assert govinity.timeouts.count(DOCUMENT_TIMEOUT_MS) > 0


@pytest.mark.parametrize("link", [None, ""])
def test_a_document_with_no_download_link_fails_only_its_meeting(db_session, link):
    details = deepcopy(DETAILS)
    for document in details[2572]["meetingEventDocuments"]:
        if document["id"] == 9772:
            document["signedUrl"] = link
            document["securityLevel"] = "staff"

    counts = run_scrape(db_session, FakeGovinity(details=details), FakeArchive())

    assert counts.meetings_failed == 1
    assert counts.meetings_saved == 2
    assert meeting_ids_left(db_session) == ["2572"]


def test_a_bad_date_fails_only_its_meeting(db_session):
    details = deepcopy(DETAILS)
    details[2572]["meetingEventDocuments"][0]["updatedAt"] = "not a date"

    counts = run_scrape(db_session, FakeGovinity(details=details), FakeArchive())

    assert counts.meetings_failed == 1
    assert meeting_ids_left(db_session) == ["2572"]


def test_a_meeting_is_not_saved_when_the_archive_drops_its_minutes(db_session):
    counts = run_scrape(db_session, FakeGovinity(), FakeArchive(refuses=True))

    assert counts.meetings_saved == 0
    assert counts.meetings_failed == 3
    archived = db_session.scalar(
        select(func.count())
        .select_from(MeetingDocument)
        .where(MeetingDocument.archived.is_(True))
    )
    assert archived == 0


def test_a_refusing_archive_fails_the_document():
    with pytest.raises(FetchFailed):
        archive_document(
            FakeArchive(refuses=True),  # pyrefly: ignore[bad-argument-type]
            "1",
            "application/pdf",
            b"%PDF",
        )


def test_a_document_too_big_to_store_in_the_archive_fails(monkeypatch):
    monkeypatch.setattr("scripts.scrape.govinity_meetings.MAX_COMPRESSED_BYTES", 10)
    body = bytes(range(256)) * 4

    with pytest.raises(FetchFailed):
        archive_document(
            FakeArchive(),  # pyrefly: ignore[bad-argument-type]
            "1",
            "application/pdf",
            body,
        )


def test_a_repeated_meeting_makes_the_listing_incomplete():
    records = LISTING["records"]
    repeated = [records[0], records[0], records[1]]

    assert Listing(repeated, total=3).complete is False
    assert Listing(records, total=len(records)).complete is True


def test_a_listing_with_a_repeat_removes_nothing(db_session):
    run_scrape(db_session, FakeGovinity(), FakeArchive())
    records = LISTING["records"]
    repeated = {"records": [records[0], records[0], records[1]], "count": 3}

    counts = run_scrape(db_session, FakeGovinity(listing=repeated), FakeArchive())

    assert counts.listing_complete is False
    removed = db_session.scalar(
        select(func.count()).select_from(Meeting).where(Meeting.removed_at.isnot(None))
    )
    assert removed == 0


def test_a_cap_hit_during_the_listing_counts_it_incomplete(db_session):
    counts = run_scrape(db_session, FakeGovinity(max_requests=0), FakeArchive())

    assert counts.listing_complete is False


# --- documents that left the detail ---


def test_a_document_missing_from_a_good_detail_is_flagged_removed(db_session):
    save_listing(db_session, listing(), NOW)
    meeting = meeting_row(db_session, "2572")
    kept = MeetingDocumentRecord(
        govinity_document_id="1", kind="minutes", source={}, scraped_at=NOW
    )
    gone = MeetingDocumentRecord(
        govinity_document_id="2", kind="minutes", source={}, scraped_at=NOW
    )
    save_documents(db_session, meeting, [kept, gone], {"1", "2"}, NOW)

    save_documents(db_session, meeting, [], {"1"}, NOW)

    flagged = dict(
        db_session.execute(
            select(MeetingDocument.govinity_document_id, MeetingDocument.removed_at)
        )
        .tuples()
        .all()
    )
    assert flagged == {"1": None, "2": NOW}


def test_a_removed_document_that_returns_is_no_longer_flagged(db_session):
    save_listing(db_session, listing(), NOW)
    meeting = meeting_row(db_session, "2572")
    document = MeetingDocumentRecord(
        govinity_document_id="1", kind="minutes", source={}, scraped_at=NOW
    )
    save_documents(db_session, meeting, [document], {"1"}, NOW)
    save_documents(db_session, meeting, [], set(), NOW)

    save_documents(db_session, meeting, [], {"1"}, NOW)

    row = db_session.scalar(select(MeetingDocument))
    assert row is not None and row.removed_at is None


def test_documents_of_another_meeting_are_not_flagged(db_session):
    save_listing(db_session, listing(), NOW)
    other = MeetingDocumentRecord(
        govinity_document_id="1", kind="minutes", source={}, scraped_at=NOW
    )
    save_documents(db_session, meeting_row(db_session, "7858"), [other], {"1"}, NOW)

    save_documents(db_session, meeting_row(db_session, "2572"), [], set(), NOW)

    row = db_session.scalar(select(MeetingDocument))
    assert row is not None and row.removed_at is None
