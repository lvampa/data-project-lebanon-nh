"""Holding unsafe person locations, on the real test database. Text here is made up."""

from datetime import date, datetime
from pathlib import Path

import pytest
from postgres.models.location import Location
from postgres.models.log_entry import LogEntry
from postgres_testing.location_rows import add_row, the_row
from sqlalchemy import text

from scripts import privacy_holds
from scripts.privacy_holds import is_clearly_safe, is_plain_address

NOW = datetime(2026, 11, 24)
STREETS = {"placeholder lane"}


@pytest.fixture(autouse=True)
def street_list(monkeypatch):
    """The street list comes from the parcels, which these tests do not load."""
    monkeypatch.setattr(
        privacy_holds, "load_street_list", lambda session: ["PLACEHOLDER LANE"]
    )


def add_location(session, raw: str, **columns) -> Location:
    """The location a spelling of `raw` sits on."""
    name = columns.pop("name", f"Zz {raw.title()} Spot")
    add_row(session, raw, name=name, **columns)
    return session.get(Location, the_row(session, raw).location_id)


# --- the safe rule ---


@pytest.mark.parametrize(
    ("normalized", "safe"),
    [
        ("12 Placeholder Lane", True),
        ("12A Placeholder Lane", True),
        ("Placeholder Lane", True),
        ("Zz Placeholder Person", False),
        ("Placeholder Lane Residence", False),
        ("Zz Business Place", False),
    ],
)
def test_a_flagged_name_is_safe_only_as_a_plain_address_or_street(normalized, safe):
    assert is_clearly_safe(normalized, STREETS) is safe


def test_a_plain_address_needs_a_street_from_the_list():
    assert is_plain_address("12 placeholder lane", STREETS)
    assert not is_plain_address("12 unknown road", STREETS)


# --- mark, list, handled ---


def test_mark_holds_a_flagged_location_that_is_not_plain_and_leaves_a_plain_one(
    db_session,
):
    safe = add_location(
        db_session, "SAFE", name="12 Placeholder Lane", names_person=True
    )
    unsafe = add_location(
        db_session, "UNSAFE", name="Zz Person Name", names_person=True
    )
    unflagged = add_location(db_session, "OTHER", name="Zz Unflagged Name")

    assert privacy_holds.mark(db_session) == (1, 1)

    for location in (safe, unsafe, unflagged):
        db_session.refresh(location)
    assert (safe.privacy_hold, unsafe.privacy_hold, unflagged.privacy_hold) == (
        False,
        True,
        False,
    )


def test_mark_never_clears_a_hold(db_session):
    location = add_location(
        db_session,
        "KEPT",
        name="12 Placeholder Lane",
        names_person=True,
        privacy_hold=True,
    )

    privacy_holds.mark(db_session)

    db_session.refresh(location)
    assert location.privacy_hold is True


def test_mark_twice_holds_once(db_session):
    add_location(db_session, "UNSAFE", names_person=True)
    assert privacy_holds.mark(db_session) == (1, 0)
    assert privacy_holds.mark(db_session) == (0, 0)


def test_waiting_lists_held_locations_that_are_not_released(db_session):
    held = add_location(db_session, "HELD", names_person=True, privacy_hold=True)
    add_location(
        db_session,
        "DONE",
        names_person=True,
        privacy_hold=True,
        privacy_released_at=NOW,
    )
    add_location(db_session, "FREE", names_person=True)

    assert [location.id for location in privacy_holds.waiting(db_session)] == [held.id]


def test_handled_releases_a_held_location_once(db_session):
    held = add_location(db_session, "HELD", names_person=True, privacy_hold=True)

    assert privacy_holds.handle(db_session, [held.id]) == 1
    assert privacy_holds.handle(db_session, [held.id]) == 0

    db_session.refresh(held)
    assert held.privacy_released_at is not None
    assert privacy_holds.waiting(db_session) == []


def test_handled_ignores_a_location_that_is_not_held(db_session):
    free = add_location(db_session, "FREE", names_person=True)
    assert privacy_holds.handle(db_session, [free.id]) == 0


