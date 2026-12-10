import csv
import io
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from postgres.models.housing_supply import HousingSupply
from sqlalchemy import func, select

from scripts.scrape import nh_housing_supply
from scripts.scrape.nh_housing_supply import (
    HousingHeaderError,
    ParsedFile,
    drop_stale,
    find_csv_url,
    parse_csv,
    read_file,
    run,
    save,
)

FIXTURES = Path(__file__).parent / "fixtures" / "housing"
CSV_TEXT = (FIXTURES / "hse2020-2025.csv").read_text(encoding="utf-8")
PAGE_HTML = (FIXTURES / "housing-data-page.html").read_text(encoding="utf-8")
KNOWN_CSV_URL = (
    "https://www.nheconomy.com/getmedia/10c857cf-d7df-44e2-b7c2-8ad38c515a4a/"
    "hse2020-2025-Analysis-Share_1.csv"
)
SCRAPED_AT = datetime(2026, 12, 3, 6, 0, 0)


def figures(text: str = CSV_TEXT) -> dict[tuple[str, int, str, str], int]:
    records = parse_csv(text, KNOWN_CSV_URL, SCRAPED_AT)
    return {(r.town, r.year, r.measure, r.structure): r.value for r in records}


def with_header(edit) -> str:
    rows = list(csv.reader(io.StringIO(CSV_TEXT)))
    edit(rows)
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue()


def test_the_page_link_is_found_and_made_absolute():
    assert find_csv_url(PAGE_HTML, nh_housing_supply.PAGE_URL) == KNOWN_CSV_URL


@pytest.mark.parametrize(
    "html",
    [
        "<a href='/report.pdf'>x</a>",
        PAGE_HTML + PAGE_HTML.replace("Share_1", "Share_2"),
    ],
)
def test_a_page_with_no_csv_or_two_is_an_error(html):
    with pytest.raises(RuntimeError, match="found"):
        find_csv_url(html)


def test_lebanon_units_run_from_7201_in_2020_to_8345_in_2025():
    by_figure = figures()

    assert by_figure[("Lebanon", 2020, "units", "total")] == 7201
    assert by_figure[("Lebanon", 2025, "units", "total")] == 8345


def test_lebanon_permitted_units_match_the_published_figures():
    by_figure = figures()

    totals = {
        y: by_figure[("Lebanon", y, "permits", "total")] for y in range(2020, 2025)
    }
    assert totals == {2020: 353, 2021: 71, 2022: 262, 2023: 240, 2024: 218}
    assert by_figure[("Lebanon", 2020, "permits", "5_plus")] == 340


def test_the_mf_column_that_2024_adds_is_read_from_its_own_group():
    by_figure = figures()

    assert ("Lebanon", 2023, "units", "mf") not in by_figure
    assert by_figure[("Lebanon", 2024, "units", "mf")] == 5034
    assert by_figure[("Lebanon", 2024, "units", "5_plus")] == 3260
    assert by_figure[("Lebanon", 2024, "permits", "mf")] == 210


def test_a_comma_in_a_cell_and_a_negative_figure_are_read():
    by_figure = figures()

    assert by_figure[("Alton", 2023, "units", "sf")] == 3949
    assert by_figure[("Hanover", 2020, "permits", "5_plus")] == -6


def test_percentage_columns_are_not_stored():
    structures = {structure for (_, _, _, structure) in figures()}

    assert not any("pct" in s.lower() or "percent" in s.lower() for s in structures)


def test_the_acs_counts_and_the_permit_method_total_are_kept_apart():
    by_figure = figures()

    assert by_figure[("Lebanon", 2019, "units_acs", "5_plus")] == 2219
    assert by_figure[("Lebanon", 2020, "units_permit_method", "total")] == 7364


def test_a_blank_cell_makes_no_row():
    text = with_header(lambda rows: rows[2].__setitem__(26, ""))

    assert ("Alton", 2020, "units", "total") not in figures(text)


def test_an_all_blank_row_is_skipped_and_a_short_row_is_an_error():
    blank = with_header(lambda rows: rows.append([""] * len(rows[0])))
    short = with_header(lambda rows: rows[2].pop())

    assert figures(blank) == figures()
    with pytest.raises(HousingHeaderError, match="cells"):
        parse_csv(short, KNOWN_CSV_URL, SCRAPED_AT)


def test_a_group_row_without_its_trailing_commas_is_read():
    def trim_group_row(rows):
        while not rows[1][-1]:
            rows[1].pop()

    text = with_header(trim_group_row)

    header_rows = list(csv.reader(io.StringIO(text)))[:2]
    assert len(header_rows[1]) < len(header_rows[0])
    assert figures(text) == figures()


def test_a_missing_header_group_is_an_error_that_names_it():
    def drop_2022_built(rows):
        for row in rows:
            del row[55:61]

    with pytest.raises(HousingHeaderError, match="2022"):
        parse_csv(with_header(drop_2022_built), KNOWN_CSV_URL, SCRAPED_AT)


