"""The person check on meeting titles and locations, against the test database."""

from datetime import datetime

from postgres.models.meeting import Meeting, MeetingTextCheck
from sqlalchemy import select

from scripts.normalize.checks import Accepted
from scripts.normalize.fields import Group
from scripts.normalize.meeting_texts import MeetingTexts
from scripts.normalize.prompts import LOCATION_PROMPT_VERSION, LocationItem

NOW = datetime(2026, 12, 22)
STREETS = ["Example St"]


def add_meeting(
    session, govinity_id: str, title: str | None, location: str | None
) -> None:
    session.add(
        Meeting(
            govinity_meeting_id=govinity_id,
            title=title,
            location=location,
            portal_url=f"https://public.govinity.com/portal/lebanonnh/{govinity_id}",
            source={},
            scraped_at=NOW,
        )
    )
    session.flush()


def item(raw: str, names_person: bool) -> LocationItem:
    return LocationItem(
        raw=raw,
        unsure=False,
        kind="place",
        normalized_address=raw,
        geocode_query=raw,
        street="",
        names_person=names_person,
        name_names_person=False,
    )


def test_the_check_uses_the_location_prompt_version():
    assert MeetingTexts(STREETS).version() == LOCATION_PROMPT_VERSION


def test_each_distinct_unchecked_title_and_location_is_sent_once(db_session):
    add_meeting(db_session, "m-1", "Regular Meeting", "Example Room")
    add_meeting(db_session, "m-2", "Regular Meeting", "Site Walk ZZ Placeholder Rd")

    plan = MeetingTexts(STREETS).plan(db_session, redo=False)

    assert sorted(group.sent for group in plan.groups) == [
        "Example Room",
        "Regular Meeting",
        "Site Walk ZZ Placeholder Rd",
    ]


def test_a_checked_value_is_not_sent_again(db_session):
    add_meeting(db_session, "m-1", "Regular Meeting", None)
    db_session.add(
        MeetingTextCheck(
            raw_text="Regular Meeting",
            names_person=False,
            source="human",
            checked_at=NOW,
        )
    )
    db_session.flush()

    plan = MeetingTexts(STREETS).plan(db_session, redo=True)

    assert plan.groups == []


def test_the_request_is_the_location_prompt():
    request = MeetingTexts(STREETS).request([Group(("Regular Meeting",))])

    assert request.sent == ["Regular Meeting"]
    assert "Regular Meeting" in request.prompt


def test_storing_an_answer_keeps_only_the_person_flag(db_session):
    texts = MeetingTexts(STREETS)
    raw = "Site Walk ZZ Placeholder Rd"

    texts.store(
        db_session,
        Group((raw,)),
        Accepted(item(raw, names_person=True), needs_review=False),
        "ai-call-1",
    )

    check = db_session.scalar(
        select(MeetingTextCheck).where(MeetingTextCheck.raw_text == raw)
    )
    assert check is not None
    assert (check.names_person, check.source, check.ai_call_id) == (
        True,
        "ai",
        "ai-call-1",
    )


def test_a_failed_value_stays_unchecked_so_it_stays_unpublished(db_session):
    texts = MeetingTexts(STREETS)

    texts.fail(db_session, Group(("Regular Meeting",)))

    assert db_session.scalars(select(MeetingTextCheck)).all() == []
