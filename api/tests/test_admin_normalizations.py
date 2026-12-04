"""The admin API for both normalized fields, against the real test database."""

from datetime import date, datetime
from unittest.mock import ANY, patch

import pytest
from fastapi.testclient import TestClient
from locations.geocode import GeocodeResult, GeocodeUnavailable
from postgres.models.incident_type_category import IncidentTypeCategory
from postgres.models.log_entry import LogEntry
from postgres_testing.location_rows import add_row, find_row, the_row
from sqlalchemy import select, text

from api.tests.conftest import ADMIN_TOKEN

NOW = datetime(2026, 11, 13)


@pytest.fixture
def real_client(app, db_connection):
    """No mocked session: sessions are bound to the test's rolled-back connection."""
    with TestClient(app, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}) as client:
        yield client


def add_entry(session, case_number: str, **columns) -> None:
    session.add(
        LogEntry(
            case_number=case_number,
            source_url="https://example.com/log.pdf",
            log_date=date(2026, 5, 11),
            created_at=NOW,
            updated_at=NOW,
            **columns,
        )
    )
    session.commit()


def add_category(session, raw: str, **columns) -> None:
    session.add(
        IncidentTypeCategory(
            raw_incident_type=raw, created_at=NOW, updated_at=NOW, **columns
        )
    )
    session.commit()


def add_address(session, raw: str, **columns) -> None:
    if "normalized_address" in columns:
        columns["name"] = columns.pop("normalized_address")
    elif columns.keys() - {"source", "needs_review", "failed_attempts"}:
        # Columns of a location need one to sit on.
        columns["name"] = raw
    add_row(session, raw, **columns)


def category_row(session, raw: str) -> IncidentTypeCategory | None:
    session.expire_all()
    return session.scalar(
        select(IncidentTypeCategory).where(
            IncidentTypeCategory.raw_incident_type == raw
        )
    )


def the_category(session, raw: str) -> IncidentTypeCategory:
    row = category_row(session, raw)
    assert row is not None, f"no category row for {raw!r}"
    return row


def raws(response, key: str) -> list[str]:
    return [item[key] for item in response.json()["items"]]


# --- the categories list ---


def test_the_list_shows_source_review_mark_normalized_type_and_entry_count(
    db_session, real_client
):
    add_entry(db_session, "26-1", incident_type="MV STOP")
    add_entry(db_session, "26-2", incident_type="MV STOP")
    add_category(
        db_session,
        "MV STOP",
        normalized_type="Traffic stop",
        source="ai",
        needs_review=True,
    )

    response = real_client.get("/api/categories")

    [item] = response.json()["items"]
    assert item["raw_incident_type"] == "MV STOP"
    assert item["count"] == 2
    assert item["normalized_type"] == "Traffic stop"
    assert item["source"] == "ai"
    assert item["needs_review"] is True
    assert item["is_categorized"] is True


def test_a_raw_value_with_no_normalization_still_appears_with_empty_fields(
    db_session, real_client
):
    add_entry(db_session, "26-1", incident_type="NOISE")

    [item] = real_client.get("/api/categories").json()["items"]

    assert (item["normalized_type"], item["source"], item["needs_review"]) == (
        None,
        None,
        False,
    )
    assert item["is_categorized"] is False


def test_the_list_filters_by_source(db_session, real_client):
    for case, raw, source in [("1", "A", "ai"), ("2", "B", "human"), ("3", "C", None)]:
        add_entry(db_session, case, incident_type=raw)
        add_category(db_session, raw, normalized_type="Name", source=source)

    assert raws(
        real_client.get("/api/categories?source=human"), "raw_incident_type"
    ) == ["B"]
    assert raws(real_client.get("/api/categories?source=ai"), "raw_incident_type") == [
        "A"
    ]


