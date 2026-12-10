"""NH Office of Planning and Development housing supply, for every municipality.

    uv run python -m scripts.scrape.nh_housing_supply

One wide CSV: housing units by structure type and units permitted per year. OPD posts a new
file at a new link each January, so the link is read off the Housing Data page.

The file has two header rows. Row 1 labels each column, and row 2 names a group once, at the
group's first column. Columns are mapped by group and label, never by position, because the
layout shifts between years (2024 adds an MF column). A header that does not fit raises
HousingHeaderError, so figures are never filed under the wrong year or structure.
"""

import csv
import io
import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

import httpx
import logfire
from bootstrap import bootstrap
from bs4 import BeautifulSoup
from mongo.archive import ArchivedResponse, RawArchive, archive_collection
from mongo.client import get_db
from postgres import open_session, utc_now
from postgres.models.housing_supply import HousingSupply
from sqlalchemy import delete, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from scripts.models import HousingSupplyRecord

PAGE_URL = (
    "https://www.nheconomy.com/Office-of-Planning-and-Development/What-We-Do/"
    "State-Data-Center-(Census-Data)/Housing-Data"
)
ARCHIVE_SOURCE = "housing_supply_csv"
PAGE_ARCHIVE_SOURCE = "housing_supply_page"
TIMEOUT_SECONDS = 120
SAVE_CHUNK_ROWS = 2000

FIRST_PERMIT_YEAR = 2020
FIRST_BUILT_YEAR = 2021
ACS_YEAR = 2019
CENSUS_YEAR = 2020

MUNICIPALITY_COLUMNS = {
    "cousub": "cousub",
    "Town": "town",
    "County": "county",
    "Region": "region",
    "Region Name": "region_name",
}

STRUCTURES = {
    "SF": "sf",
    "2F": "2f",
    "Convert": "convert",
    "2F+Conv": "2f_conv",
    "3or4": "3_4",
    "5+": "5_plus",
    "MF": "mf",
    "MH": "mh",
}
ACS_STRUCTURES = {
    "1, detached": "detached_1",
    "1-2, attached": "attached_1_2",
    "3-4 unit": "3_4",
    "5 unit+": "5_plus",
    "Manuf": "mh",
}
PERMIT_METHOD_STRUCTURES = {"Units": "total", "SF": "sf", "MF": "mf", "MH": "mh"}

PERMIT_METHOD_GROUP = "Total Calculated from Permits Prior to Census"
ACS_GROUP = "ACS 2015-2019"
ACS_SPLIT_GROUP = "Calculated from ACS percentages"
BUILT_GROUP = re.compile(r"Total (\d{4}) Built")
PERMITS_GROUP = re.compile(r"(\d{4}) Permits")
PERMIT_METHOD_LABEL = re.compile(r"Total (Units|SF|MF|MH) (\d{4}) - Permit Method")
CENSUS_TOTAL_LABEL = "2020 Census Total Units"
TOTAL_LABEL = re.compile(r"Total\b", re.IGNORECASE)
PERCENT_LABEL = re.compile(r"(pct|percent)\b", re.IGNORECASE)


class HousingHeaderError(ValueError):
    """The CSV's header is not one this parser knows."""


@dataclass(frozen=True)
class Column:
    index: int
    year: int
    measure: str
    structure: str


def _clean(text: str) -> str:
    return " ".join(text.split())


def find_csv_url(page_html: str, page_url: str = PAGE_URL) -> str:
    soup = BeautifulSoup(page_html, "html.parser")
    links = {
        urljoin(page_url, str(anchor["href"]))
        for anchor in soup.find_all("a", href=True)
        if urlsplit(str(anchor["href"])).path.lower().endswith(".csv")
    }
    if len(links) != 1:
        raise RuntimeError(
            f"expected one CSV link on the housing page, found {len(links)}"
        )
    return links.pop()


def _structure(label: str, mapping: dict[str, str], group: str) -> str:
    if label in mapping:
        return mapping[label]
    raise HousingHeaderError(f"unknown column {label!r} in group {group!r}")


