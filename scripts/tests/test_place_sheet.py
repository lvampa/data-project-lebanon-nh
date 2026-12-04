import csv
from datetime import date, datetime

import pytest
from postgres.models.location import Location, LocationSpelling
from postgres.models.log_entry import LogEntry
from postgres_testing.location_rows import add_row, the_row
from sqlalchemy import delete, select

from scripts.normalize import place_sheet

NOW = datetime(2026, 11, 20)
STREET_POINT = (43.6740, -72.2656)


def add_place(
    session, raw: str, normalized: str, calls: tuple[str, ...] = ("Alarm",), **columns
) -> None:
    values = {
        "kind": "place",
        "source": "ai",
        "street": "MOUNT SUPPORT RD",
        "lat": STREET_POINT[0],
        "lng": STREET_POINT[1],
        "coordinate_precision": "approximate",
        "geocoded_via": "nominatim",
        **columns,
    }
    add_row(session, raw, name=normalized, **values)
    for number, incident_type in enumerate(calls):
        session.add(
            LogEntry(
                case_number=f"{raw}-{number}",
                source_url="https://example.com/a.pdf",
                log_date=date(2026, 6, 1),
                location=raw,
                incident_type=incident_type,
                created_at=NOW,
                updated_at=NOW,
            )
        )
    session.commit()


def read(path) -> list[dict[str, str]]:
    with path.open() as handle:
        return list(csv.DictReader(handle))


def fill(path, **typed: tuple[str, ...]) -> None:
    """Fill lat and lng, and a source_url when given, for the rows named by `name`."""
    rows = read(path)
    for row in rows:
        if row["name"] in typed:
            row["lat"], row["lng"], *rest = typed[row["name"]]
            row["source_url"] = rest[0] if rest else ""
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=place_sheet.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def row_for(session, raw: str):
    return the_row(session, raw)


# --- export ---


def test_the_sheet_lists_approximate_places_busiest_first(db_session, tmp_path):
    add_place(db_session, "QUIET", "Quiet Shop, Mount Support Rd")
    add_place(
        db_session, "BUSY", "Busy Shop, Mount Support Rd", ("Alarm", "Welfare Check")
    )
    path = tmp_path / "sheet.csv"

    count = place_sheet.export_sheet(db_session, path)

    rows = read(path)
    assert count == 2
    assert [(r["name"], r["calls"]) for r in rows] == [
        ("Busy Shop", "2"),
        ("Quiet Shop", "1"),
    ]
    first = rows[0]
    assert first["street"] == "MOUNT SUPPORT RD"
    assert (first["current_lat"], first["current_lng"]) == ("43.674", "-72.2656")
    assert "mlat=43.674&mlon=-72.2656" in first["openstreetmap"]
    assert (first["lat"], first["lng"]) == ("", "")


def test_calls_count_everything_but_road_traffic(db_session, tmp_path):
    add_place(
        db_session,
        "SHOP",
        "Shop, Mount Support Rd",
        ("Alarm", "Motor Vehicle Stop", "MV Complaint", "Welfare Check"),
    )

    place_sheet.export_sheet(db_session, tmp_path / "sheet.csv")

    assert read(tmp_path / "sheet.csv")[0]["calls"] == "2"


def test_a_place_with_only_traffic_calls_is_not_listed(db_session, tmp_path):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd", ("Motor Vehicle Stop",))

    assert place_sheet.export_sheet(db_session, tmp_path / "sheet.csv") == 0


def test_calls_before_since_are_not_counted(db_session, tmp_path):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")

    count = place_sheet.export_sheet(
        db_session, tmp_path / "sheet.csv", date(2026, 7, 1)
    )

    assert count == 0


@pytest.mark.parametrize(
    "columns",
    [
        {"kind": "intersection", "normalized_address": "A St and B St"},
        {"source": "human"},
        {"coordinate_precision": "exact"},
    ],
    ids=["intersection", "human", "exact"],
)
def test_other_rows_are_not_listed(db_session, tmp_path, columns):
    normalized = columns.pop("normalized_address", "Shop, Mount Support Rd")
    add_place(db_session, "ROW", normalized, **columns)

    assert place_sheet.export_sheet(db_session, tmp_path / "sheet.csv") == 0


