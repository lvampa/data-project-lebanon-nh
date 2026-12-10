"""Census Building Permits Survey, every place in the Northeast Region files.

    uv run python -m scripts.scrape.census_permits

The directory at www2.census.gov/econ/bps/Place/Northeast Region/ holds annual files
(neYYYYa.txt) and monthly files (neYYMMc.txt, the month alone). The job loads the annual
files from 2007, and the monthly files of the current year. Last year's monthly files stay in
until that year's annual file is listed, since it comes in spring.

The files are comma-separated with two header rows. Each column is named by joining its two
header cells, and a block of 1-unit, 2-unit, 3-4 unit and 5+ unit columns takes its group
name from the row 1 cell that opens it. The names must be exactly those of a known layout.
Annual files before 2007 have other columns, and are not loaded.
"""

import csv
import io
import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
import logfire
from bootstrap import bootstrap
from mongo.archive import ArchivedResponse, RawArchive, archive_collection
from mongo.client import get_db
from postgres import open_session, utc_now
from postgres.models.building_permit import BuildingPermit
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from scripts.models import BuildingPermitRecord

DIRECTORY_URL = "https://www2.census.gov/econ/bps/Place/Northeast%20Region/"
ARCHIVE_SOURCE = "bps_permits"
LISTING_ARCHIVE_SOURCE = "bps_directory"
TIMEOUT_SECONDS = 120
SAVE_CHUNK_ROWS = 500
# The first annual file with the current layout.
FIRST_ANNUAL_YEAR = 2007

ANNUAL_NAME = re.compile(r"ne(\d{4})a\.txt")
MONTHLY_NAME = re.compile(r"ne(\d{2})(\d{2})c\.txt")

STRUCTURES = {"1-unit": "1", "2-units": "2", "3-4 units": "3_4", "5+ units": "5_plus"}
FIELDS = {"Bldgs": "bldgs", "Units": "units", "Value": "value"}

# Header name to record field, for the columns that are not counts.
IDENTIFIER_COLUMNS = {
    "Survey Date": "survey_date",
    "State Code": "state_code",
    "6-Digit ID": "place_id",
    "County Code": "county_code",
    "Census Place Code": "census_place_code",
    "FIPS Place Code": "fips_place_code",
    "FIPS MCD Code": "fips_mcd_code",
    "Pop": "population",
    "CSA Code": "csa_code",
    "CBSA Code": "cbsa_code",
    "Footnote Code": "footnote_code",
    "Central City": "central_city",
    "Zip Code": "zip_code",
    "Region Code": "region_code",
    "Division Code": "division_code",
    "Place Name": "place_name",
}
ANNUAL_ONLY_COLUMNS = {"Number of Months Rep": "months_reported"}
MONTHLY_ONLY_COLUMNS = {"Source Code": "source_code"}


class PermitHeaderError(ValueError):
    """The file's header is not a layout this parser knows."""


@dataclass(frozen=True)
class PermitFile:
    url: str
    year: int
    # 0 for an annual file.
    month: int


def _clean(text: str) -> str:
    return " ".join(text.split())


def list_files(directory_html: str, current_year: int) -> list[PermitFile]:
    """The annual files from FIRST_ANNUAL_YEAR, and the monthly files of this year.

    Last year's monthly files stay until its annual file is listed, so December's figures
    are not left out between the new year and spring.
    """
    files: dict[str, PermitFile] = {}
    monthly_files: dict[str, PermitFile] = {}
    for name in sorted(set(re.findall(r'href="(ne[0-9]+[a-z]\.txt)"', directory_html))):
        url = f"{DIRECTORY_URL}{name}"
        annual = ANNUAL_NAME.fullmatch(name)
        monthly = MONTHLY_NAME.fullmatch(name)
        if annual and int(annual.group(1)) >= FIRST_ANNUAL_YEAR:
            files[name] = PermitFile(url, int(annual.group(1)), 0)
        elif monthly:
            year = 2000 + int(monthly.group(1))
            monthly_files[name] = PermitFile(url, year, int(monthly.group(2)))
    annual_years = {f.year for f in files.values()}
    for name, file in monthly_files.items():
        waiting_for_annual = (
            file.year == current_year - 1 and file.year not in annual_years
        )
        if file.year == current_year or waiting_for_annual:
            files[name] = file
    return list(files.values())


def column_names(row_one: list[str], row_two: list[str]) -> list[str]:
    """Each column's name: its two header cells joined, with a count block's group first.

    A count block is a Bldgs, Units and Value column. Its group name sits in the first row
    over one of the three, in the middle one today.
    """
    # The file ends its first header row early, once the last group has opened.
    top = [_clean(cell) for cell in row_one] + [""] * (len(row_two) - len(row_one))
    bottom = [_clean(cell) for cell in row_two]
    names = [
        f"{upper} {lower}".strip() for upper, lower in zip(top, bottom, strict=True)
    ]
    for start, lower in enumerate(bottom):
        if lower != "Bldgs":
            continue
        block = range(start, start + len(FIELDS))
        if [bottom[i] for i in block if i < len(bottom)] != list(FIELDS):
            continue
        group = " ".join(top[i] for i in block if top[i])
        for i in block:
            names[i] = f"{group} {bottom[i]}"
    return names


