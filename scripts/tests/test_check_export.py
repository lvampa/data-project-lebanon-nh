"""The export checks, on small folders and the real test database."""

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from postgres.models.log_entry import LogEntry
from postgres_testing.location_rows import add_row
from sqlalchemy import text

from scripts import privacy_holds
from scripts.check_export import (
    PRICE_SERIES,
    check_coverage,
    check_elections,
    check_files,
    check_flagged_entries,
    check_links,
    check_officials_capacity,
    check_person_text,
    check_price_index,
    check_prompt_versions,
    check_properties,
)
from scripts.normalize.prompts import (
    LOCATION_PROMPT_VERSION,
    MIN_PRIVACY_LOCATION_PROMPT,
)

NOW = datetime(2026, 11, 24)
PARCEL = {"mblu": "00/00/000//", "location": "1 Example St"}
PLACE = "ZZ Placeholder Person Lane 99"


def write(export: Path, name: str, data: object) -> None:
    path = export / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def official(**changes: object) -> dict[str, object]:
    base: dict[str, object] = {
        "body": "City Council",
        "seat": "Ward 1",
        "holder": "Pat Example",
        "term_ends": "2027-03",
        "how": "elected",
        "race": None,
    }
    return base | changes


def valid_elections() -> dict[str, object]:
    ring = [[0, 0], [1, 0], [1, 1], [0, 0]]
    ward = {"checklist": 3000, "ballots": 300}
    return {
        "elections": [
            {"date": "2024-03-12", "kind": "city", "wards": [ward, ward, ward]},
            {"date": "2024-09-10", "kind": "primary", "missing": "Zero counts."},
        ],
        "wards": {"1": ring, "2": ring, "3": ring},
        "population": {
            "years": [2024, 2025],
            "places": [{"name": "Lebanon", "values": [15316, 15481]}],
        },
        "officials": {"as_of": "2026-12-07", "officials": [official()]},
    }


@pytest.fixture(autouse=True)
def street_list(monkeypatch):
    monkeypatch.setattr(
        privacy_holds, "load_street_list", lambda session: ["PLACEHOLDER LANE"]
    )


def activity(*entries: tuple[int, str | None]) -> dict[str, object]:
    """activity.json with one pin, and an entry per (minute, officer)."""
    officers = [officer for _, officer in entries]
    zeros = [0] * len(entries)
    return {
        "since": "2026-01-01",
        "pins": ["main-st"],
        "lookups": {
            "category": ["premises"],
            "type": ["Other"],
            "disposition": [None],
            "source": [None],
            "officer": officers,
        },
        "columns": {
            "pin": zeros,
            "minute": [minute for minute, _ in entries],
            "category": zeros,
            "type": zeros,
            "disposition": zeros,
            "source": zeros,
            "officer": list(range(len(entries))),
        },
    }


def price_summary(*ids: str, **changes: object) -> dict[str, Any]:
    series = [{"id": name, "years": [{"year": 2025, "index": 100}]} for name in ids]
    return {"price_index": series, "sales_through": "2026-11-02"} | changes


@pytest.fixture
def export(tmp_path: Path) -> Path:
    write(tmp_path, "activity.json", activity())
    write(tmp_path, "staff.json", [])
    write(tmp_path, "properties/index.json", [PARCEL])
    write(tmp_path, "properties/00-00-000--.json", {"mailing": None})
    write(tmp_path, "properties/summary.json", price_summary(*PRICE_SERIES))
    write(tmp_path, "properties/owners.json", [])
    write(tmp_path, "properties/zones.json", {"stub": True, "zones": []})
    write(tmp_path, "elections.json", valid_elections())
    write(tmp_path, "meetings.json", {"boards": [], "meetings": []})
    write(tmp_path, "stats.json", {"total": 100, "mapped_total": 90})
    write(tmp_path, "addresses.json", [{"id": "main-st"}])
    write(tmp_path, "places/main-st.json", {})
    return tmp_path