def test_a_bare_street_is_a_road_and_is_not_listed_but_a_house_address_is(
    db_session, tmp_path
):
    add_place(db_session, "ROAD", "Mount Support Rd")
    add_place(db_session, "HOUSE", "8 Commerce Ave", kind="address")

    place_sheet.export_sheet(db_session, tmp_path / "sheet.csv")

    assert [r["name"] for r in read(tmp_path / "sheet.csv")] == ["8 Commerce Ave"]


def test_text_that_could_run_as_a_formula_is_quoted_in_the_sheet(db_session, tmp_path):
    add_place(db_session, "ODD", "=CMD(), Mount Support Rd")

    place_sheet.export_sheet(db_session, tmp_path / "sheet.csv")

    [row] = read(tmp_path / "sheet.csv")
    assert row["name"] == "'=CMD()"
    assert row["current_lng"] == "-72.2656"


# --- import ---


def test_a_filled_row_places_the_location_for_every_spelling(db_session, tmp_path):
    add_place(db_session, "SHOP A", "Shop, Mount Support Rd")
    add_place(db_session, "SHOP B", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, Shop=("43.6700", "-72.2600"))

    result = place_sheet.import_sheet(db_session, path)

    assert (result.changed_places, result.rejected) == (1, [])
    for raw in ("SHOP A", "SHOP B"):
        row = row_for(db_session, raw)
        assert (row.lat, row.lng) == (43.67, -72.26)
        assert (row.geocoded_via, row.coordinate_precision) == ("manual", "exact")
        assert (row.source, row.osm_ref) == ("ai", None)


def test_blank_rows_are_skipped_and_counted(db_session, tmp_path):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)

    result = place_sheet.import_sheet(db_session, path)

    assert (result.blank, result.changed_places) == (1, 0)
    assert row_for(db_session, "SHOP").source == "ai"


@pytest.mark.parametrize(
    ("lat", "lng", "why"),
    [
        ("43.67", "", "both be numbers"),
        ("north", "-72.26", "both be numbers"),
        ("43.2081", "-71.5376", "outside Lebanon"),
        ("0", "0", "outside Lebanon"),
    ],
)
def test_a_bad_row_is_rejected_with_its_line_and_changes_nothing(
    db_session, tmp_path, lat, lng, why
):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, Shop=(lat, lng))

    result = place_sheet.import_sheet(db_session, path)

    [(line, reason)] = result.rejected
    assert line == 2 and why in reason
    row = row_for(db_session, "SHOP")
    assert (row.lat, row.source) == (STREET_POINT[0], "ai")


def test_a_persons_location_is_never_overwritten(db_session, tmp_path):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, Shop=("43.6700", "-72.2600"))
    location = db_session.get(Location, row_for(db_session, "SHOP").location_id)
    location.names_person_set_by = "person"
    db_session.commit()

    result = place_sheet.import_sheet(db_session, path)

    assert result.changed_places == 0
    assert row_for(db_session, "SHOP").lat == STREET_POINT[0]


def test_a_row_the_geocode_job_moved_since_the_export_is_left_alone(
    db_session, tmp_path
):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, Shop=("43.6700", "-72.2600"))
    moved = db_session.get(Location, row_for(db_session, "SHOP").location_id)
    moved.lat, moved.coordinate_precision = 43.65, "exact"
    db_session.commit()

    result = place_sheet.import_sheet(db_session, path)

    assert result.changed_places == 0
    assert "nothing was changed" in result.rejected[0][1]
    assert row_for(db_session, "SHOP").lat == 43.65