def classify(group: str, label: str) -> tuple[int, str, str] | None:
    """The year, measure and structure of a column, or None for one that is left out."""
    if PERCENT_LABEL.match(label):
        return None
    if label == CENSUS_TOTAL_LABEL:
        return CENSUS_YEAR, "units", "total"
    if group == PERMIT_METHOD_GROUP:
        match = PERMIT_METHOD_LABEL.fullmatch(label)
        if match is None:
            raise HousingHeaderError(f"unknown column {label!r} in group {group!r}")
        structure = PERMIT_METHOD_STRUCTURES[match.group(1)]
        return int(match.group(2)), "units_permit_method", structure
    if group == ACS_GROUP:
        return ACS_YEAR, "units_acs", _structure(label, ACS_STRUCTURES, group)
    if group == ACS_SPLIT_GROUP:
        return CENSUS_YEAR, "units", _structure(label, STRUCTURES, group)
    for pattern, measure in ((BUILT_GROUP, "units"), (PERMITS_GROUP, "permits")):
        match = pattern.fullmatch(group)
        if match:
            structure = (
                "total"
                if TOTAL_LABEL.match(label)
                else _structure(label, STRUCTURES, group)
            )
            return int(match.group(1)), measure, structure
    raise HousingHeaderError(f"unknown header group {group!r} for column {label!r}")


def read_header(
    labels: list[str], groups: list[str]
) -> tuple[dict[str, int], list[Column]]:
    """Municipality column indexes, and the figure columns with what each one holds."""
    labels = [_clean(label) for label in labels]
    # A spreadsheet export can leave off the trailing commas of the group row.
    groups = [_clean(group) for group in groups]
    groups += [""] * (len(labels) - len(groups))
    municipality: dict[str, int] = {}
    for name in MUNICIPALITY_COLUMNS:
        if name not in labels:
            raise HousingHeaderError(f"missing column {name!r}")
        municipality[name] = labels.index(name)

    columns: list[Column] = []
    seen: dict[tuple[int, str, str], int] = {}
    group = ""
    first_figure = municipality["Region Name"] + 1
    for index in range(first_figure, len(labels)):
        group = groups[index] or group
        if not labels[index]:
            continue
        found = classify(group, labels[index])
        if found is None:
            continue
        if found in seen:
            raise HousingHeaderError(
                f"columns {seen[found]} and {index} both hold {found}"
            )
        seen[found] = index
        columns.append(Column(index, *found))
    _require_groups(columns)
    return municipality, columns


def _require_groups(columns: list[Column]) -> None:
    """Every year up to the newest built year needs its groups, so a dropped one is caught.

    The newest year has units built but no permits yet, so permits are required up to the
    year before it.
    """
    present = {(c.year, c.measure) for c in columns}
    newest_built = max((c.year for c in columns if c.measure == "units"), default=0)
    expected = {
        (CENSUS_YEAR, "units_permit_method"),
        (ACS_YEAR, "units_acs"),
        (CENSUS_YEAR, "units"),
        *((year, "permits") for year in range(FIRST_PERMIT_YEAR, newest_built)),
        *((year, "units") for year in range(FIRST_BUILT_YEAR, newest_built + 1)),
    }
    missing = sorted(expected - present)
    if missing:
        raise HousingHeaderError(f"missing header groups: {missing}")


@dataclass(frozen=True)
class ParsedFile:
    records: list[HousingSupplyRecord]
    # The (year, measure) pairs the file has a column for, even where a cell is blank.
    covered: frozenset[tuple[int, str]]
    # The municipalities the file lists, by cousub.
    towns: frozenset[str]


def parse_csv(
    text: str, source_url: str, scraped_at: datetime
) -> list[HousingSupplyRecord]:
    return read_file(text, source_url, scraped_at).records


