"""The public views: what the static export may read, and what they hide."""

from datetime import date, datetime

import pytest
from alembic import command
from alembic.config import Config
from postgres.models.incident_type_category import IncidentTypeCategory
from postgres.models.log_entry import LogEntry
from postgres_testing.location_rows import add_row
from postgres_testing.plugin import ALEMBIC_INI
from sqlalchemy import text

NOW = datetime(2026, 11, 23)


def add_location(session, raw: str, **columns) -> None:
    values = {
        "name": raw.title(),
        "kind": "place",
        "street": "MAIN ST",
        "source": "ai",
        "lat": 43.64,
        "lng": -72.25,
        "coordinate_precision": "exact",
        **columns,
    }
    add_row(session, raw, **values)


def add_bare_street(session, raw: str = "MAIN STREET", **columns) -> None:
    """The street's own location, keyed as the street, which a flagged location on it
    takes its public name from."""
    add_location(session, raw, **{"name": "Main St", **columns})


def add_type(session, raw: str, normalized: str | None) -> None:
    session.add(
        IncidentTypeCategory(
            raw_incident_type=raw,
            normalized_type=normalized,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    session.flush()


def add_entry(session, number: int, **columns) -> None:
    values = {
        "source_url": "https://example.com/a.pdf",
        "log_date": date(2026, 6, 1),
        "incident_type": "Welfare Check",
        "location": "SHOP",
        **columns,
    }
    session.add(
        LogEntry(case_number=f"26-{number}", created_at=NOW, updated_at=NOW, **values)
    )
    session.flush()


def location(session, raw: str):
    return (
        session.execute(
            text(
                "SELECT pl.* FROM location_spellings s"
                " LEFT JOIN public_locations pl ON pl.location_id = s.location_id"
                " WHERE s.raw_address = :raw"
            ),
            {"raw": raw},
        )
        .mappings()
        .one()
    )


def entry(session, number: int):
    return (
        session.execute(
            text("SELECT * FROM public_log_entries WHERE case_number = :case"),
            {"case": f"26-{number}"},
        )
        .mappings()
        .one()
    )


# --- public_locations ---


def test_an_unflagged_row_is_published_as_it_is(db_session):
    add_location(db_session, "SHOP")

    row = location(db_session, "SHOP")

    assert (row["normalized_address"], row["kind"], row["street"]) == (
        "Shop",
        "place",
        "MAIN ST",
    )
    assert (row["names_person"], row["lat"], row["lng"]) == (False, 43.64, -72.25)
    assert row["coordinate_precision"] == "exact"


def test_a_flagged_row_is_named_for_its_street_pin_as_an_approximate_road_with_no_pin(
    db_session,
):
    add_bare_street(db_session)
    add_location(db_session, "F AND CHILD", names_person=True)

    row = location(db_session, "F AND CHILD")

    # The bare street's own title-case name, never the canonical capitals.
    assert (row["normalized_address"], row["kind"], row["street"]) == (
        "Main St",
        "road",
        "MAIN ST",
    )
    assert (row["names_person"], row["lat"], row["lng"]) == (True, None, None)
    assert row["coordinate_precision"] == "approximate"


def test_a_hand_fixed_row_cleared_of_naming_a_person_publishes_its_own_name_and_pin(
    db_session,
):
    add_bare_street(db_session)
    add_location(db_session, "SHOP", source="human", names_person=False)

    row = location(db_session, "SHOP")

    assert (row["names_person"], row["normalized_address"]) == (False, "Shop")
    assert (row["lat"], row["lng"], row["kind"]) == (43.64, -72.25, "place")


def test_a_hand_fixed_row_that_names_a_person_publishes_neither_name_nor_pin(
    db_session,
):
    add_bare_street(db_session)
    add_location(db_session, "SOMEONE", source="human", names_person=True)

    row = location(db_session, "SOMEONE")

    assert (row["normalized_address"], row["kind"]) == ("Main St", "road")
    assert (row["names_person"], row["lat"], row["lng"]) == (True, None, None)


def test_a_held_hand_fixed_row_stays_unpublished_even_when_cleared(db_session):
    add_location(
        db_session, "SOMEONE", source="human", names_person=False, privacy_hold=True
    )

    row = location(db_session, "SOMEONE")

    assert (row["normalized_address"], row["lat"], row["street"]) == (None, None, None)


def test_a_flagged_row_with_no_street_has_no_name_and_no_pin(db_session):
    add_location(db_session, "F AND CHILD", names_person=True, street=None)

    row = location(db_session, "F AND CHILD")

    assert (row["normalized_address"], row["lat"], row["lng"]) == (None, None, None)


def test_the_view_has_one_row_per_location_however_many_spellings(db_session):
    add_location(db_session, "A")
    add_location(db_session, "A AGAIN", name="A")
    add_location(db_session, "B", names_person=True)

    count = db_session.execute(
        text("SELECT count(*) FROM public_locations")
    ).scalar_one()

    assert count == 2


# --- public_log_entries ---


def test_a_type_with_a_plain_name_reads_it_and_keeps_its_category(db_session):
    add_location(db_session, "SHOP")
    add_type(db_session, "80 YOM CPR", "Cardiac arrest")
    add_entry(db_session, 1, incident_type="80 YOM CPR")

    row = entry(db_session, 1)

    assert row["incident_type"] == "Cardiac arrest"
    assert "raw_incident_type" not in row
    assert row["category"] == "premises"


def test_a_type_with_no_plain_name_reads_other_and_keeps_its_category(db_session):
    add_type(db_session, "MV STOP - DOE", None)
    add_entry(db_session, 1, incident_type="Motor Vehicle Stop - DOE")
    add_entry(
        db_session, 2, incident_type="Some Unnamed Alarm", call_source="Alarm System"
    )

    traffic, alarm = entry(db_session, 1), entry(db_session, 2)

    assert (traffic["incident_type"], traffic["category"]) == ("Other", "traffic")
    assert (alarm["incident_type"], alarm["category"]) == ("Other", "alarms")
    assert traffic["is_traffic"] is True
    assert "raw_incident_type" not in traffic


def test_an_entry_with_no_type_at_all_reads_other(db_session):
    add_entry(db_session, 1, incident_type=None)

    assert entry(db_session, 1)["incident_type"] == "Other"


def test_the_category_is_worked_out_from_the_logs_own_type(db_session):
    # The plain name has no traffic prefix, but the log's text does.
    add_type(db_session, "Motor Vehicle Stop - Warning", "Traffic warning")
    add_entry(db_session, 1, incident_type="Motor Vehicle Stop - Warning")

    row = entry(db_session, 1)

    assert (row["incident_type"], row["category"]) == ("Traffic warning", "traffic")


def test_an_entry_publishes_the_public_name_of_its_location(db_session):
    add_location(db_session, "SHOP")
    add_entry(db_session, 1)

    row = entry(db_session, 1)

    assert row["location"] == "Shop"
    assert "raw_location" not in row


def test_an_entry_at_a_flagged_location_publishes_its_street_pins_name(db_session):
    add_bare_street(db_session)
    add_location(db_session, "F AND CHILD", names_person=True)
    add_entry(db_session, 1, location="F AND CHILD")

    assert entry(db_session, 1)["location"] == "Main St"


def test_an_entry_with_no_normalization_has_a_null_location(db_session):
    add_entry(db_session, 1, location="NEVER NORMALIZED")

    row = entry(db_session, 1)

    assert (row["location"], row["location_id"]) == (None, None)


def test_an_entry_with_no_location_has_a_null_location(db_session):
    add_entry(db_session, 1, location=None)

    assert entry(db_session, 1)["location"] is None


def test_one_log_row_is_one_view_row_whatever_it_joins(db_session):
    add_location(db_session, "SHOP")
    add_type(db_session, "Welfare Check", "Welfare check")
    add_entry(db_session, 1)
    add_entry(db_session, 2)

    count = db_session.execute(
        text("SELECT count(*) FROM public_log_entries")
    ).scalar_one()

    assert count == 2


@pytest.mark.parametrize(
    "column",
    [
        "officer_code",
        "place_code",
        "refer_to",
        "location_text",
    ],
)
def test_the_view_leaves_out_the_columns_the_export_does_not_read(db_session, column):
    columns = (
        db_session.execute(
            text(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_name = 'public_log_entries'"
            )
        )
        .scalars()
        .all()
    )

    assert column not in columns


# --- the name of a flagged location ---


def test_a_flagged_row_with_no_street_pin_has_no_name(db_session):
    add_location(db_session, "F AND CHILD", names_person=True)
    add_entry(db_session, 1, location="F AND CHILD")

    assert location(db_session, "F AND CHILD")["normalized_address"] is None
    assert entry(db_session, 1)["location"] is None


def test_a_place_on_the_street_is_not_its_street_pin(db_session):
    add_location(db_session, "SHOP", name="Shop, Main St")
    add_location(db_session, "F AND CHILD", names_person=True)

    assert location(db_session, "F AND CHILD")["normalized_address"] is None


def test_an_intersection_is_not_the_street_pin(db_session):
    add_location(
        db_session,
        "CROSS",
        name="Main St and Elm St",
        kind="intersection",
    )
    add_location(db_session, "F AND CHILD", names_person=True)

    assert location(db_session, "F AND CHILD")["normalized_address"] is None


@pytest.mark.parametrize("columns", [{"names_person": True}, {"privacy_hold": True}])
def test_a_flagged_or_held_street_location_names_nothing(db_session, columns):
    add_bare_street(db_session, **columns)
    add_location(db_session, "F AND CHILD", names_person=True)

    assert location(db_session, "F AND CHILD")["normalized_address"] is None


def test_a_cleared_hand_fixed_street_location_can_name_a_flagged_one(db_session):
    add_bare_street(db_session, source="human")
    add_location(db_session, "F AND CHILD", names_person=True)

    assert location(db_session, "F AND CHILD")["normalized_address"] == "Main St"


def test_only_the_location_keyed_as_the_street_names_it(db_session):
    # A bare name on the street that is not the street's own, such as a long suffix the
    # canonical form keeps apart. Nothing is guessed from it.
    add_location(db_session, "THE PLAZA", name="The Plaza")
    add_location(db_session, "F AND CHILD", names_person=True)

    assert location(db_session, "F AND CHILD")["normalized_address"] is None


def test_a_street_location_with_no_spelling_names_nothing_and_is_not_published(
    db_session,
):
    add_bare_street(db_session)
    db_session.execute(text("DELETE FROM location_spellings"))
    add_location(db_session, "F AND CHILD", names_person=True)

    assert location(db_session, "F AND CHILD")["normalized_address"] is None
    count = db_session.execute(text("SELECT count(*) FROM public_locations"))
    assert count.scalar_one() == 1


def test_an_unflagged_row_never_takes_a_street_name(db_session):
    add_bare_street(db_session)
    add_location(db_session, "SHOP")

    assert location(db_session, "SHOP")["normalized_address"] == "Shop"


def test_a_spelling_with_no_location_publishes_no_name_and_no_pin(db_session):
    add_row(db_session, "UNKNOWN")
    add_entry(db_session, 1, location="UNKNOWN")

    row = location(db_session, "UNKNOWN")

    assert (row["normalized_address"], row["lat"]) == (None, None)
    assert entry(db_session, 1)["location"] is None


def test_a_hold_covers_a_spelling_added_after_it(db_session):
    add_location(db_session, "HELD PLACE", names_person=True, privacy_hold=True)
    add_location(db_session, "HELD PLACE AGAIN", name="Held Place")

    row = location(db_session, "HELD PLACE AGAIN")

    assert (row["normalized_address"], row["lat"], row["street"]) == (None, None, None)


def test_a_held_location_has_no_name_street_or_pin(db_session):
    add_bare_street(db_session)
    add_location(db_session, "HELD PLACE", names_person=True, privacy_hold=True)

    row = location(db_session, "HELD PLACE")

    assert (row["normalized_address"], row["kind"], row["street"]) == (None, None, None)
    assert (row["names_person"], row["lat"], row["lng"]) == (False, None, None)


def test_a_held_locations_entries_stay_with_no_location(db_session):
    add_bare_street(db_session)
    add_location(db_session, "HELD PLACE", names_person=True, privacy_hold=True)
    add_entry(db_session, 1, location="HELD PLACE")

    row = entry(db_session, 1)

    assert row["location"] is None
    assert row["case_number"] == "26-1"


def test_a_handled_hold_publishes_as_a_flagged_location_with_its_street_only(
    db_session,
):
    add_bare_street(db_session)
    add_location(
        db_session,
        "HELD PLACE",
        names_person=True,
        privacy_hold=True,
        privacy_released_at=NOW,
    )

    row = location(db_session, "HELD PLACE")

    assert (row["normalized_address"], row["kind"], row["street"]) == (
        "Main St",
        "road",
        "MAIN ST",
    )
    assert (row["names_person"], row["lat"], row["lng"]) == (True, None, None)


def test_a_hold_on_an_unflagged_row_still_hides_it(db_session):
    add_location(db_session, "SHOP", privacy_hold=True)

    row = location(db_session, "SHOP")

    assert (row["normalized_address"], row["lat"], row["lng"]) == (None, None, None)


# --- is_traffic ---


@pytest.mark.parametrize(
    ("incident_type", "call_source", "category", "is_traffic"),
    [
        ("Motor Vehicle Stop", None, "traffic", True),
        ("MVA Roadway No PI", None, "traffic", True),
        ("MVA Parking Lot/Private No PI", None, "premises", True),
        ("Parking in Parking Lot", None, "premises", True),
        ("Parking on Private Property", None, "premises", True),
        ("Welfare Check", None, "premises", False),
        ("Fire Alarm", "Alarm System", "alarms", False),
        (None, None, "premises", False),
    ],
)
def test_a_crash_or_parking_problem_is_flagged_as_traffic_with_one_category(
    db_session, incident_type, call_source, category, is_traffic
):
    add_entry(db_session, 1, incident_type=incident_type, call_source=call_source)

    row = entry(db_session, 1)

    assert (row["category"], row["is_traffic"]) == (category, is_traffic)


def test_the_flag_migration_hides_every_row_a_person_already_owned(db_connection):
    config = Config(ALEMBIC_INI)
    config.attributes["connection"] = db_connection
    command.downgrade(config, "c1a7d9e3f254")
    db_connection.execute(
        text(
            "INSERT INTO address_normalizations (raw_address, normalized_address,"
            " source, lat, lng, created_at, updated_at) VALUES"
            " ('OLD HAND', 'Old Hand', 'human', 43.6, -72.2, now(), now()),"
            " ('SHOP', 'Shop', 'ai', 43.6, -72.2, now(), now())"
        )
    )

    command.upgrade(config, "d3f8a6b1c940")

    rows = db_connection.execute(
        text("SELECT raw_address, names_person, lat FROM public_locations")
    ).all()
    assert {(r[0], r[1], r[2]) for r in rows} == {
        ("OLD HAND", True, None),
        ("SHOP", False, 43.6),
    }


# --- a spelling that names a person ---


def test_a_flagged_spellings_entries_have_no_location_and_the_others_keep_it(
    db_session,
):
    add_location(db_session, "SHOP")
    add_location(db_session, "J DOE AT SHOP", name="Shop", spelling_names_person=True)
    add_entry(db_session, 1)
    add_entry(db_session, 2, location="J DOE AT SHOP")

    clean, flagged = entry(db_session, 1), entry(db_session, 2)

    assert clean["location"] == "Shop"
    assert (flagged["location"], flagged["location_id"]) == (None, None)
    assert location(db_session, "SHOP")["lat"] == 43.64


def test_a_location_only_flagged_spellings_use_is_not_published(db_session):
    add_location(db_session, "J DOE HOUSE", spelling_names_person=True)

    count = db_session.execute(text("SELECT count(*) FROM public_locations"))

    assert count.scalar_one() == 0


def test_a_street_only_flagged_spellings_use_names_nothing(db_session):
    add_bare_street(db_session, spelling_names_person=True)
    add_location(db_session, "F AND CHILD", names_person=True)

    assert location(db_session, "F AND CHILD")["normalized_address"] is None