def test_a_quoted_address_still_matches_after_the_round_trip(db_session, tmp_path):
    add_place(db_session, "ODD", "=CMD(), Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, **{"'=CMD()": ("43.6700", "-72.2600")})

    result = place_sheet.import_sheet(db_session, path)

    assert result.changed_places == 1


# --- the command ---


def test_main_exports_then_imports_and_reports(db_session, tmp_path, capsys):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"

    assert place_sheet.main(["export", str(path)]) == 0
    fill(path, Shop=("43.6700", "-72.2600"))
    assert place_sheet.main(["import", str(path)]) == 0

    out = capsys.readouterr().out
    assert "Wrote 1 places" in out
    assert "1 places set by hand, 0 blank rows skipped, 0 rejected." in out


def test_main_import_returns_1_when_a_row_is_rejected(db_session, tmp_path, capsys):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.main(["export", str(path)])
    fill(path, Shop=("0", "0"))

    assert place_sheet.main(["import", str(path)]) == 1
    assert "line 2" in capsys.readouterr().out


# --- research pins: a spot found on a page, with its link ---

PAGE = "https://example.com/quarry-hill-town-houses"


def test_a_row_with_a_source_url_is_a_research_pin_and_keeps_its_owner(
    db_session, tmp_path
):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, Shop=("43.6700", "-72.2600", PAGE))

    result = place_sheet.import_sheet(db_session, path)

    assert (result.changed_places, result.rejected) == (1, [])
    row = row_for(db_session, "SHOP")
    assert (row.lat, row.lng) == (43.67, -72.26)
    assert (row.geocoded_via, row.coordinate_precision) == ("research", "exact")
    assert (row.geocode_source_url, row.osm_ref) == (PAGE, None)
    # Nobody checked it, so it is still the AI's row.
    assert (row.source, row.needs_review) == ("ai", False)


def test_a_researched_row_keeps_an_existing_review_mark(db_session, tmp_path):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd", needs_review=True)
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, Shop=("43.6700", "-72.2600", PAGE))

    place_sheet.import_sheet(db_session, path)

    assert row_for(db_session, "SHOP").needs_review is True


def test_a_row_without_a_source_url_is_a_manual_pin(db_session, tmp_path):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, Shop=("43.6700", "-72.2600"))

    place_sheet.import_sheet(db_session, path)

    row = row_for(db_session, "SHOP")
    assert (row.geocoded_via, row.geocode_source_url) == ("manual", None)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/a",
        "javascript:alert(1)",
        "example.com/page",
        "http://",
        "'=HYPERLINK(1)",
        "=HYPERLINK(1)",
        "not a link",
    ],
)
def test_a_source_url_that_is_not_a_web_link_is_rejected_and_changes_nothing(
    db_session, tmp_path, url
):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, Shop=("43.6700", "-72.2600", url))

    result = place_sheet.import_sheet(db_session, path)

    [(line, reason)] = result.rejected
    assert line == 2 and "http or https" in reason
    row = row_for(db_session, "SHOP")
    assert (row.lat, row.geocoded_via) == (STREET_POINT[0], "nominatim")


def test_the_sheet_has_a_blank_source_url_column(db_session, tmp_path):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")

    place_sheet.export_sheet(db_session, tmp_path / "sheet.csv")

    assert read(tmp_path / "sheet.csv")[0]["source_url"] == ""


def test_a_sheet_without_the_source_url_column_still_imports(db_session, tmp_path):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd")
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, Shop=("43.6700", "-72.2600"))
    rows = [{k: v for k, v in r.items() if k != "source_url"} for r in read(path)]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    assert place_sheet.import_sheet(db_session, path).changed_places == 1
    assert row_for(db_session, "SHOP").geocoded_via == "manual"


@pytest.mark.parametrize("flagged", [True, False])
def test_a_hand_placement_leaves_the_flag_as_it_was(db_session, tmp_path, flagged):
    add_place(db_session, "SHOP", "Shop, Mount Support Rd", names_person=flagged)
    path = tmp_path / "sheet.csv"
    place_sheet.export_sheet(db_session, path)
    fill(path, Shop=("43.6700", "-72.2600"))

    place_sheet.import_sheet(db_session, path)

    row = row_for(db_session, "SHOP")
    assert (row.names_person, row.names_person_set_by) == (flagged, "ai")


# --- keeping pins across a reset ---


def add_pinned(session, raw: str, name: str, via: str, **columns) -> None:
    add_place(
        session,
        raw,
        name,
        geocoded_via=via,
        coordinate_precision="exact",
        **columns,
    )


def wipe(session) -> None:
    session.execute(delete(LocationSpelling))
    session.execute(delete(Location))
    session.commit()


def test_keep_writes_only_the_pins_a_person_or_research_placed(db_session, tmp_path):
    add_pinned(db_session, "A", "Hand Spot", "manual")
    add_pinned(db_session, "B", "Found Spot", "research", geocode_source_url=PAGE)
    add_pinned(db_session, "C", "Looked Up Spot", "nominatim")
    path = tmp_path / "pins.csv"

    assert place_sheet.keep_hand_work(db_session, path) == (2, 0)

    assert [r["name"] for r in read(path)] == ["Found Spot", "Hand Spot"]


