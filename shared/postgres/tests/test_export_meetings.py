"""The export's two meetings queries, run against the test database.

The queries live in files that report-gen includes, so this is the same SQL.
"""

from datetime import datetime
from pathlib import Path

from postgres.models.meeting import (
    Board,
    Meeting,
    MeetingBoard,
    MeetingDocument,
    MeetingTextCheck,
)
from sqlalchemy import text

SQL_FOLDER = (
    Path(__file__).resolve().parents[3]
    / "tools"
    / "report-gen"
    / "src"
    / "meetings_sql"
)
MEETINGS = (SQL_FOLDER / "meetings.sql").read_text()
DOCUMENTS = (SQL_FOLDER / "documents.sql").read_text()
NOW = datetime(2026, 12, 22)


def add_meeting(session, govinity_id: str, board: Board, **columns) -> Meeting:
    meeting = Meeting(
        govinity_meeting_id=govinity_id,
        portal_url=f"https://public.govinity.com/portal/lebanonnh/{govinity_id}",
        source={},
        scraped_at=NOW,
        **columns,
    )
    session.add(meeting)
    session.flush()
    session.add(MeetingBoard(meeting_id=meeting.id, board_id=board.id))
    session.flush()
    return meeting


def add_board(session, name: str) -> Board:
    board = Board(govinity_board_id=f"b-{name}", name=name, scraped_at=NOW)
    session.add(board)
    session.flush()
    return board


def add_document(session, meeting: Meeting, govinity_id: str, kind: str | None) -> None:
    session.add(
        MeetingDocument(
            govinity_document_id=govinity_id,
            meeting_id=meeting.id,
            kind=kind,
            file_name="ZZ-placeholder-file.pdf",
            source={},
            pages=[{"page": 1, "text": "ZZ placeholder text"}],
            archived=False,
            scraped_at=NOW,
        )
    )
    session.flush()


def rows(session, sql: str) -> list[dict]:
    return [dict(row) for row in session.execute(text(sql)).mappings()]


def test_the_meetings_query_gives_the_columns_the_export_reads(db_session):
    board = add_board(db_session, "Planning Board")
    add_meeting(db_session, "m-1", board, starts_at=datetime(2026, 12, 28, 18, 30))

    [row] = rows(db_session, MEETINGS)

    assert sorted(row) == sorted(
        [
            "id",
            "title",
            "starts_at",
            "boards",
            "location",
            "status",
            "portal_url",
            "has_recording",
            "has_transcript",
            "listing_document_kinds",
        ]
    )
    assert row["boards"] == ["Planning Board"]


def test_a_removed_meeting_is_not_exported(db_session):
    board = add_board(db_session, "Planning Board")
    add_meeting(db_session, "m-1", board, removed_at=NOW)

    assert rows(db_session, MEETINGS) == []


def test_a_title_is_exported_only_when_a_check_says_it_names_no_one(db_session):
    board = add_board(db_session, "Planning Board")
    add_meeting(db_session, "m-1", board, title="Regular Meeting", location="Hall")
    db_session.add(
        MeetingTextCheck(
            raw_text="Regular Meeting",
            names_person=False,
            source="human",
            checked_at=NOW,
        )
    )
    db_session.flush()

    [row] = rows(db_session, MEETINGS)

    assert (row["title"], row["location"]) == ("Regular Meeting", None)


def test_the_documents_query_gives_each_kind_once_and_nothing_else(db_session):
    board = add_board(db_session, "Planning Board")
    meeting = add_meeting(db_session, "m-1", board)
    add_document(db_session, meeting, "d-1", "minutes")
    add_document(db_session, meeting, "d-2", "minutes")
    add_document(db_session, meeting, "d-3", None)

    result = rows(db_session, DOCUMENTS)

    assert result == [{"meeting_id": meeting.id, "kind": "minutes"}]
