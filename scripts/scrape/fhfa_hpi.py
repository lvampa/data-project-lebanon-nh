"""FHFA House Price Index series the Properties page compares Lebanon with.

    uv run python -m scripts.scrape.fhfa_hpi

The annual All-Transactions files for the nation, the states and the metro and micro areas.
FHFA offers them as XLSX only (the monthly CSV has no annual series), so the sheet is read
with the standard library. Each release revises past years, so a run replaces every row, and
only when all five series were found.
"""

import io
import re
import sys
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from xml.etree import ElementTree

import httpx
import logfire
from bootstrap import bootstrap
from postgres import open_session, utc_now
from postgres.models.house_price_index import HousePriceIndex
from sqlalchemy import delete
from sqlalchemy.orm import Session

from scripts.models import PriceIndexRecord

DOWNLOAD_ROOT = "https://www.fhfa.gov/hpi/download/annual"
TIMEOUT_SECONDS = 120
SHEET_NAMESPACE = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RELEASE_LINE = re.compile(r"Last updated: (\w+ \d{1,2}, \d{4})")
# What the sheet writes for a year with too few sales.
MISSING_VALUE = "."

Row = dict[str, str]


@dataclass(frozen=True)
class Series:
    series_id: str
    name: str
    # The column and value that pick this series' rows out of its file. None takes every row.
    column: str | None = None
    value: str | None = None
    # A word the row's Name must also hold, so a reused code cannot pass as this area.
    name_holds: str = ""


@dataclass(frozen=True)
class XlsxSource:
    url: str
    series: tuple[Series, ...]


SOURCES = (
    XlsxSource(
        f"{DOWNLOAD_ROOT}/hpi_at_national.xlsx",
        (Series("us", "United States"),),
    ),
    XlsxSource(
        f"{DOWNLOAD_ROOT}/hpi_at_state.xlsx",
        (
            Series("nh", "New Hampshire", "Abbreviation", "NH"),
            Series("vt", "Vermont", "Abbreviation", "VT"),
            Series("me", "Maine", "Abbreviation", "ME"),
        ),
    ),
    XlsxSource(
        f"{DOWNLOAD_ROOT}/hpi_at_cbsa.xlsx",
        # 30150 is "Lebanon-Claremont, NH-VT", the current code, from the 2023 delineation.
        # 17200, "Claremont-Lebanon", is the older 2013 one.
        (Series("lebanon_area", "Lebanon area", "CBSA", "30150", "Lebanon"),),
    ),
)


def read_sheet(content: bytes) -> list[Row]:
    """The rows of the first sheet, each a map of column letters to the cell's text."""
    with zipfile.ZipFile(io.BytesIO(content)) as workbook:
        strings_xml = workbook.read("xl/sharedStrings.xml")
        sheet_xml = workbook.read("xl/worksheets/sheet1.xml")
    shared = [
        "".join(part.text or "" for part in item.iter(f"{SHEET_NAMESPACE}t"))
        for item in ElementTree.fromstring(strings_xml)
    ]
    rows: list[Row] = []
    for row in ElementTree.fromstring(sheet_xml).iter(f"{SHEET_NAMESPACE}row"):
        cells: Row = {}
        for cell in row.iter(f"{SHEET_NAMESPACE}c"):
            value = cell.findtext(f"{SHEET_NAMESPACE}v")
            if value is None:
                continue
            column = cell.attrib["r"].rstrip("0123456789")
            cells[column] = shared[int(value)] if cell.get("t") == "s" else value
        rows.append(cells)
    return rows


def release_date(rows: list[Row]) -> date:
    for row in rows:
        for value in row.values():
            if found := RELEASE_LINE.search(value):
                return datetime.strptime(found[1], "%B %d, %Y").date()
    raise RuntimeError("the file states no release date")


def table_of(rows: list[Row]) -> list[Row]:
    """The rows under the header, each keyed by the header's column names."""
    for position, row in enumerate(rows):
        names = set(row.values())
        if {"Year", "HPI"} <= names:
            return [
                {row[letter]: value for letter, value in below.items() if letter in row}
                for below in rows[position + 1 :]
            ]
    raise RuntimeError("the file has no header row with Year and HPI")


def parse_xlsx(
    content: bytes, source: XlsxSource, scraped_at: datetime
) -> list[PriceIndexRecord]:
    """The yearly values of the file's series. Raises if one of them is not there."""
    rows = read_sheet(content)
    released_on = release_date(rows)
    table = table_of(rows)
    records: list[PriceIndexRecord] = []
    for series in source.series:
        found = [
            PriceIndexRecord.model_validate(
                {
                    "series_id": series.series_id,
                    "name": series.name,
                    "year": row["Year"],
                    "index_value": row["HPI"],
                    "source_url": source.url,
                    "released_on": released_on,
                    "scraped_at": scraped_at,
                }
            )
            for row in table
            if (series.column is None or row.get(series.column) == series.value)
            and series.name_holds in row.get("Name", "")
            and row.get("HPI", MISSING_VALUE) != MISSING_VALUE
        ]
        if not found:
            raise RuntimeError(f"{source.url} has no {series.name} series")
        if len({record.year for record in found}) < len(found):
            raise RuntimeError(
                f"{source.url} repeats a year in the {series.name} series"
            )
        records += found
    return records


def fetch_xlsx(client: httpx.Client, source: XlsxSource) -> bytes:
    response = client.get(source.url)
    response.raise_for_status()
    return response.content


def replace(session: Session, records: list[PriceIndexRecord]) -> None:
    session.execute(delete(HousePriceIndex))
    session.add_all(HousePriceIndex(**record.model_dump()) for record in records)


def run(client: httpx.Client | None = None) -> int:
    """Fetch the three files and store them. Returns the number of rows saved."""
    scraped_at = utc_now()
    records: list[PriceIndexRecord] = []
    with client or httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=True) as http:
        for source in SOURCES:
            with logfire.span("fhfa xlsx", url=source.url):
                records += parse_xlsx(fetch_xlsx(http, source), source, scraped_at)
    with open_session() as session:
        with logfire.span("save house price indexes", rows=len(records)):
            replace(session, records)
        session.commit()
    logfire.info("house price indexes saved", rows=len(records))
    return len(records)


def main() -> int:
    bootstrap("fhfa-hpi")
    try:
        run()
    except (
        RuntimeError,
        ValueError,
        KeyError,
        zipfile.BadZipFile,
        ElementTree.ParseError,
        httpx.HTTPError,
    ) as exc:
        logfire.error("fhfa house price index failed: {error}", error=str(exc))
        print(f"fhfa_hpi: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