def test_restore_puts_every_kept_pin_back_after_a_reset(db_session, tmp_path):
    add_pinned(db_session, "A", "Hand Spot", "manual", names_person=True)
    add_pinned(db_session, "B", "=CMD Spot", "research", geocode_source_url=PAGE)
    path = tmp_path / "pins.csv"
    place_sheet.keep_hand_work(db_session, path)
    wipe(db_session)

    assert place_sheet.restore_hand_work(db_session, path) == place_sheet.Restored(
        2, 2, 0, 0
    )

    restored = {row.name: row for row in db_session.scalars(select(Location)).all()}
    hand, found = restored["Hand Spot"], restored["=CMD Spot"]
    assert (hand.lat, hand.geocoded_via, hand.names_person) == (
        STREET_POINT[0],
        "manual",
        True,
    )
    assert (found.geocode_source_url, found.names_person) == (PAGE, False)


def test_restore_can_set_a_flag_but_never_clear_one(db_session, tmp_path):
    add_pinned(db_session, "A", "Hand Spot", "manual", source="human")
    path = tmp_path / "pins.csv"
    place_sheet.keep_hand_work(db_session, path)
    location = db_session.scalars(select(Location)).one()
    location.names_person = True
    db_session.commit()

    place_sheet.restore_hand_work(db_session, path)

    db_session.expire_all()
    assert (location.names_person, location.names_person_set_by) == (True, "person")


def test_restore_fails_when_two_pins_land_on_one_place(db_session, tmp_path, capsys):
    add_pinned(db_session, "A", "Hand Spot", "manual")
    path = tmp_path / "pins.csv"
    place_sheet.keep_hand_work(db_session, path)
    [row] = read(path)
    with path.open("a", newline="") as handle:
        csv.DictWriter(handle, fieldnames=list(row)).writerow({**row, "lat": "43.6"})

    assert place_sheet.main(["restore", str(path)]) == 1
    assert "2 pins in the file, 1 on their places." in capsys.readouterr().out


def test_a_persons_not_a_person_decision_survives_a_reset(db_session, tmp_path):
    add_place(
        db_session,
        "ZZ RAW",
        "Marlow's House",
        source="human",
        geocoded_via="nominatim",
        coordinate_precision="exact",
    )
    add_row(db_session, "ZZ OTHER", name="Marlow's House", source="ai")
    path = tmp_path / "kept.csv"
    assert place_sheet.keep_hand_work(db_session, path) == (0, 1)
    wipe(db_session)

    done = place_sheet.restore_hand_work(db_session, path)

    assert (done.decisions, done.decisions_carried, done.complete) == (1, 1, True)
    row = row_for(db_session, "ZZ RAW")
    assert (row.source, row.spelling_names_person, row.names_person) == (
        "human",
        False,
        False,
    )
    assert (row.lat, row.names_person_set_by) == (STREET_POINT[0], "person")


def test_a_restored_decision_replaces_a_flag_an_answer_gave_that_text(
    db_session, tmp_path
):
    add_place(db_session, "ZZ RAW", "Marlow's House", source="human")
    path = tmp_path / "kept.csv"
    place_sheet.keep_hand_work(db_session, path)
    wipe(db_session)
    add_row(db_session, "ZZ RAW", name="Marlow's House", spelling_names_person=True)

    assert place_sheet.restore_hand_work(db_session, path).complete

    row = row_for(db_session, "ZZ RAW")
    assert (row.source, row.spelling_names_person) == ("human", False)


def test_a_kept_flag_that_is_not_a_persons_can_only_be_set(db_session, tmp_path):
    add_place(db_session, "ZZ RAW", "Zz Unknown", source="human")
    path = tmp_path / "kept.csv"
    place_sheet.keep_hand_work(db_session, path)
    [row] = read(path)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(
            {
                **row,
                "source": "ai",
                "spelling_names_person": "True",
                "needs_review": "True",
            }
        )
    wipe(db_session)

    assert place_sheet.restore_hand_work(db_session, path).complete

    kept = row_for(db_session, "ZZ RAW")
    assert (kept.source, kept.spelling_names_person, kept.needs_review) == (
        "ai",
        True,
        True,
    )