def count_fields(reported: bool) -> dict[str, str]:
    """Count column name to record field, such as `5+ units Units` to `units_5_plus`."""
    fields: dict[str, str] = {}
    for structure, short in STRUCTURES.items():
        for header, field in FIELDS.items():
            fields[f"{structure} {header}"] = f"{field}_{short}"
            if reported:
                fields[f"{structure} rep {header}"] = f"rep_{field}_{short}"
    return fields


def read_layout(names: list[str]) -> dict[str, str]:
    """Column name to record field, or PermitHeaderError when the names are not a known layout."""
    if "Number of Months Rep" in names:
        extra, reported = ANNUAL_ONLY_COLUMNS, True
    elif "Source Code" in names:
        extra, reported = MONTHLY_ONLY_COLUMNS, False
    else:
        raise PermitHeaderError(f"unknown layout, columns are {names}")
    expected = IDENTIFIER_COLUMNS | extra | count_fields(reported)
    unknown = [name for name in names if name not in expected]
    missing = [name for name in expected if name not in names]
    if unknown or missing or len(set(names)) != len(names):
        raise PermitHeaderError(f"unexpected columns {unknown}, missing {missing}")
    return expected


def parse_file(
    text: str, source: PermitFile, scraped_at: datetime
) -> list[BuildingPermitRecord]:
    rows = list(csv.reader(io.StringIO(text)))
    if len(rows) < 3:
        raise PermitHeaderError(f"{source.url} has no header rows or no data")
    names = column_names(rows[0], rows[1])
    fields = read_layout(names)
    records: list[BuildingPermitRecord] = []
    for row in rows[2:]:
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != len(names):
            raise PermitHeaderError(f"{source.url} has a row of {len(row)} cells")
        values = {
            fields[name]: cell.strip() or None
            for name, cell in zip(names, row, strict=True)
        }
        values.pop("survey_date")
        records.append(
            BuildingPermitRecord.model_validate(
                values
                | {
                    "year": source.year,
                    "month": source.month,
                    "source_url": source.url,
                    "scraped_at": scraped_at,
                }
            )
        )
    return records


def save(session: Session, records: list[BuildingPermitRecord]) -> None:
    for start in range(0, len(records), SAVE_CHUNK_ROWS):
        values = [r.model_dump() for r in records[start : start + SAVE_CHUNK_ROWS]]
        statement = pg_insert(BuildingPermit).values(values)
        keys = {"year", "month", "state_code", "place_id"}
        session.execute(
            statement.on_conflict_do_update(
                constraint="uq_building_permits_place",
                set_={
                    column: getattr(statement.excluded, column)
                    for column in values[0]
                    if column not in keys
                },
            )
        )


def _archive(
    archive: RawArchive, source: str, key: str, response: httpx.Response
) -> None:
    archive.add(
        source,
        key,
        ArchivedResponse(
            url=str(response.url),
            status=response.status_code,
            content_type=response.headers.get("Content-Type"),
            body=response.content,
            fetched_at=datetime.now(UTC),
            spider="census_permits",
        ),
    )


def _fetch(client: httpx.Client, source: PermitFile, archive: RawArchive) -> str:
    response = client.get(source.url)
    response.raise_for_status()
    _archive(archive, ARCHIVE_SOURCE, source.url, response)
    # The files are ASCII today. Latin-1 cannot fail on a stray byte.
    return response.content.decode("latin-1")


def run(
    client: httpx.Client | None = None,
    archive: RawArchive | None = None,
    today: datetime | None = None,
) -> tuple[int, list[str]]:
    """Fetch and save every file. Returns the rows saved and the URLs that failed."""
    archive = archive or RawArchive(archive_collection(get_db()))
    scraped_at = utc_now()
    current_year = (today or datetime.now(UTC)).year
    saved = 0
    failed: list[str] = []
    try:
        with client or httpx.Client(
            timeout=TIMEOUT_SECONDS, follow_redirects=True
        ) as http:
            listing = http.get(DIRECTORY_URL)
            listing.raise_for_status()
            _archive(archive, LISTING_ARCHIVE_SOURCE, DIRECTORY_URL, listing)
            files = list_files(listing.text, current_year)
            if not files:
                raise RuntimeError("the directory lists no permit files")
            with open_session() as session:
                for source in files:
                    try:
                        with logfire.span("census permits", url=source.url):
                            records = parse_file(
                                _fetch(http, source, archive), source, scraped_at
                            )
                            save(session, records)
                        session.commit()
                    except (httpx.HTTPError, ValueError, SQLAlchemyError) as exc:
                        session.rollback()
                        failed.append(source.url)
                        logfire.warning(
                            "permit file failed: {error}",
                            error=str(exc),
                            url=source.url,
                        )
                        continue
                    saved += len(records)
    finally:
        archive.flush()
    logfire.info("permits saved: {rows}, failed: {n}", rows=saved, n=len(failed))
    return saved, failed


def main() -> int:
    bootstrap("census-permits")
    try:
        _, failed = run()
    except (RuntimeError, httpx.HTTPError) as exc:
        logfire.error("census permits failed: {error}", error=str(exc))
        print(f"census_permits: {exc}", file=sys.stderr)
        return 1
    if failed:
        print(f"census_permits: {len(failed)} files failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