def test_an_unknown_column_is_an_error_not_a_guess():
    text = with_header(lambda rows: rows[0].__setitem__(88, "Mystery"))

    with pytest.raises(HousingHeaderError, match="Mystery"):
        parse_csv(text, KNOWN_CSV_URL, SCRAPED_AT)


def test_an_unknown_group_is_an_error():
    text = with_header(lambda rows: rows[1].__setitem__(32, "2020 Demolitions"))

    with pytest.raises(HousingHeaderError, match="Demolitions"):
        parse_csv(text, KNOWN_CSV_URL, SCRAPED_AT)


def test_a_new_year_is_read_without_a_code_change():
    structures = ["SF", "2F", "Convert", "2F+Conv", "3or4", "5+", "MF", "MH"]

    def add_2026(rows):
        built = ["SF", "2F+Conv", "3or4", "5+", "MF", "MH", "Total 2026"]
        permits = [*structures, "Total Pmt 2025"]
        rows[0] += built + permits
        rows[1] += ["Total 2026 Built", *[""] * 6, "2025 Permits", *[""] * 8]
        for row in rows[2:]:
            row += [str(n) for n in range(1, 17)]

    by_figure = figures(with_header(add_2026))

    assert by_figure[("Lebanon", 2026, "units", "total")] == 7
    assert by_figure[("Lebanon", 2025, "permits", "total")] == 16


def test_saving_twice_changes_nothing_and_a_revision_replaces_the_value(db_session):
    records = parse_csv(CSV_TEXT, KNOWN_CSV_URL, SCRAPED_AT)
    save(db_session, records)
    save(db_session, records)
    save(
        db_session,
        [
            r.model_copy(update={"value": 9999})
            for r in records
            if r.town == "Lebanon"
            and r.year == 2025
            and r.structure == "total"
            and r.measure == "units"
        ],
    )

    assert db_session.scalar(select(func.count()).select_from(HousingSupply)) == len(
        records
    )
    stored = db_session.scalar(
        select(HousingSupply.value).where(
            HousingSupply.town == "Lebanon",
            HousingSupply.year == 2025,
            HousingSupply.measure == "units",
            HousingSupply.structure == "total",
        )
    )
    assert stored == 9999


LATER = datetime(2027, 1, 15, 6, 0, 0)


def stored_count(db_session, *conditions) -> int:
    return db_session.scalar(
        select(func.count()).select_from(HousingSupply).where(*conditions)
    )


def test_the_file_covers_the_years_and_measures_it_has_columns_for():
    parsed = read_file(CSV_TEXT, KNOWN_CSV_URL, SCRAPED_AT)

    assert {(2020, "units"), (2025, "units"), (2024, "permits")} <= parsed.covered
    assert (2025, "permits") not in parsed.covered
    assert (2019, "units_acs") in parsed.covered
    assert "Lebanon" in {r.town for r in parsed.records}
    # A blank cell still leaves its column covered.
    blank = with_header(lambda rows: rows[2].__setitem__(26, ""))
    assert read_file(blank, KNOWN_CSV_URL, SCRAPED_AT).covered == parsed.covered


def test_a_blanked_cell_in_a_later_file_deletes_only_that_figure(db_session):
    save(db_session, parse_csv(CSV_TEXT, KNOWN_CSV_URL, SCRAPED_AT))
    total = stored_count(db_session)
    blanked = with_header(lambda rows: rows[2].__setitem__(26, ""))
    later = read_file(blanked, KNOWN_CSV_URL, LATER)

    save(db_session, later.records)
    dropped = drop_stale(db_session, LATER, later)

    assert dropped == 1
    assert stored_count(db_session) == total - 1
    assert (
        stored_count(
            db_session,
            HousingSupply.town == "Alton",
            HousingSupply.year == 2020,
            HousingSupply.measure == "units",
            HousingSupply.structure == "total",
        )
        == 0
    )


def test_a_later_file_without_an_earlier_year_leaves_that_year_alone(db_session):
    first = read_file(CSV_TEXT, KNOWN_CSV_URL, SCRAPED_AT)
    save(db_session, first.records)
    from_2021 = frozenset(pair for pair in first.covered if pair[0] >= 2021)
    kept = [
        r.model_copy(update={"scraped_at": LATER})
        for r in first.records
        if r.year >= 2021
    ]
    later = ParsedFile(kept, from_2021, first.towns)

    save(db_session, kept)
    dropped = drop_stale(db_session, LATER, later)

    assert dropped == 0
    assert stored_count(db_session) == len(first.records)
    assert stored_count(db_session, HousingSupply.year == 2020) > 0
    assert stored_count(db_session, HousingSupply.measure == "units_acs") > 0