def test_a_release_covers_every_spelling_and_mark_does_not_undo_it(db_session):
    location = add_location(
        db_session, "ZZ RAW", name="Zz Person Name", names_person=True
    )
    add_row(db_session, "ZZ SECOND RAW", name="Zz Person Name")
    privacy_holds.mark(db_session)

    privacy_holds.handle(db_session, [location.id])

    assert privacy_holds.mark(db_session) == (0, 0)
    assert privacy_holds.waiting(db_session) == []


def test_a_spelling_that_moves_to_a_new_name_is_held_again(db_session):
    location = add_location(
        db_session, "ZZ RAW", name="Zz Person Name", names_person=True
    )
    privacy_holds.mark(db_session)
    privacy_holds.handle(db_session, [location.id])

    renamed = add_location(
        db_session, "ZZ NEW RAW", name="Zz Another Name", names_person=True
    )

    assert privacy_holds.mark(db_session) == (1, 0)
    assert [held.id for held in privacy_holds.waiting(db_session)] == [renamed.id]


# --- the command line ---


class _Session:
    def __init__(self, session):
        self.session = session

    def __enter__(self):
        return self.session

    def __exit__(self, *exc):
        return False


def test_main_mark_prints_counts_and_never_the_text(db_session, capsys, monkeypatch):
    add_location(db_session, "ZZ SECRET RAW", name="Zz Secret Name", names_person=True)
    monkeypatch.setattr(privacy_holds, "bootstrap", lambda name: None)
    monkeypatch.setattr(privacy_holds, "open_session", lambda: _Session(db_session))

    assert privacy_holds.main(["mark"]) == 0

    output = capsys.readouterr()
    assert "1 newly held" in output.out
    assert "SECRET" not in (output.out + output.err).upper()


def test_main_list_prints_every_spelling_of_a_held_location(
    db_session, capsys, monkeypatch
):
    held = add_location(
        db_session, "ZZ FIRST", name="Zz Name", names_person=True, privacy_hold=True
    )
    add_row(db_session, "ZZ SECOND", name="Zz Name")
    monkeypatch.setattr(privacy_holds, "bootstrap", lambda name: None)
    monkeypatch.setattr(privacy_holds, "open_session", lambda: _Session(db_session))

    assert privacy_holds.main(["list"]) == 0

    assert f"{held.id}\tNone\tZZ FIRST | ZZ SECOND" in capsys.readouterr().out


# --- what a hold does to the public data ---


def test_a_held_location_has_no_pin_or_place_card_and_its_entries_still_count(
    db_session,
):
    places_sql = (
        (Path(__file__).parents[2] / "tools/report-gen/src/sql/places.sql")
        .read_text()
        .replace("$1", ":since")
    )
    add_location(
        db_session,
        "HELD PLACE",
        name="Zz Held Name",
        kind="place",
        street="PLACEHOLDER LANE",
        names_person=True,
        privacy_hold=True,
        lat=43.6,
        lng=-72.2,
        coordinate_precision="exact",
        source="ai",
    )
    add_location(
        db_session,
        "SHOWN PLACE",
        name="12 Placeholder Lane",
        kind="place",
        street="PLACEHOLDER LANE",
        lat=43.7,
        lng=-72.3,
        coordinate_precision="exact",
        source="ai",
    )
    for number, location in enumerate(["HELD PLACE", "SHOWN PLACE"]):
        db_session.add(
            LogEntry(
                case_number=f"26-{number}",
                source_url="https://example.com/a.pdf",
                log_date=date(2026, 6, 1),
                incident_type="Welfare Check",
                location=location,
                created_at=NOW,
                updated_at=NOW,
            )
        )
    db_session.commit()

    pins = (
        db_session.execute(text(places_sql), {"since": date(2026, 1, 1)})
        .mappings()
        .all()
    )
    total = db_session.execute(
        text("SELECT COUNT(*) FROM public_log_entries WHERE parse_error = false")
    ).scalar_one()

    assert [pin["normalized_address"] for pin in pins] == ["12 Placeholder Lane"]
    assert "Zz Held Name" not in "".join(str(pin["card"]) for pin in pins)
    assert total == 2