@pytest.mark.parametrize("owner", [{}, {"kind": None}, {"kind": "person"}])
def test_an_owner_with_no_kind_fails_without_printing_it(export, owner):
    owners = [{"name": "Pat Example", **owner}, {"name": "Co LLC", "kind": "company"}]
    write(export, "properties/owners.json", owners)

    problems = check_properties(export)

    assert problems == ["1 owners in properties/owners.json have no kind"]


def test_owners_are_checked_when_the_index_is_empty(export):
    write(export, "properties/index.json", [])
    write(export, "properties/owners.json", [{"name": "Pat Example"}])

    problems = check_properties(export)

    assert problems == [
        "1 owners in properties/owners.json have no kind",
        "properties/index.json has no parcels",
    ]


@pytest.mark.parametrize("owners", [{}, {"kind": "company"}, "Pat Example", None])
def test_an_owners_file_that_is_not_a_list_fails_without_printing_it(export, owners):
    write(export, "properties/owners.json", owners)

    assert check_properties(export) == ["properties/owners.json is not a list"]


def test_an_owner_that_is_not_an_object_has_no_kind(export):
    write(export, "properties/owners.json", ["Pat Example"])

    problems = check_properties(export)

    assert problems == ["1 owners in properties/owners.json have no kind"]


def add_location(session, raw: str, **columns) -> None:
    """A spelling of `raw`, on a location when it has a normalized address."""
    if name := columns.pop("normalized_address", None):
        columns["name"] = name
    elif columns.keys() - {"source", "prompt_version"}:
        columns["name"] = f"Unnamed {raw}"
    add_row(session, raw, **columns)


def test_a_complete_export_passes_the_file_checks(export):
    assert check_files(export) == []
    assert check_coverage(export) == []


def test_a_missing_file_is_named(export):
    (export / "staff.json").unlink()
    assert check_files(export) == ["staff.json is missing"]


def test_a_pin_without_a_card_is_counted(export):
    write(export, "addresses.json", [{"id": "main-st"}, {"id": "gone"}])
    assert check_files(export) == ["1 places have no card file"]


def test_coverage_below_the_floor_fails(export):
    write(export, "stats.json", {"total": 100, "mapped_total": 84})
    assert "below 85%" in check_coverage(export)[0]


def test_an_export_with_no_entries_fails(export):
    write(export, "stats.json", {"total": 0, "mapped_total": 0})
    assert check_coverage(export) == ["stats.json counts no entries"]


def test_a_flagged_person_location_in_the_export_fails_without_printing_it(
    export, db_session
):
    add_location(db_session, PLACE.upper(), normalized_address=PLACE, names_person=True)
    write(export, "places/main-st.json", {"calls": [{"location": PLACE.lower()}]})

    problems = check_person_text(export, db_session)

    assert problems == ["1 flagged person locations appear in the export"]
    assert PLACE not in " ".join(problems)


def test_a_plain_address_may_appear_even_when_a_flagged_row_has_it(export, db_session):
    add_location(
        db_session,
        "RAW ONE",
        normalized_address="12 Placeholder Lane",
        names_person=True,
    )
    write(
        export, "places/main-st.json", {"calls": [{"location": "12 Placeholder Lane"}]}
    )
    assert check_person_text(export, db_session) == []


def test_a_text_whose_rows_were_all_handled_may_appear(export, db_session):
    add_location(
        db_session,
        "RAW ONE",
        normalized_address=PLACE,
        names_person=True,
        privacy_hold=True,
        privacy_released_at=NOW,
    )
    write(export, "places/main-st.json", {"calls": [{"location": PLACE}]})
    assert check_person_text(export, db_session) == []


def test_every_spelling_of_a_flagged_location_is_scanned(export, db_session):
    add_location(
        db_session,
        "RAW ONE",
        normalized_address=PLACE,
        names_person=True,
        privacy_hold=True,
        privacy_released_at=NOW,
    )
    add_location(db_session, "ZZ OTHER SPELLING", normalized_address=PLACE)
    write(export, "places/main-st.json", {"calls": [{"location": "ZZ Other Spelling"}]})

    assert check_person_text(export, db_session) == [
        "1 flagged person locations appear in the export"
    ]


