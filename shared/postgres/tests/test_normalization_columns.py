from datetime import datetime

import pytest
from alembic import command
from alembic.config import Config
from postgres.models.incident_type_category import IncidentTypeCategory
from postgres.models.location import Location, LocationSpelling
from postgres_testing.plugin import ALEMBIC_INI
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

NOW = datetime(2026, 11, 13)

# The revision before the provenance columns.
BEFORE_PROVENANCE = "7c4d2b19a8e3"


def add_category(session, **columns) -> IncidentTypeCategory:
    row = IncidentTypeCategory(
        raw_incident_type=columns.pop("raw_incident_type", "MV COMPLAINT"),
        created_at=NOW,
        updated_at=NOW,
        **columns,
    )
    session.add(row)
    session.commit()
    return row


def add_spelling(session, **columns) -> LocationSpelling:
    row = LocationSpelling(
        raw_address=columns.pop("raw_address", "12 MAIN ST"),
        created_at=NOW,
        updated_at=NOW,
        **columns,
    )
    session.add(row)
    session.commit()
    return row


def add_location(session, **columns) -> Location:
    row = Location(
        **{
            "key": "12 MAIN ST",
            "name": "12 Main St",
            "names_person_set_by": "ai",
            **columns,
        },
        created_at=NOW,
        updated_at=NOW,
    )
    session.add(row)
    session.commit()
    return row


def reject(connection, column: str, value: str) -> None:
    with pytest.raises(IntegrityError):
        connection.execute(
            text(
                "INSERT INTO locations (key, name, names_person_set_by, created_at,"
                f" updated_at, {column}) VALUES ('X', 'x', 'ai', now(), now(), :value)"
            )
            if column != "names_person_set_by"
            else text(
                "INSERT INTO locations (key, name, created_at, updated_at,"
                " names_person_set_by) VALUES ('X', 'x', now(), now(), :value)"
            ),
            {"value": value},
        )


# --- a value that is still waiting ---


def test_a_raw_incident_type_can_wait_with_no_name_and_no_source(db_session):
    row = add_category(db_session)

    assert (row.normalized_type, row.source) == (None, None)
    assert (row.needs_review, row.failed_attempts) == (False, 0)
    assert (row.prompt_version, row.ai_call_id) == (None, None)


def test_a_raw_address_can_wait_with_nothing_but_its_raw_value(db_session):
    row = add_spelling(db_session)

    assert (row.location_id, row.source) == (None, None)
    assert (row.needs_review, row.failed_attempts) == (False, 0)


def test_a_new_location_has_no_pin_no_attempts_and_no_flag(db_session):
    row = add_location(db_session)

    assert (row.lat, row.geocode_attempts, row.names_person) == (None, 0, False)
    assert (row.privacy_hold, row.privacy_released_at) == (False, None)


def test_two_locations_cannot_share_a_key(db_session):
    add_location(db_session)

    with pytest.raises(IntegrityError):
        add_location(db_session, name="12 MAIN ST")


# --- the source check ---


@pytest.mark.parametrize("source", ["rule", "ai", "human"])
def test_the_three_sources_are_accepted_on_both_tables(db_session, source):
    add_category(db_session, raw_incident_type=f"type {source}", source=source)
    add_spelling(db_session, raw_address=f"addr {source}", source=source)


@pytest.mark.parametrize(
    "table",
    ["incident_type_categories", "location_spellings"],
)
def test_an_unknown_source_is_rejected(db_connection, table):
    key = "raw_incident_type" if table == "incident_type_categories" else "raw_address"

    with pytest.raises(IntegrityError):
        db_connection.execute(
            text(
                f"INSERT INTO {table} ({key}, source, created_at, updated_at)"
                " VALUES ('x', 'robot', now(), now())"
            )
        )


# --- the location columns ---


@pytest.mark.parametrize("kind", ["address", "intersection", "place", "highway"])
def test_the_four_location_kinds_are_accepted(db_session, kind):
    add_location(db_session, kind=kind)


@pytest.mark.parametrize("precision", ["exact", "approximate"])
def test_both_coordinate_precisions_are_accepted(db_session, precision):
    add_location(db_session, coordinate_precision=precision)


@pytest.mark.parametrize("via", ["manual", "nominatim", "place_code"])
def test_geocoded_via_accepts_place_code_beside_the_old_two(db_session, via):
    add_location(db_session, geocoded_via=via)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("kind", "landmark"),
        ("coordinate_precision", "roughly"),
        ("geocoded_via", "guess"),
        ("names_person_set_by", "robot"),
    ],
)
def test_an_unknown_value_is_rejected(db_connection, column, value):
    reject(db_connection, column, value)


# --- the migration ---


@pytest.fixture
def alembic_config(db_connection):
    config = Config(ALEMBIC_INI)
    config.attributes["connection"] = db_connection
    return config


def test_the_subcategory_column_is_gone_and_comes_back_empty_on_downgrade(
    db_connection, alembic_config
):
    def columns() -> set[str]:
        return {
            row[0]
            for row in db_connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'incident_type_categories'"
                )
            )
        }

    command.upgrade(alembic_config, "head")
    assert "subcategory" not in columns()
    assert "normalized_type" in columns()

    command.downgrade(alembic_config, BEFORE_PROVENANCE)
    assert "subcategory" in columns()
    assert "normalized_type" not in columns()
