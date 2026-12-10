from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from postgres.models.building_permit import BuildingPermit
from sqlalchemy import func, select

from scripts.scrape import census_permits
from scripts.scrape.census_permits import (
    DIRECTORY_URL,
    PermitFile,
    PermitHeaderError,
    list_files,
    parse_file,
    run,
    save,
)

FIXTURES = Path(__file__).parent / "fixtures" / "permits"
ANNUAL_TEXT = (FIXTURES / "ne2024a.txt").read_text(encoding="latin-1")
MONTHLY_TEXT = (FIXTURES / "ne2606c.txt").read_text(encoding="latin-1")
ANNUAL = PermitFile(f"{DIRECTORY_URL}ne2024a.txt", 2024, 0)
MONTHLY = PermitFile(f"{DIRECTORY_URL}ne2606c.txt", 2026, 6)
SCRAPED_AT = datetime(2026, 12, 3, 6, 0, 0)
TODAY = datetime(2026, 12, 3, tzinfo=UTC)
LISTING = "".join(
    f'<a href="{name}">{name}</a>'
    for name in (
        "ne0601c.txt",
        "ne0612y.txt",
        "ne1998a.txt",
        "ne2006a.txt",
        "ne2007a.txt",
        "ne2024a.txt",
        "ne2504c.txt",
        "ne2601c.txt",
        "ne2601y.txt",
        "ne2606c.txt",
    )
)


def lebanon_nh(text: str, source: PermitFile):
    records = parse_file(text, source, SCRAPED_AT)
    return next(r for r in records if r.state_code == "33")


def test_lebanon_2024_is_138_units_34_single_family_and_104_in_5_plus_buildings():
    lebanon = lebanon_nh(ANNUAL_TEXT, ANNUAL)

    assert lebanon.units_1 == 34
    assert lebanon.units_5_plus == 104
    total = sum(
        units or 0
        for units in (
            lebanon.units_1,
            lebanon.units_2,
            lebanon.units_3_4,
            lebanon.units_5_plus,
        )
    )
    assert total == 138
    assert lebanon.bldgs_5_plus == 10
    assert lebanon.value_1 == 8191581


def test_every_identifier_is_kept_and_reported_counts_are_separate():
    lebanon = lebanon_nh(ANNUAL_TEXT, ANNUAL)

    assert (lebanon.place_id, lebanon.county_code, lebanon.fips_place_code) == (
        "497000",
        "009",
        "41300",
    )
    assert (lebanon.place_name, lebanon.population, lebanon.region_code) == (
        "Lebanon",
        13808,
        "1",
    )
    # Lebanon reported none of the twelve months, so every count is the Census's estimate.
    assert lebanon.months_reported == 0
    assert lebanon.units_5_plus == 104
    assert lebanon.rep_units_5_plus == 0


def test_places_with_the_same_name_in_other_states_stay_separate():
    records = parse_file(ANNUAL_TEXT, ANNUAL, SCRAPED_AT)

    assert {(r.state_code, r.place_name) for r in records} == {
        ("33", "Lebanon"),
        ("36", "Lebanon town"),
    }


def test_a_monthly_file_has_a_month_a_source_and_no_reported_counts():
    lebanon = lebanon_nh(MONTHLY_TEXT, MONTHLY)

    assert (lebanon.year, lebanon.month) == (2026, 6)
    assert lebanon.source_code == 5
    assert lebanon.months_reported is None
    assert lebanon.rep_units_1 is None
    assert (lebanon.units_1, lebanon.units_5_plus) == (3, 17)


def test_the_listing_gives_annual_files_from_2007_and_the_monthly_files_still_needed():
    files = list_files(LISTING, current_year=2026)

    # 2025 has no annual file yet, so its April file stays.
    assert [(f.year, f.month) for f in files] == [
        (2007, 0),
        (2024, 0),
        (2025, 4),
        (2026, 1),
        (2026, 6),
    ]


def test_last_years_monthly_files_go_once_its_annual_file_is_listed():
    december = '<a href="ne2512c.txt">x</a><a href="ne2501c.txt">x</a>'
    waiting = list_files(december + '<a href="ne2024a.txt">x</a>', current_year=2026)
    arrived = list_files(
        december + '<a href="ne2025a.txt">x</a><a href="ne2601c.txt">x</a>',
        current_year=2026,
    )

    assert [(f.year, f.month) for f in waiting] == [(2024, 0), (2025, 1), (2025, 12)]
    assert [(f.year, f.month) for f in arrived] == [(2025, 0), (2026, 1)]
    # Not the year before last, whose annual file is long out.
    assert list_files('<a href="ne2412c.txt">x</a>', current_year=2026) == []