def test_a_flagged_rows_raw_text_in_the_export_fails_even_when_the_text_is_plain(
    export, db_session
):
    raw = "12 PLACEHOLDER LANE ZZ"
    add_location(
        db_session, raw, normalized_address="12 Placeholder Lane", names_person=True
    )
    write(export, "places/main-st.json", {"calls": [{"location": raw}]})
    assert check_person_text(export, db_session) == [
        "1 flagged person locations appear in the export"
    ]


def test_text_written_with_a_json_escape_is_still_found(export, db_session):
    name = "ZZ Person \u00e9 Lane 99"
    add_location(db_session, name, normalized_address=PLACE, names_person=True)
    (export / "places/main-st.json").write_text(
        '{"calls": [{"location": "ZZ Person \\u00e9 Lane 99"}]}'
    )
    assert check_person_text(export, db_session) == [
        "1 flagged person locations appear in the export"
    ]


def test_a_held_rows_text_in_the_export_still_fails(export, db_session):
    add_location(
        db_session,
        PLACE,
        normalized_address=PLACE,
        names_person=True,
        privacy_hold=True,
    )
    write(export, "places/main-st.json", {"calls": [{"location": PLACE}]})
    assert check_person_text(export, db_session) == [
        "1 flagged person locations appear in the export"
    ]


def test_a_parcel_address_equal_to_a_flagged_location_is_not_a_leak(export, db_session):
    add_location(db_session, PLACE, normalized_address=PLACE, names_person=True)
    write(export, "properties/00-00-000--.json", {"location": PLACE})
    assert check_person_text(export, db_session) == []


def test_a_flagged_location_that_is_not_in_the_export_passes(export, db_session):
    add_location(db_session, PLACE, normalized_address=PLACE, names_person=True)
    assert check_person_text(export, db_session) == []


def test_the_street_of_a_flagged_location_may_appear(export, db_session):
    add_location(
        db_session,
        "Person Lane 99",
        normalized_address="Person Lane 99",
        street="Person Lane 99",
        names_person=True,
    )
    write(export, "places/main-st.json", {"calls": [{"location": "Person Lane 99"}]})
    assert check_person_text(export, db_session) == []


def test_a_short_flagged_text_is_not_scanned(export, db_session):
    add_location(db_session, "Elm St", normalized_address="Elm St", names_person=True)
    write(export, "places/main-st.json", {"calls": [{"location": "Elm St"}]})
    assert check_person_text(export, db_session) == []


@pytest.mark.parametrize(
    "version", ["location-1", "location-1+streets-abc", None, "odd"]
)
def test_an_ai_location_without_the_person_flag_fails(db_session, version):
    add_location(
        db_session,
        "a",
        normalized_address="1 A St",
        source="ai",
        prompt_version=version,
    )
    assert check_prompt_versions(db_session) == [
        "1 AI locations are on a prompt without the person flag"
    ]


def test_an_ai_location_on_the_first_flagged_prompt_passes(db_session):
    add_location(
        db_session,
        "a",
        normalized_address="1 A St",
        source="ai",
        prompt_version=f"location-{MIN_PRIVACY_LOCATION_PROMPT}+streets-abc",
    )
    assert check_prompt_versions(db_session) == []


def test_the_privacy_minimum_is_not_newer_than_the_current_prompt():
    assert int(LOCATION_PROMPT_VERSION.split("-")[1]) >= MIN_PRIVACY_LOCATION_PROMPT


def test_current_ai_and_rule_locations_pass(db_session):
    add_location(
        db_session,
        "a",
        normalized_address="1 A St",
        source="ai",
        prompt_version=f"{LOCATION_PROMPT_VERSION}+streets-abc",
    )
    add_location(
        db_session,
        "b",
        normalized_address="2 B St",
        source="rule",
        prompt_version="rules-3",
    )
    assert check_prompt_versions(db_session) == []


# --- links ---