def test_the_list_filters_by_review_mark(db_session, real_client):
    add_entry(db_session, "1", incident_type="A")
    add_entry(db_session, "2", incident_type="B")
    add_category(db_session, "A", normalized_type="Name", needs_review=True)

    marked = real_client.get("/api/categories?needs_review=true")
    unmarked = real_client.get("/api/categories?needs_review=false")

    assert raws(marked, "raw_incident_type") == ["A"]
    assert raws(unmarked, "raw_incident_type") == ["B"]


def test_the_list_filters_by_whether_a_normalization_exists(db_session, real_client):
    add_entry(db_session, "1", incident_type="HAS")
    add_entry(db_session, "2", incident_type="WAITS")
    add_entry(db_session, "3", incident_type="NO ROW")
    add_category(db_session, "HAS", normalized_type="Name")
    add_category(db_session, "WAITS")  # a row with no value: failed attempts live here

    done = real_client.get("/api/categories?normalized=true")
    waiting = real_client.get("/api/categories?normalized=false")

    assert raws(done, "raw_incident_type") == ["HAS"]
    assert sorted(raws(waiting, "raw_incident_type")) == ["NO ROW", "WAITS"]


def test_an_unknown_source_filter_is_a_422(real_client):
    assert real_client.get("/api/categories?source=robot").status_code == 422


# --- saving a category ---


def test_a_patch_sets_the_source_to_human_and_clears_the_review_mark(
    db_session, real_client
):
    add_category(
        db_session,
        "MV STOP",
        normalized_type="Stop",
        source="ai",
        prompt_version="incident_type-1",
        ai_call_id="abc123",
        needs_review=True,
    )

    response = real_client.patch(
        "/api/categories/MV STOP",
        json={"normalized_type": "Traffic stop"},
    )

    assert response.status_code == 200
    row = the_category(db_session, "MV STOP")
    assert row.normalized_type == "Traffic stop"
    assert (row.source, row.needs_review) == ("human", False)
    # A human value has no prompt version, and the AI call that came before it stays.
    assert (row.prompt_version, row.ai_call_id) == (None, "abc123")


def test_a_patch_can_set_a_value_that_has_no_normalization_yet(db_session, real_client):
    add_entry(db_session, "1", incident_type="NOISE")

    real_client.patch("/api/categories/NOISE", json={"normalized_type": "Noise"})

    row = the_category(db_session, "NOISE")
    assert (row.normalized_type, row.source) == ("Noise", "human")


@pytest.mark.parametrize(
    "body", [{}, {"normalized_type": ""}, {"normalized_type": "   "}]
)
def test_a_patch_with_no_name_is_rejected_with_422_and_nothing_is_saved(
    db_session, real_client, body
):
    response = real_client.patch("/api/categories/NOISE", json=body)

    assert response.status_code == 422
    assert category_row(db_session, "NOISE") is None


def test_a_raw_value_with_a_slash_and_an_apostrophe_can_be_saved_and_deleted(
    db_session, real_client
):
    raw = "911 Hang-Ups/Abandoned Calls (Don't Call)"
    add_entry(db_session, "1", incident_type=raw)

    saved = real_client.patch(
        f"/api/categories/{raw}", json={"normalized_type": "Hang up"}
    )
    listed = real_client.get("/api/categories")

    assert saved.status_code == 200
    assert saved.json()["raw_incident_type"] == raw
    assert raws(listed, "raw_incident_type") == [raw]
    assert real_client.delete(f"/api/categories/{raw}").status_code == 204
    assert category_row(db_session, raw) is None


# --- handing a value back to AI ---


def test_a_delete_removes_the_row_and_its_failed_attempts(db_session, real_client):
    add_entry(db_session, "1", incident_type="NOISE")
    add_category(
        db_session, "NOISE", normalized_type="Noise", source="human", failed_attempts=2
    )

    response = real_client.delete("/api/categories/NOISE")

    assert response.status_code == 204
    assert category_row(db_session, "NOISE") is None
    [item] = real_client.get("/api/categories").json()["items"]
    assert (item["normalized_type"], item["source"]) == (None, None)


def test_deleting_a_value_with_no_row_is_a_404(real_client):
    assert real_client.delete("/api/categories/NOTHING").status_code == 404