def read_file(text: str, source_url: str, scraped_at: datetime) -> ParsedFile:
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    if len(rows) < 3:
        raise HousingHeaderError("the file has no header rows or no data")
    municipality, columns = read_header(rows[0], rows[1])
    records: list[HousingSupplyRecord] = []
    seen_towns: set[str] = set()
    for row in rows[2:]:
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != len(rows[0]):
            raise HousingHeaderError(f"a row has {len(row)} cells, not {len(rows[0])}")
        town = {
            key: row[municipality[name]] for name, key in MUNICIPALITY_COLUMNS.items()
        }
        if not town["town"].strip():
            continue
        if town["cousub"] in seen_towns:
            raise HousingHeaderError(f"municipality {town['cousub']} appears twice")
        seen_towns.add(town["cousub"])
        for column in columns:
            cell = row[column.index].strip().replace(",", "")
            if not cell:
                continue
            records.append(
                HousingSupplyRecord(
                    **town,
                    year=column.year,
                    measure=column.measure,
                    structure=column.structure,
                    value=int(cell),
                    source_url=source_url,
                    scraped_at=scraped_at,
                )
            )
    covered = frozenset((column.year, column.measure) for column in columns)
    return ParsedFile(records, covered, frozenset(seen_towns))


def save(session: Session, records: list[HousingSupplyRecord]) -> None:
    for start in range(0, len(records), SAVE_CHUNK_ROWS):
        values = [r.model_dump() for r in records[start : start + SAVE_CHUNK_ROWS]]
        statement = pg_insert(HousingSupply).values(values)
        session.execute(
            statement.on_conflict_do_update(
                constraint="uq_housing_supply_figure",
                set_={
                    "town": statement.excluded.town,
                    "county": statement.excluded.county,
                    "region": statement.excluded.region,
                    "region_name": statement.excluded.region_name,
                    "value": statement.excluded.value,
                    "source_url": statement.excluded.source_url,
                    "scraped_at": statement.excluded.scraped_at,
                },
            )
        )


def drop_stale(session: Session, scraped_at: datetime, file: ParsedFile) -> int:
    """Delete the rows the file just saved did not produce, and return how many.

    Only a row for a year and measure the file still has, and for a town it still lists, can
    go. Every saved row carries this run's time, so a figure the file leaves out, such as a
    blanked cell, is a row in that scope with another time. Years the file no longer has,
    and towns it no longer lists, keep their rows, since the project keeps what it has read.
    """
    removed = session.execute(
        delete(HousingSupply)
        .where(
            HousingSupply.scraped_at != scraped_at,
            tuple_(HousingSupply.year, HousingSupply.measure).in_(file.covered),
            HousingSupply.cousub.in_(file.towns),
        )
        .returning(HousingSupply.cousub)
    )
    return len(removed.all())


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
            spider="nh_housing_supply",
        ),
    )


def run(client: httpx.Client | None = None, archive: RawArchive | None = None) -> int:
    """Fetch the current file and save it. Returns the number of rows saved."""
    archive = archive or RawArchive(archive_collection(get_db()))
    scraped_at = utc_now()
    with client or httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=True) as http:
        page = http.get(PAGE_URL)
        page.raise_for_status()
        _archive(archive, PAGE_ARCHIVE_SOURCE, PAGE_URL, page)
        csv_url = find_csv_url(page.text, str(page.url))
        response = http.get(csv_url)
        response.raise_for_status()
    _archive(archive, ARCHIVE_SOURCE, csv_url, response)
    archive.flush()
    parsed = read_file(response.content.decode("utf-8-sig"), csv_url, scraped_at)
    records = parsed.records
    if not records:
        raise HousingHeaderError("the file has no figures")
    with open_session() as session:
        with logfire.span("save housing supply", rows=len(records)):
            save(session, records)
            dropped = drop_stale(session, scraped_at, parsed)
        session.commit()
    logfire.info("housing supply saved", rows=len(records), dropped=dropped)
    return len(records)


def main() -> int:
    bootstrap("nh-housing-supply")
    try:
        run()
    except (ValueError, RuntimeError, httpx.HTTPError, SQLAlchemyError) as exc:
        logfire.error("housing supply failed: {error}", error=str(exc))
        print(f"nh_housing_supply: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