def test_an_unrecognized_layout_is_an_error_not_a_guess():
    renamed = ANNUAL_TEXT.replace("Division", "Divisions", 1)

    with pytest.raises(PermitHeaderError, match="Divisions"):
        parse_file(renamed, ANNUAL, SCRAPED_AT)


def test_a_pre_2007_layout_is_refused():
    old = (
        "Survey,State,6-Digit,County,MSA/,PMSA,Region,Division,Number of,,Place\n"
        "Date,Code,ID,Code,CMSA,Code,Code,Code,Months Rep,,Name\n \n"
        "1998,33,497000,009,0,0,1,1,12,,Lebanon\n"
    )

    with pytest.raises(PermitHeaderError):
        parse_file(old, ANNUAL, SCRAPED_AT)


def test_a_short_row_is_an_error():
    lines = ANNUAL_TEXT.splitlines()
    lines[3] = lines[3].rsplit(",", 3)[0]

    with pytest.raises(PermitHeaderError, match="row of"):
        parse_file("\n".join(lines), ANNUAL, SCRAPED_AT)


def test_saving_twice_changes_nothing_and_a_revision_replaces_the_counts(db_session):
    records = parse_file(ANNUAL_TEXT, ANNUAL, SCRAPED_AT)
    save(db_session, records)
    save(db_session, records)
    save(db_session, [r.model_copy(update={"units_1": 40}) for r in records])

    assert db_session.scalar(select(func.count()).select_from(BuildingPermit)) == 2
    assert set(db_session.scalars(select(BuildingPermit.units_1))) == {40}


def test_a_value_past_two_billion_dollars_is_saved(db_session):
    records = parse_file(ANNUAL_TEXT, ANNUAL, SCRAPED_AT)
    big = [r.model_copy(update={"value_5_plus": 3_480_825_671}) for r in records]

    save(db_session, big)

    assert set(db_session.scalars(select(BuildingPermit.value_5_plus))) == {
        3_480_825_671
    }


def test_a_database_error_fails_one_file_and_the_run_goes_on(db_session, monkeypatch):
    real_save = census_permits.save
    calls = []

    def save_once_broken(session, records):
        calls.append(1)
        if len(calls) == 1:
            raise census_permits.SQLAlchemyError("boom")
        real_save(session, records)

    monkeypatch.setattr(census_permits, "save", save_once_broken)

    saved, failed = run(permits_server(), MagicMock(), TODAY)

    assert len(failed) == 1
    assert saved == 2 + 1 + 1 + 1


def test_a_monthly_and_an_annual_row_for_one_place_both_stay(db_session):
    save(
        db_session,
        parse_file(ANNUAL_TEXT, ANNUAL, SCRAPED_AT)
        + parse_file(MONTHLY_TEXT, MONTHLY, SCRAPED_AT),
    )

    months = db_session.scalars(
        select(BuildingPermit.month).where(BuildingPermit.state_code == "33")
    ).all()
    assert sorted(months) == [0, 6]


def permits_server(fail: str | None = None) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == DIRECTORY_URL:
            return httpx.Response(200, text=LISTING)
        if fail and url.endswith(fail):
            return httpx.Response(500)
        if url.endswith("c.txt"):
            return httpx.Response(200, content=MONTHLY_TEXT.encode("latin-1"))
        return httpx.Response(200, content=ANNUAL_TEXT.encode("latin-1"))

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_a_run_archives_every_original_and_saves_each_file(db_session):
    archive = MagicMock()

    saved, failed = run(permits_server(), archive, TODAY)

    assert failed == []
    # Two annual files with two places each, and three monthly files with one.
    assert saved == 2 + 2 + 1 + 1 + 1
    assert archive.add.call_count == 5 + 1
    sources = {call.args[0] for call in archive.add.call_args_list}
    assert sources == {"bps_permits", "bps_directory"}
    listing = next(
        c for c in archive.add.call_args_list if c.args[0] == "bps_directory"
    )
    assert listing.args[1] == DIRECTORY_URL
    assert listing.args[2].body == LISTING.encode()
    archive.flush.assert_called_once()
    assert db_session.scalar(select(func.count()).select_from(BuildingPermit)) == 7


def test_one_failed_file_does_not_stop_the_others(db_session):
    saved, failed = run(permits_server(fail="ne2601c.txt"), MagicMock(), TODAY)

    assert failed == [f"{DIRECTORY_URL}ne2601c.txt"]
    assert saved == 2 + 2 + 1 + 1


def test_main_returns_1_when_a_file_fails(monkeypatch, capsys):
    monkeypatch.setattr(census_permits, "run", lambda: (0, ["x"]))

    assert census_permits.main() == 1
    assert "1 files failed" in capsys.readouterr().err