# --- the same for addresses ---


def test_the_address_list_shows_kind_source_review_mark_and_count(
    db_session, real_client
):
    add_entry(db_session, "1", location="12 MAIN ST")
    add_entry(db_session, "2", location="12 MAIN ST")
    add_address(
        db_session,
        "12 MAIN ST",
        normalized_address="12 Main St",
        kind="address",
        source="rule",
        needs_review=True,
        lat=43.64,
        lng=-72.25,
    )

    [item] = real_client.get("/api/addresses").json()["items"]

    assert item["count"] == 2
    assert (item["kind"], item["source"], item["needs_review"]) == (
        "address",
        "rule",
        True,
    )
    assert item["is_normalized"] is True


def test_the_address_list_filters_by_source_review_mark_and_existence(
    db_session, real_client
):
    for case, raw, columns in [
        ("1", "A", {"normalized_address": "A", "source": "ai"}),
        (
            "2",
            "B",
            {"normalized_address": "B", "source": "human", "needs_review": True},
        ),
        ("3", "C", {}),
    ]:
        add_entry(db_session, case, location=raw)
        if columns:
            add_address(db_session, raw, **columns)

    assert raws(real_client.get("/api/addresses?source=human"), "raw_address") == ["B"]
    assert raws(real_client.get("/api/addresses?needs_review=true"), "raw_address") == [
        "B"
    ]
    assert raws(real_client.get("/api/addresses?normalized=false"), "raw_address") == [
        "C"
    ]


def test_an_address_patch_sets_human_clears_the_mark_and_keeps_manual_coordinates(
    db_session, real_client
):
    add_address(db_session, "12 MAIN ST", source="ai", needs_review=True, kind="place")

    response = real_client.patch(
        "/api/addresses/12 MAIN ST",
        json={
            "names_person": False,
            "normalized_address": "12 Main St",
            "kind": "address",
            # Outside the city bounds on purpose: a call the police answered next door.
            "lat": 43.70,
            "lng": -72.10,
            "geocode": False,
        },
    )

    assert response.status_code == 200
    row = the_row(db_session, "12 MAIN ST")
    assert (row.source, row.needs_review, row.kind) == ("human", False, "address")
    assert (row.lat, row.lng, row.geocoded_via) == (43.70, -72.10, "manual")


def test_an_address_kind_outside_the_four_is_a_422(db_session, real_client):
    response = real_client.patch(
        "/api/addresses/12 MAIN ST",
        json={
            "names_person": False,
            "normalized_address": "12 Main St",
            "kind": "landmark",
            "geocode": False,
        },
    )

    assert response.status_code == 422
    assert find_row(db_session, "12 MAIN ST") is None


def test_an_address_with_a_slash_and_an_apostrophe_round_trips(db_session, real_client):
    raw = "HANNAFORD'S - MAIN ST/ELM ST"
    add_entry(db_session, "1", location=raw)

    saved = real_client.patch(
        f"/api/addresses/{raw}",
        json={
            "names_person": False,
            "normalized_address": "Main St and Elm St",
            "geocode": False,
        },
    )

    assert saved.status_code == 200
    assert raws(real_client.get("/api/addresses"), "raw_address") == [raw]
    assert real_client.delete(f"/api/addresses/{raw}").status_code == 204
    assert find_row(db_session, raw) is None


def test_an_address_delete_hands_the_value_back(db_session, real_client):
    add_address(db_session, "12 MAIN ST", source="human", failed_attempts=1)

    assert real_client.delete("/api/addresses/12 MAIN ST").status_code == 204
    assert find_row(db_session, "12 MAIN ST") is None
    assert real_client.delete("/api/addresses/12 MAIN ST").status_code == 404


def test_patch_and_delete_need_the_admin_token(app, db_connection):
    anonymous = TestClient(app)

    assert (
        anonymous.patch(
            "/api/categories/X", json={"normalized_type": "Name"}
        ).status_code
        == 401
    )
    assert anonymous.delete("/api/categories/X").status_code == 401
    assert anonymous.delete("/api/addresses/X").status_code == 401


