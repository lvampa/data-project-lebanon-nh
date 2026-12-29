import io
import zipfile
from datetime import date, datetime
from xml.sax.saxutils import escape

import httpx
import pytest
from postgres.models.house_price_index import HousePriceIndex
from sqlalchemy import select

from scripts.scrape import fhfa_hpi
from scripts.scrape.fhfa_hpi import SOURCES, parse_xlsx, run

SCRAPED_AT = datetime(2026, 12, 29, 6, 0, 0)
NATIONAL, STATES, AREAS = SOURCES


def workbook(*rows: list[str | None], released: str = "March 31, 2026") -> bytes:
    """A sheet as FHFA lays it out: a title, the release line, then the header and rows.

    Text goes in the shared strings and numbers in the cell. None leaves a cell out.
    """
    strings: list[str] = []

    def cell(column: int, row: int, value: str) -> str:
        reference = f"{'ABCDEFGH'[column]}{row}"
        if value.replace(".", "", 1).isdigit():
            return f'<c r="{reference}"><v>{value}</v></c>'
        strings.append(value)
        return f'<c r="{reference}" t="s"><v>{len(strings) - 1}</v></c>'

    lines = [["An index"], [f"Last updated: {released}."], *rows]
    body = "".join(
        f'<row r="{number}">'
        + "".join(
            cell(column, number, value)
            for column, value in enumerate(line)
            if value is not None
        )
        + "</row>"
        for number, line in enumerate(lines, start=1)
    )
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    items = "".join(f"<si><t>{escape(value)}</t></si>" for value in strings)
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr(
            "xl/sharedStrings.xml", f'<sst xmlns="{namespace}">{items}</sst>'
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            f'<worksheet xmlns="{namespace}"><sheetData>{body}</sheetData></worksheet>',
        )
    return content.getvalue()


NATIONAL_FILE = workbook(
    ["Year", "Annual Change (%)", "HPI"],
    ["2024", None, "200"],
    ["2025", "5", "210"],
)
STATE_FILE = workbook(
    ["State", "Abbreviation", "FIPS", "Year", "Annual Change (%)", "HPI"],
    ["Maine", "ME", "23", "2025", None, "310"],
    ["New Hampshire", "NH", "33", "2024", None, "."],
    ["New Hampshire", "NH", "33", "2025", None, "320"],
    ["Ohio", "OH", "39", "2025", None, "999"],
    ["Vermont", "VT", "50", "2025", None, "330"],
)
AREA_FILE = workbook(
    ["CBSA", "Name", "Year", "Annual Change (%)", "HPI"],
    ["30140", "Lebanon, PA", "2025", None, "999"],
    ["30150", "Lebanon-Claremont, NH-VT", "2025", None, "340.5"],
)
FILES = {NATIONAL.url: NATIONAL_FILE, STATES.url: STATE_FILE, AREAS.url: AREA_FILE}


def server(files: dict[str, bytes]) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=files[str(request.url)])
        )
    )


def test_each_listed_series_is_read_with_the_files_release_date():
    records = parse_xlsx(STATE_FILE, STATES, SCRAPED_AT)

    assert [(r.series_id, r.name, r.year, r.index_value) for r in records] == [
        ("nh", "New Hampshire", 2025, 320),
        ("vt", "Vermont", 2025, 330),
        ("me", "Maine", 2025, 310),
    ]
    assert {r.released_on for r in records} == {date(2026, 3, 31)}
    assert {r.source_url for r in records} == {STATES.url}


def test_the_area_is_picked_by_its_code_and_not_by_the_word_lebanon():
    records = parse_xlsx(AREA_FILE, AREAS, SCRAPED_AT)

    assert [(r.series_id, r.index_value) for r in records] == [("lebanon_area", 340.5)]


def test_a_file_without_one_of_its_series_is_an_error():
    without_vermont = workbook(
        ["State", "Abbreviation", "Year", "HPI"],
        ["New Hampshire", "NH", "2025", "320"],
        ["Maine", "ME", "2025", "310"],
    )

    with pytest.raises(RuntimeError, match="Vermont"):
        parse_xlsx(without_vermont, STATES, SCRAPED_AT)


def test_the_areas_code_under_another_name_is_an_error():
    renamed = workbook(
        ["CBSA", "Name", "Year", "HPI"],
        ["30150", "Lewiston, ID-WA", "2025", "340"],
    )

    with pytest.raises(RuntimeError, match="no Lebanon area series"):
        parse_xlsx(renamed, AREAS, SCRAPED_AT)


def test_a_year_listed_twice_in_a_series_is_an_error():
    with_divisions = workbook(
        ["Year", "HPI"],
        ["2025", "210"],
        ["2025", "190"],
    )

    with pytest.raises(RuntimeError, match="hpi_at_national.xlsx repeats a year"):
        parse_xlsx(with_divisions, NATIONAL, SCRAPED_AT)


def test_a_run_replaces_the_stored_series(db_session):
    assert run(server(FILES)) == 2 + 3 + 1
    revised = workbook(["Year", "HPI"], ["2025", "215"], released="April 1, 2027")
    run(server(FILES | {NATIONAL.url: revised}))

    stored = db_session.scalars(
        select(HousePriceIndex).where(HousePriceIndex.series_id == "us")
    ).all()
    assert [(r.year, r.index_value, r.released_on) for r in stored] == [
        (2025, 215, date(2027, 4, 1))
    ]


def test_a_failed_run_keeps_what_is_stored(db_session, monkeypatch, capsys):
    run(server(FILES))
    broken = server(FILES | {AREAS.url: b"not a workbook"})
    monkeypatch.setattr(fhfa_hpi.httpx, "Client", lambda **_: broken)

    assert fhfa_hpi.main() == 1
    assert "zip" in capsys.readouterr().err
    assert len(db_session.scalars(select(HousePriceIndex)).all()) == 6
