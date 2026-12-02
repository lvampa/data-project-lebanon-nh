"""Census population estimates for Lebanon and the places the elections page compares it with.

    uv run python -m scripts.scrape.census_population

Two files on www2.census.gov, because no single one covers 2010 to 2025 on one base:

- sub-est2020int.csv: the 2010 to 2020 intercensal estimates, revised to agree with the
  2020 census. Its 2020 column is the census count, which is not read, so 2020 comes from
  the next file.
- sub-est2025.csv: vintage 2025, 2020 to 2025, on the 2020 base.

Each row keeps its vintage and base. The API (api.census.gov) has no place-level estimates
after vintage 2019 and needs a key, so it waits for the voting-age data it can supply.
A row is picked by its summary level and codes, never by name: a city appears under
several summary levels, and one name is shared by cities in other states.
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
    """Fetch both files and save them. Returns the number of rows saved."""
    scraped_at = utc_now()
    records: list[PopulationRecord] = []
    with client or httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=True) as http:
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