# --- the flag on a hand fix ---


def published(session, raw: str):
    return (
        session.execute(
            text(
                "SELECT pl.* FROM location_spellings s"
                " JOIN public_locations pl ON pl.location_id = s.location_id"
                " WHERE s.raw_address = :raw"
            ),
            {"raw": raw},
        )
        .mappings()
        .one()
    )


def fix_by_hand(client, **body):
    return client.patch(
        "/api/addresses/SPOT",
        json={"normalized_address": "Sample Spot", "lat": 43.64, "lng": -72.25, **body},
    )


@pytest.mark.parametrize(
    "body", [{}, {"names_person": None}, {"names_person": "false"}]
)
def test_a_hand_fix_that_does_not_state_the_flag_is_a_422_and_saves_nothing(
    db_session, real_client, body
):
    response = fix_by_hand(real_client, **body)

    assert response.status_code == 422
    assert find_row(db_session, "SPOT") is None


def test_a_hand_fix_cleared_of_naming_a_person_publishes_its_name_and_pin(
    db_session, real_client
):
    add_address(db_session, "SPOT", source="ai", names_person=True)

    fix_by_hand(real_client, names_person=False)

    row = published(db_session, "SPOT")
    assert (row["normalized_address"], row["lat"], row["lng"]) == (
        "Sample Spot",
        43.64,
        -72.25,
    )


@pytest.mark.parametrize("before", [None, False], ids=["new_row", "cleared_row"])
def test_a_hand_fix_that_names_a_person_publishes_neither_name_nor_pin(
    db_session, real_client, before
):
    if before is not None:
        add_address(db_session, "SPOT", source="ai", names_person=before)

    fix_by_hand(real_client, names_person=True)

    row = published(db_session, "SPOT")
    assert (row["normalized_address"], row["lat"], row["lng"]) == (None, None, None)


def test_a_hand_fix_does_not_release_a_held_location(db_session, real_client):
    add_address(
        db_session,
        "SPOT",
        normalized_address="Sample Spot",
        source="ai",
        privacy_hold=True,
    )

    fix_by_hand(real_client, names_person=False)

    row = published(db_session, "SPOT")
    assert (row["normalized_address"], row["lat"]) == (None, None)


def test_the_address_list_shows_the_flag_and_filters_unplaced_locations(
    db_session, real_client
):
    for case, raw in enumerate(["GAVE UP", "WAITING", "PLACED", "NO ROW"]):
        add_entry(db_session, str(case), location=raw)
    add_address(db_session, "GAVE UP", geocode_attempts=3, names_person=True)
    add_address(db_session, "WAITING", geocode_attempts=2, needs_review=True)
    add_address(db_session, "PLACED", geocode_attempts=3, lat=43.6, lng=-72.2)

    unplaced = real_client.get("/api/addresses?unplaced=true")
    others = real_client.get("/api/addresses?unplaced=false")

    assert raws(unplaced, "raw_address") == ["GAVE UP"]
    assert unplaced.json()["items"][0]["names_person"] is True
    assert sorted(raws(others, "raw_address")) == ["NO ROW", "PLACED", "WAITING"]


# --- naming a location ---


def name_it(client, raw: str, **body):
    return client.patch(
        f"/api/addresses/{raw}",
        json={"normalized_address": "Sample Spot", "names_person": False, **body},
    )


def test_naming_two_raw_texts_alike_puts_them_on_one_location(db_session, real_client):
    first = name_it(real_client, "SPOT", geocode=False)
    second = name_it(real_client, "SPOT AGAIN", geocode=False)

    assert (first.json()["spellings"], second.json()["spellings"]) == (1, 2)
    assert (
        the_row(db_session, "SPOT").location_id
        == the_row(db_session, "SPOT AGAIN").location_id
    )