@pytest.mark.parametrize(
    ("field", "url"),
    [
        ("source_url", "https://www.lebanonnh.gov/DocumentCenter/View/1/log.pdf"),
        ("detail_url", "https://gis.vgsi.com/lebanonnh/Parcel.aspx?pid=1"),
        ("url", "https://www.lebanonnh.gov/DocumentCenter/View/23054"),
        ("record_url", "https://gis.vgsi.com/lebanonnh/Parcel.aspx?pid=1"),
    ],
)
def test_a_link_to_an_expected_https_host_passes(export, field, url):
    write(export, "places/main-st.json", {"calls": [{field: url}]})
    assert check_links(export) == []


@pytest.mark.parametrize(
    "url",
    [
        "http://www.lebanonnh.gov/log.pdf",
        "https://evil.example.test/log.pdf",
        "javascript:alert(1)",
        "https://www.lebanonnh.gov.evil.example.test/log.pdf",
        "//www.lebanonnh.gov/log.pdf",
        "",
        7,
    ],
)
def test_any_other_link_fails(export, url):
    write(export, "places/main-st.json", {"calls": [{"source_url": url}]})
    assert check_links(export) == ["1 links are not https on an expected host"]


def test_a_parcel_link_to_another_host_fails(export):
    write(
        export,
        "properties/00-00-000--.json",
        {"record_url": "https://evil.example.test/1"},
    )
    assert check_links(export) == ["1 links are not https on an expected host"]


def test_a_missing_link_is_not_a_failure(export):
    write(export, "places/main-st.json", {"calls": [{"source_url": None}]})
    assert check_links(export) == []


def test_a_valid_elections_file_passes(export):
    assert check_elections(export) == []


def test_an_election_with_neither_counts_nor_a_reason_is_counted(export):
    data = valid_elections()
    data["elections"].append({"date": "2025-03-11", "kind": "city"})  # type: ignore[union-attr]
    write(export, "elections.json", data)

    assert check_elections(export) == [
        "1 elections have neither three ward counts nor a reason"
    ]


def test_an_election_with_a_zero_checklist_and_no_reason_fails(export):
    data = valid_elections()
    zero = {"checklist": 0, "ballots": 0}
    data["elections"][0]["wards"] = [zero, zero, zero]  # type: ignore[index]
    write(export, "elections.json", data)

    assert "1 elections have neither" in check_elections(export)[0]


def test_a_missing_ward_outline_fails(export):
    data = valid_elections()
    del data["wards"]["3"]  # type: ignore[attr-defined]
    write(export, "elections.json", data)

    assert check_elections(export) == [
        "elections.json does not have an outline for each of 3 wards"
    ]


def test_a_population_series_of_the_wrong_length_fails(export):
    data = valid_elections()
    data["population"]["places"][0]["values"] = [1]  # type: ignore[index]
    write(export, "elections.json", data)

    assert check_elections(export) == ["a population series does not match the years"]


def test_an_export_with_no_population_fails(export):
    data = valid_elections()
    data["population"] = {"years": [], "places": []}
    write(export, "elections.json", data)

    assert check_elections(export) == ["elections.json has no population series"]


def test_a_missing_elections_file_is_named(export):
    (export / "elections.json").unlink()

    assert check_files(export) == ["elections.json is missing"]


# --- entries whose own text names a person ---


# 1 June 2026 at midnight, in minutes from the first day of `activity`.
JUNE_FIRST = 151 * 24 * 60


def add_entry(session, case: str, location: str, **columns) -> None:
    session.add(
        LogEntry(
            case_number=case,
            source_url="https://example.com/a.pdf",
            log_date=date(2026, 6, 1),
            location=location,
            created_at=NOW,
            updated_at=NOW,
            **columns,
        )
    )
    session.commit()


def add_flagged_entry(session, case: str, **columns) -> None:
    add_location(
        session,
        "ZZ PERSON TEXT",
        normalized_address="12 Placeholder Lane",
        spelling_names_person=True,
    )
    add_entry(session, case, "ZZ PERSON TEXT", **columns)


