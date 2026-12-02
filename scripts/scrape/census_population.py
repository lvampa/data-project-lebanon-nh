"""Census population estimates for Lebanon and the places the elections page compares it with.

    uv run python -m scripts.scrape.census_population

Three sources, because no single one covers 2010 to 2025 on one base:

- api.census.gov, vintage 2019: Lebanon only, 2010 to 2019, on the 2010 census base. The
  API has no place-level estimates after this vintage. It needs CENSUS_API_KEY.
- sub-est2020int.csv: the 2010 to 2020 intercensal estimates, revised to agree with the
  2020 census, so they join up with the next file.
- sub-est2025.csv: vintage 2025, 2020 to 2025, on the 2020 base.

Each row keeps its vintage and base. A series that crosses a change of base shows growth
that did not happen, so the export uses the 2020 base alone.
"""

import csv
import io
import sys
from dataclasses import dataclass
from datetime import datetime

import httpx
import logfire
from bootstrap import bootstrap
from postgres import open_session, utc_now
from postgres.models.population_estimate import PopulationEstimate
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from scripts.models import PopulationRecord
from scripts.settings import get_census_settings

API_URL = "https://api.census.gov/data/2019/pep/population"
API_VINTAGE = 2019
API_BASE = 2010
# DATE_CODE 1 and 2 are the 2010 census and the estimates base. 3 is July 1, 2010.
FIRST_ESTIMATE_DATE_CODE = 3
FIRST_ESTIMATE_YEAR = 2010

CSV_ROOT = "https://www2.census.gov/programs-surveys/popest/datasets"
TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class Geography:
    geoid: str
    name: str
    # The columns that pick this geography's row out of a Census CSV.
    sumlev: str
    state: str
    county: str
    place: str
    cousub: str


LEBANON = Geography("3341300", "Lebanon", "162", "33", "000", "41300", "00000")
# The places the page charts. Lebanon first, then the ones it is compared with.
GEOGRAPHIES = (
    LEBANON,
    Geography("33009", "Grafton County", "050", "33", "009", "00000", "00000"),
    Geography("33", "New Hampshire", "040", "33", "000", "00000", "00000"),
    Geography("3300933860", "Hanover", "061", "33", "009", "00000", "33860"),
    Geography("3312900", "Claremont", "162", "33", "000", "12900", "00000"),
)


@dataclass(frozen=True)
class CsvSource:
    url: str
    vintage: int
    estimates_base: int


# A new vintage is one new line here.
CSV_SOURCES = (
    CsvSource(
        f"{CSV_ROOT}/2010-2020/intercensal/cities/sub-est2020int.csv",
        vintage=2020,
        estimates_base=2020,
    ),
    CsvSource(
        f"{CSV_ROOT}/2020-2025/cities/totals/sub-est2025.csv",
        vintage=2025,
        estimates_base=2020,
    ),
)

ESTIMATE_PREFIX = "POPESTIMATE"


def parse_csv(
    text: str, source: CsvSource, scraped_at: datetime
) -> list[PopulationRecord]:
    """The yearly estimates of every geography on our list that the file carries."""
    wanted = {(g.sumlev, g.state, g.county, g.place, g.cousub): g for g in GEOGRAPHIES}
    records: list[PopulationRecord] = []
    for row in csv.DictReader(io.StringIO(text)):
        key = (row["SUMLEV"], row["STATE"], row["COUNTY"], row["PLACE"], row["COUSUB"])
        geography = wanted.get(key)
        if geography is None:
            continue
        for column, value in row.items():
            if not column.startswith(ESTIMATE_PREFIX) or not value:
                continue
            records.append(
                PopulationRecord(
                    geoid=geography.geoid,
                    name=geography.name,
                    year=int(column.removeprefix(ESTIMATE_PREFIX)),
                    population=int(value),
                    vintage=source.vintage,
                    estimates_base=source.estimates_base,
                    source_url=source.url,
                    scraped_at=scraped_at,
                )
            )
    return records


def parse_api(rows: list[list[str]], scraped_at: datetime) -> list[PopulationRecord]:
    """Lebanon's July 1 estimates from the API's list-of-lists JSON."""
    header, *body = rows
    population_at = header.index("POP")
    date_code_at = header.index("DATE_CODE")
    records: list[PopulationRecord] = []
    for row in body:
        date_code = int(row[date_code_at])
        if date_code < FIRST_ESTIMATE_DATE_CODE:
            continue
        records.append(
            PopulationRecord(
                geoid=LEBANON.geoid,
                name=LEBANON.name,
                year=FIRST_ESTIMATE_YEAR + date_code - FIRST_ESTIMATE_DATE_CODE,
                population=int(row[population_at]),
                vintage=API_VINTAGE,
                estimates_base=API_BASE,
                source_url=API_URL,
                scraped_at=scraped_at,
            )
        )
    return records


def fetch_api(client: httpx.Client, api_key: str) -> list[list[str]]:
    params = {
        "get": "NAME,POP,DATE_CODE",
        "for": f"place:{LEBANON.place}",
        "in": f"state:{LEBANON.state}",
        "key": api_key,
    }
    try:
        response = client.get(API_URL, params=params)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        # The library's message carries the URL, and the URL carries the key.
        raise RuntimeError(
            f"Census API request failed: {type(exc).__name__}"
            f" {getattr(getattr(exc, 'response', None), 'status_code', '')}".strip()
        ) from None
    return response.json()


def fetch_csv(client: httpx.Client, source: CsvSource) -> str:
    response = client.get(source.url)
    response.raise_for_status()
    # The files are Latin-1 (place names such as "Cañon City"), and only the codes are read.
    return response.content.decode("latin-1")


def save(session: Session, records: list[PopulationRecord]) -> None:
    values = [record.model_dump() for record in records]
    statement = pg_insert(PopulationEstimate).values(values)
    session.execute(
        statement.on_conflict_do_update(
            constraint="uq_population_geoid_year",
            set_={
                "name": statement.excluded.name,
                "population": statement.excluded.population,
                "estimates_base": statement.excluded.estimates_base,
                "source_url": statement.excluded.source_url,
                "scraped_at": statement.excluded.scraped_at,
            },
        )
    )


def run(client: httpx.Client | None = None) -> int:
    """Fetch every source and save it. Returns the number of rows saved."""
    # Before any request, so a missing key fails alone and loudly.
    api_key = get_census_settings().api_key.get_secret_value()
    scraped_at = utc_now()
    with client or httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=True) as http:
        with logfire.span("census api"):
            records = parse_api(fetch_api(http, api_key), scraped_at)
        for source in CSV_SOURCES:
            with logfire.span("census csv", url=source.url):
                records += parse_csv(fetch_csv(http, source), source, scraped_at)
    with open_session() as session:
        with logfire.span("save population", rows=len(records)):
            save(session, records)
        session.commit()
    logfire.info("population saved", rows=len(records))
    return len(records)


def main() -> int:
    bootstrap("census-population")
    try:
        run()
    except (ValidationError, RuntimeError, httpx.HTTPError) as exc:
        logfire.error("census population failed: {error}", error=str(exc))
        print(f"census_population: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
