"""The public meetings views: what the export may read about a meeting."""

from datetime import UTC, datetime

from postgres.models.meeting import (
    Board,
    Meeting,
    MeetingBoard,
    MeetingDocument,
    MeetingTextCheck,
)
from sqlalchemy import text

NOW = datetime(2026, 12, 22)

PUBLIC_MEETING_COLUMNS = [
    "id",
    "govinity_meeting_id",
    "title",
    "starts_at",
    "location",
    "status",
    "portal_url",
    "has_recording",
    "has_transcript",
    "boards",
    "listing_document_kinds",
]
PUBLIC_DOCUMENT_COLUMNS = ["meeting_id", "kind", "govinity_updated_at"]


def add_meeting(session, govinity_id: str, **columns) -> Meeting:
    meeting = Meeting(
        govinity_meeting_id=govinity_id,
        portal_url=f"https://public.govinity.com/portal/lebanonnh/{govinity_id}",
        scraped_at=NOW,
        **{"source": {}, **columns},
    )
    session.add(meeting)
    session.flush()
    return meeting


def check(session, raw_text: str, names_person: bool) -> None:
    session.add(
        MeetingTextCheck(
            raw_text=raw_text, names_person=names_person, source="human", checked_at=NOW
        )
    )
    session.flush()


def public_meeting(session):
    return session.execute(text("SELECT * FROM public_meetings")).mappings().one()


def test_the_views_list_only_the_published_columns(db_session):
    meetings = db_session.execute(text("SELECT * FROM public_meetings"))
    documents = db_session.execute(text("SELECT * FROM public_meeting_documents"))

    assert list(meetings.keys()) == PUBLIC_MEETING_COLUMNS
    assert list(documents.keys()) == PUBLIC_DOCUMENT_COLUMNS


def test_a_removed_meeting_and_its_documents_are_not_public(db_session):
    meeting = add_meeting(db_session, "m-1", removed_at=NOW)
    db_session.add(
        MeetingDocument(
            govinity_document_id="d-1", meeting_id=meeting.id, source={}, scraped_at=NOW
        )
    )
    db_session.flush()

    assert db_session.execute(text("SELECT * FROM public_meetings")).all() == []
    assert (
        db_session.execute(text("SELECT * FROM public_meeting_documents")).all() == []
    )


def test_a_removed_document_is_not_public(db_session):
    meeting = add_meeting(db_session, "m-1")
    for govinity_id, removed_at in (("d-1", NOW), ("d-2", None)):
        db_session.add(
            MeetingDocument(
                govinity_document_id=govinity_id,
                meeting_id=meeting.id,
                kind="minutes",
                source={},
                removed_at=removed_at,
                scraped_at=NOW,
            )
        )
    db_session.flush()

    rows = db_session.execute(text("SELECT * FROM public_meeting_documents")).all()

    assert len(rows) == 1


def test_an_unchecked_title_or_location_is_null(db_session):
    add_meeting(db_session, "m-1", title="Regular Meeting", location="Example Room")

    row = public_meeting(db_session)

    assert (row["title"], row["location"]) == (None, None)


def test_a_title_or_location_that_names_a_person_is_null(db_session):
    add_meeting(
        db_session,
        "m-1",
        title="Site Walk ZZ Placeholder",
        location="ZZ Placeholder Rd",
    )
    check(db_session, "Site Walk ZZ Placeholder", names_person=True)
    check(db_session, "ZZ Placeholder Rd", names_person=True)

    row = public_meeting(db_session)

    assert (row["title"], row["location"]) == (None, None)


def test_a_title_and_location_cleared_by_the_check_are_published(db_session):
    add_meeting(db_session, "m-1", title="Regular Meeting", location="Example Room")
    check(db_session, "Regular Meeting", names_person=False)
    check(db_session, "Example Room", names_person=False)

    row = public_meeting(db_session)

    assert (row["title"], row["location"]) == ("Regular Meeting", "Example Room")


def test_a_meeting_lists_the_document_types_its_listing_names(db_session):
    add_meeting(
        db_session,
        "m-1",
        source={
            "meetingEventDocuments": [
                {"id": 1, "type": "minutes", "updatedAt": "2026-10-15T00:00:00Z"},
                {"id": 2, "type": "agenda_outline"},
                {"id": 3, "type": "minutes"},
            ]
        },
    )
    add_meeting(db_session, "m-2", source={"meetingEventDocuments": None})

    rows = db_session.execute(
        text("SELECT govinity_meeting_id, listing_document_kinds FROM public_meetings")
    ).all()

    assert sorted(rows) == [("m-1", ["agenda_outline", "minutes"]), ("m-2", [])]


def test_a_meeting_lists_its_boards_and_its_new_york_time(db_session):
    meeting = add_meeting(
        db_session, "m-1", starts_at=datetime(2026, 12, 28, 23, 30, tzinfo=UTC)
    )
    for govinity_id, name in [("b-2", "Planning Board"), ("b-1", "City Council")]:
        board = Board(govinity_board_id=govinity_id, name=name, scraped_at=NOW)
        db_session.add(board)
        db_session.flush()
        db_session.add(MeetingBoard(meeting_id=meeting.id, board_id=board.id))
    db_session.flush()

    row = public_meeting(db_session)

    assert row["boards"] == ["City Council", "Planning Board"]
    assert row["starts_at"] == datetime(2026, 12, 28, 18, 30)