def test_a_flagged_spellings_entry_with_no_location_passes(export, db_session):
    add_flagged_entry(db_session, "26-1")
    write(export, "places/main-st.json", {"calls": [{"case_number": "26-2"}]})

    assert check_flagged_entries(export, db_session) == []


def test_a_flagged_spellings_entry_on_a_place_card_fails_with_a_count(
    export, db_session
):
    add_flagged_entry(db_session, "26-1")
    write(export, "places/main-st.json", {"calls": [{"case_number": "26-1"}]})

    assert check_flagged_entries(export, db_session) == [
        "1 entries that name a person are shown at a location"
    ]


@pytest.mark.parametrize(
    ("reported_at", "minute"),
    [
        (None, JUNE_FIRST),
        (datetime(2026, 6, 1, 9, 30, 45), JUNE_FIRST + 9 * 60 + 30),
    ],
    ids=["log_day", "report_time"],
)
def test_a_flagged_spellings_entry_on_a_pin_fails_with_a_count(
    export, db_session, reported_at, minute
):
    add_flagged_entry(db_session, "26-1", reported_at=reported_at, officer="A. One")
    write(export, "activity.json", activity((minute, "A. One")))

    assert check_flagged_entries(export, db_session) == [
        "1 entries that name a person are on a pin"
    ]


def test_an_unflagged_entry_that_looks_like_a_flagged_one_may_be_on_a_pin(
    export, db_session
):
    add_flagged_entry(db_session, "26-1")
    add_location(db_session, "MAIN ST", normalized_address="Main St")
    add_entry(db_session, "26-2", "MAIN ST")
    write(export, "activity.json", activity((JUNE_FIRST, None)))
    assert check_flagged_entries(export, db_session) == []

    write(export, "activity.json", activity((JUNE_FIRST, None), (JUNE_FIRST, None)))
    assert check_flagged_entries(export, db_session) == [
        "1 entries that name a person are on a pin"
    ]


def test_a_view_that_gave_a_flagged_entry_a_location_fails(export, db_session):
    add_flagged_entry(db_session, "26-1")
    # The view as it was before the rule, so the check does not trust the export alone.
    db_session.execute(
        text(
            "CREATE OR REPLACE VIEW public_log_entries AS"
            " SELECT le.id, le.case_number, le.source_url, le.log_date, le.reported_at,"
            " le.call_source, ''::text AS category, ''::text AS incident_type,"
            " false AS is_traffic, le.disposition, le.officer, le.reference_number,"
            " le.dispatched_at, le.arrived_at, le.cleared_at, le.parse_error,"
            " s.location_id, 'Main St'::text AS location"
            " FROM log_entries le"
            " JOIN location_spellings s ON s.raw_address = le.location"
        )
    )

    assert check_flagged_entries(export, db_session) == [
        "1 entries that name a person have a public location"
    ]


def test_a_flagged_spellings_raw_text_is_scanned(export, db_session):
    add_flagged_entry(db_session, "26-1")
    write(export, "places/main-st.json", {"calls": [{"location": "zz person text"}]})

    assert check_person_text(export, db_session) == [
        "1 flagged person locations appear in the export"
    ]


def test_an_unflagged_entry_with_no_location_explains_no_pin_entry(export, db_session):
    add_flagged_entry(db_session, "26-1")
    add_location(db_session, "NOWHERE")
    add_entry(db_session, "26-2", "NOWHERE")
    write(export, "activity.json", activity((JUNE_FIRST, None)))

    assert check_flagged_entries(export, db_session) == [
        "1 entries that name a person are on a pin"
    ]


def test_a_pin_entry_that_matches_no_log_entry_fails(export, db_session):
    add_flagged_entry(db_session, "26-1")
    write(export, "activity.json", activity((JUNE_FIRST + 1, None)))

    assert check_flagged_entries(export, db_session) == [
        "1 pin entries match no log entry"
    ]


# --- elections: questions and officials ---


def write_questions(export: Path, *questions: dict[str, object]) -> None:
    data = valid_elections()
    data["elections"][0]["questions"] = list(questions)  # type: ignore[index]
    write(export, "elections.json", data)