def test_a_town_the_later_file_no_longer_lists_keeps_its_rows(db_session):
    first = read_file(CSV_TEXT, KNOWN_CSV_URL, SCRAPED_AT)
    save(db_session, first.records)
    others = [
        r.model_copy(update={"scraped_at": LATER})
        for r in first.records
        if r.town != "Alton"
    ]
    later = ParsedFile(others, first.covered, first.towns - {"01060"})

    save(db_session, others)
    dropped = drop_stale(db_session, LATER, later)

    assert dropped == 0
    assert stored_count(db_session, HousingSupply.town == "Alton") > 0


def test_a_run_replaces_the_old_figures_with_the_new_files(db_session):
    run(housing_server(), MagicMock())
    lebanon = db_session.scalars(
        select(HousingSupply).where(HousingSupply.town == "Lebanon").limit(1)
    ).one()

    def stale(cousub: str, town: str) -> HousingSupply:
        return HousingSupply(
            cousub=cousub,
            town=town,
            county="x",
            region="1",
            region_name="x",
            year=2020,
            measure="units",
            structure="detached_1",
            value=1,
            source_url="old",
            scraped_at=datetime(2020, 1, 1),
        )

    db_session.add_all([stale(lebanon.cousub, "Lebanon"), stale("99999", "Gone")])
    db_session.flush()

    run(housing_server(), MagicMock())

    # The file has Lebanon's 2020 units column, so its old figure goes. It does not list
    # "Gone", so that town's old rows stay.
    assert (
        stored_count(
            db_session,
            HousingSupply.town == "Lebanon",
            HousingSupply.structure == "detached_1",
            HousingSupply.measure == "units",
        )
        == 0
    )
    assert stored_count(db_session, HousingSupply.town == "Gone") == 1


def test_a_failed_run_leaves_the_stored_figures_as_they_were(db_session, monkeypatch):
    run(housing_server(), MagicMock())
    before = db_session.scalar(select(func.count()).select_from(HousingSupply))

    def drop_fails(*_args):
        raise nh_housing_supply.SQLAlchemyError("boom")

    monkeypatch.setattr(nh_housing_supply, "drop_stale", drop_fails)
    with pytest.raises(nh_housing_supply.SQLAlchemyError):
        run(housing_server(), MagicMock())

    assert db_session.scalar(select(func.count()).select_from(HousingSupply)) == before


def test_a_file_with_no_figures_stores_nothing_and_deletes_nothing(db_session):
    run(housing_server(), MagicMock())
    before = db_session.scalar(select(func.count()).select_from(HousingSupply))
    only_headers = "\n".join(CSV_TEXT.splitlines()[:2]) + "\n"
    client = housing_server(only_headers)

    with pytest.raises(HousingHeaderError):
        run(client, MagicMock())

    assert db_session.scalar(select(func.count()).select_from(HousingSupply)) == before


def housing_server(csv_text: str = CSV_TEXT) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        if str(request.url) == nh_housing_supply.PAGE_URL:
            return httpx.Response(200, text=PAGE_HTML)
        assert str(request.url) == KNOWN_CSV_URL
        return httpx.Response(200, content=csv_text.encode("utf-8"))

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_a_run_archives_the_original_and_saves_every_row(db_session):
    archive = MagicMock()

    saved = run(housing_server(), archive)

    assert saved == len(parse_csv(CSV_TEXT, KNOWN_CSV_URL, SCRAPED_AT))
    archived = {c.args[0]: c.args for c in archive.add.call_args_list}
    assert archived["housing_supply_csv"][1] == KNOWN_CSV_URL
    assert archived["housing_supply_csv"][2].body == CSV_TEXT.encode("utf-8")
    assert archived["housing_supply_page"][1] == nh_housing_supply.PAGE_URL
    assert archived["housing_supply_page"][2].body == PAGE_HTML.encode("utf-8")
    archive.flush.assert_called_once()
    assert db_session.scalar(select(func.count()).select_from(HousingSupply)) == saved


def test_main_returns_1_when_the_page_cannot_be_fetched(monkeypatch, capsys):
    failing = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    monkeypatch.setattr(nh_housing_supply.httpx, "Client", lambda **_: failing)
    monkeypatch.setattr(nh_housing_supply, "RawArchive", lambda _: MagicMock())
    monkeypatch.setattr(nh_housing_supply, "archive_collection", lambda _: None)
    monkeypatch.setattr(nh_housing_supply, "get_db", lambda: None)

    assert nh_housing_supply.main() == 1
    assert "500" in capsys.readouterr().err


def test_main_logs_a_database_failure_and_returns_1(monkeypatch, capsys):
    def broken_run():
        raise nh_housing_supply.SQLAlchemyError("db down")

    monkeypatch.setattr(nh_housing_supply, "run", broken_run)

    assert nh_housing_supply.main() == 1
    assert "db down" in capsys.readouterr().err