def test_naming_a_raw_text_moves_it_and_leaves_its_old_location(
    db_session, real_client
):
    add_address(db_session, "SPOT", normalized_address="Old Spot", source="ai")

    name_it(real_client, "SPOT", geocode=False)

    assert the_row(db_session, "SPOT").name == "Sample Spot"
    names = db_session.execute(text("SELECT name FROM locations ORDER BY name"))
    assert names.scalars().all() == ["Old Spot", "Sample Spot"]


def test_a_flag_change_reaches_every_spelling(db_session, real_client):
    name_it(real_client, "SPOT", geocode=False)
    name_it(real_client, "SPOT AGAIN", geocode=False, names_person=True)

    assert the_row(db_session, "SPOT").names_person is True


@pytest.mark.parametrize(
    ("found", "expected"),
    [
        (GeocodeResult(43.7, -72.3, "approximate"), (43.7, "nominatim")),
        (None, (None, None)),
        (GeocodeUnavailable("429"), (None, None)),
    ],
    ids=["hit", "miss", "unavailable"],
)
def test_a_new_location_is_looked_up(db_session, real_client, found, expected):
    with patch("api.services.addresses.geocode") as lookup:
        if isinstance(found, Exception):
            lookup.side_effect = found
        else:
            lookup.return_value = found
        response = name_it(real_client, "SPOT")

    assert response.status_code == 200
    lookup.assert_called_once_with("Sample Spot, Lebanon, NH, USA", contact=ANY)
    row = the_row(db_session, "SPOT")
    assert (row.lat, row.geocoded_via) == expected


def test_a_lookup_never_replaces_a_pin_the_location_has(db_session, real_client):
    add_address(
        db_session,
        "SPOT",
        normalized_address="Sample Spot",
        lat=43.6,
        lng=-72.2,
        geocoded_via="research",
    )
    with patch("api.services.addresses.geocode") as lookup:
        name_it(real_client, "SPOT AGAIN")

    lookup.assert_not_called()
    assert the_row(db_session, "SPOT AGAIN").lat == 43.6


def test_typed_coordinates_replace_the_pin_and_its_references(db_session, real_client):
    add_address(
        db_session,
        "SPOT",
        normalized_address="Sample Spot",
        lat=43.6,
        lng=-72.2,
        geocoded_via="osm",
        osm_ref="way/1",
        geocode_source_url="https://example.com/p",
    )
    with patch("api.services.addresses.geocode") as lookup:
        name_it(real_client, "SPOT", lat=43.7, lng=-72.3)

    lookup.assert_not_called()
    row = the_row(db_session, "SPOT")
    assert (row.lat, row.geocoded_via, row.coordinate_precision) == (
        43.7,
        "manual",
        "exact",
    )
    assert (row.osm_ref, row.geocode_source_url) == (None, None)


def test_a_delete_hands_the_text_back_and_keeps_the_location(db_session, real_client):
    name_it(real_client, "SPOT", geocode=False)

    assert real_client.delete("/api/addresses/SPOT").status_code == 204

    count = db_session.execute(text("SELECT count(*) FROM locations"))
    assert count.scalar_one() == 1


@pytest.mark.parametrize(
    ("body", "flagged"),
    [({}, True), ({"spelling_names_person": False}, False)],
    ids=["left_out_keeps_it", "a_person_clears_it"],
)
def test_only_a_person_who_says_so_clears_a_spellings_flag(
    db_session, real_client, body, flagged
):
    add_address(
        db_session,
        "SPOT",
        normalized_address="Sample Spot",
        source="ai",
        needs_review=True,
        spelling_names_person=True,
    )

    name_it(real_client, "SPOT", geocode=False, **body)

    row = the_row(db_session, "SPOT")
    assert (row.spelling_names_person, row.names_person, row.needs_review) == (
        flagged,
        False,
        False,
    )


def test_the_address_list_shows_both_flags(db_session, real_client):
    add_entry(db_session, "1", location="SPOT")
    add_address(
        db_session, "SPOT", normalized_address="Sample Spot", spelling_names_person=True
    )

    [item] = real_client.get("/api/addresses").json()["items"]

    assert (item["names_person"], item["spelling_names_person"]) == (False, True)