def question(**fields: object) -> dict[str, object]:
    base: dict[str, object] = {"name": "ARTICLE 2", "text": None, "threshold": None}
    return base | fields


def test_a_question_with_wording_a_source_and_ai_text_passes(export):
    write_questions(
        export,
        question(
            text="Article 02 ...",
            ai_summary="A summary.",
            threshold=0.5,
            threshold_source="ballot",
            body="school",
            source={
                "url": "https://www.lebanonnh.gov/DocumentCenter/View/1",
                "page": 1,
            },
        ),
    )

    assert check_elections(export) == []


def test_ai_text_without_the_ballot_wording_fails(export):
    write_questions(export, question(ai_summary="A summary."))

    assert check_elections(export) == [
        "1 questions have AI wording but no ballot wording"
    ]


def test_wording_without_a_source_fails(export):
    write_questions(export, question(text="Article 02 ..."))

    assert check_elections(export) == ["1 questions have wording but no ballot link"]


def test_a_threshold_with_no_source_fails(export):
    write_questions(export, question(threshold=0.5))

    assert check_elections(export) == ["1 questions have a threshold with no source"]


def test_a_question_source_on_another_host_fails_the_link_check(export):
    write_questions(
        export,
        question(
            text="x", source={"url": "https://evil.example.test/ballot.pdf", "page": 1}
        ),
    )

    assert check_links(export) == ["1 links are not https on an expected host"]


def test_an_export_with_no_officials_block_still_passes(export):
    data = valid_elections()
    del data["officials"]
    write(export, "elections.json", data)

    assert check_elections(export) == []


def test_a_vacant_or_appointed_official_is_not_in_the_schema(export):
    data = valid_elections()
    data["officials"] = {  # type: ignore[index]
        "as_of": "2026-12-07",
        "officials": [official(how="vacant"), official(how="appointed")],
    }
    write(export, "elections.json", data)

    assert check_elections(export) == [
        "2 officials have an unknown body or way of getting the seat"
    ]


def test_an_elected_official_with_no_name_fails(export):
    data = valid_elections()
    data["officials"] = {"as_of": "2026-12-07", "officials": [official(holder=None)]}  # type: ignore[index]
    write(export, "elections.json", data)

    assert check_elections(export) == ["1 elected officials have no name"]


def test_a_write_in_seat_may_have_no_name(export):
    data = valid_elections()
    vacant = official(holder=None, how="write-in")
    data["officials"] = {"as_of": "2026-12-07", "officials": [vacant]}  # type: ignore[index]
    write(export, "elections.json", data)

    assert check_elections(export) == []


def test_a_seat_over_its_office_size_is_a_warning_naming_the_office(export):
    seat = "Ward 3 Supervisor of the Checklist"
    holders = [
        official(body="Ward officers", seat=seat, holder=f"P{n}") for n in range(4)
    ]
    data = valid_elections()
    data["officials"] = {  # type: ignore[index]
        "as_of": "2026-12-07",
        "officials": holders,
        "seat_sizes": [{"body": "Ward officers", "seat": seat, "size": 3}],
    }
    write(export, "elections.json", data)

    assert check_officials_capacity(export) == [
        f"Ward officers, {seat}: 4 holders listed for 3 seats"
    ]
    assert check_elections(export) == []


def test_a_seat_at_its_size_has_no_warning(export):
    data = valid_elections()
    data["officials"] = {  # type: ignore[index]
        "as_of": "2026-12-07",
        "officials": [official()],
        "seat_sizes": [{"body": "City Council", "seat": "Ward 1", "size": 2}],
    }
    write(export, "elections.json", data)

    assert check_officials_capacity(export) == []


def test_no_officials_block_means_no_capacity_warning(export):
    data = valid_elections()
    del data["officials"]
    write(export, "elections.json", data)

    assert check_officials_capacity(export) == []


def test_main_prints_a_capacity_warning_and_still_exits_zero(
    export, db_session, capsys
):
    from scripts import check_export

    data = valid_elections()
    holders = [official(seat="Ward 1", holder=f"P{n}") for n in range(3)]
    data["officials"] = {  # type: ignore[index]
        "as_of": "2026-12-07",
        "officials": holders,
        "seat_sizes": [{"body": "City Council", "seat": "Ward 1", "size": 2}],
    }
    write(export, "elections.json", data)

    status = check_export.main([str(export)])

    assert status == 0
    assert "warning: City Council, Ward 1: 3 holders listed for 2 seats" in (
        capsys.readouterr().err
    )


# --- properties ---


def test_an_index_with_a_file_per_parcel_passes(export):
    write(export, "properties/index.json", [PARCEL])
    write(
        export,
        "properties/00-00-000--.json",
        {"mailing": {"in_town": True, "state": "NH"}},
    )
    assert check_properties(export) == []


def test_an_empty_index_fails(export):
    write(export, "properties/index.json", [])
    assert check_properties(export) == ["properties/index.json has no parcels"]


def test_a_parcel_in_the_index_with_no_file_is_counted(export):
    (export / "properties" / "00-00-000--.json").unlink()
    assert check_properties(export) == ["1 parcels in the index have no file"]


def test_a_mailing_address_with_a_street_fails_without_printing_it(export):
    write(export, "properties/index.json", [PARCEL])
    write(
        export,
        "properties/00-00-000--.json",
        {"mailing": {"in_town": True, "state": "NH", "street": "1 Example St"}},
    )
    assert check_properties(export) == [
        "1 parcels have more than an in-town flag and state mailing"
    ]


def test_a_parcel_with_no_mailing_passes(export):
    write(export, "properties/index.json", [PARCEL])
    write(export, "properties/00-00-000--.json", {"mailing": None})
    assert check_properties(export) == []


@pytest.mark.parametrize("name", ["summary.json", "zones.json"])
def test_the_files_under_properties_are_required(export, name):
    (export / "properties" / name).unlink()
    assert check_files(export) == [f"properties/{name} is missing"]


@pytest.mark.parametrize(
    "mailing",
    [
        {"town": "Lebanon", "state": "NH"},
        {"in_town": "yes", "state": "NH"},
        {"in_town": True, "state": "New Hampshire"},
        {"in_town": True, "state": "nh"},
        {"in_town": True, "state": 7},
        {"in_town": True},
    ],
)
def test_a_mailing_block_of_any_other_shape_fails_without_printing_it(export, mailing):
    write(export, "properties/00-00-000--.json", {"mailing": mailing})
    assert check_properties(export) == [
        "1 parcels have more than an in-town flag and state mailing"
    ]


@pytest.mark.parametrize("state", ["NH", "VT", None])
def test_a_mailing_block_with_a_flag_and_a_state_or_none_passes(export, state):
    write(
        export,
        "properties/00-00-000--.json",
        {"mailing": {"in_town": False, "state": state}},
    )
    assert check_properties(export) == []


def test_a_leftover_file_at_the_top_level_fails(export):
    write(export, "properties.json", [])
    assert check_files(export) == ["properties.json is not an expected file"]


def test_an_unexpected_top_level_folder_fails(export):
    write(export, "old/properties.json", [])
    assert check_files(export) == ["old is not an expected folder"]


def test_an_empty_top_level_folder_is_not_a_problem(export):
    (export / ".claude" / "nested").mkdir(parents=True)
    assert check_files(export) == []


def test_the_places_and_properties_folders_are_not_unexpected_files(export):
    assert check_files(export) == []


def test_a_summary_with_every_price_series_passes(export):
    assert check_price_index(export) == []


def test_a_missing_or_empty_price_series_and_sales_date_fail(export):
    summary = price_summary("lebanon_area", "nh", "me", "us", sales_through=None)
    summary["price_index"][0]["years"] = []
    write(export, "properties/summary.json", summary)

    assert check_price_index(export) == [
        "the price index has no lebanon_area, vt series",
        "properties/summary.json does not say how far the sales go",
    ]
