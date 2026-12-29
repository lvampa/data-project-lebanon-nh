"""Load Lebanon's tax rates from the seed file into Postgres, by hand.

Run from the repo root, with Postgres up:

    uv run tax-rates

The seed is `tax_rates.csv`, copied from the City of Lebanon's tax rate history table.
Add a row to it each year the city sets a rate. A row for a year already loaded updates it.
"""

import csv
import sys
from decimal import Decimal
from pathlib import Path

import logfire
from bootstrap import bootstrap
from postgres import open_session
from postgres.models.tax_rate import TaxRate
from pydantic import BaseModel, ValidationError, field_validator, model_validator
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

SEED_FILE = Path(__file__).with_name("tax_rates.csv")


class TaxRateRecord(BaseModel):
    year: int
    municipal: Decimal
    county: Decimal
    local_school: Decimal
    state_school: Decimal
    total: Decimal
    ratio: Decimal | None = None
    source_url: str

    @field_validator("ratio", mode="before")
    @classmethod
    def blank_ratio_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @model_validator(mode="after")
    def parts_add_up_to_the_total(self) -> "TaxRateRecord":
        parts = self.municipal + self.county + self.local_school + self.state_school
        if parts != self.total:
            raise ValueError(f"{self.year}: the parts add to {parts}, not {self.total}")
        return self


def read_seed(path: Path = SEED_FILE) -> list[TaxRateRecord]:
    with path.open(newline="") as seed:
        return [TaxRateRecord.model_validate(row) for row in csv.DictReader(seed)]


def save(session: Session, records: list[TaxRateRecord]) -> None:
    statement = pg_insert(TaxRate).values([r.model_dump() for r in records])
    session.execute(
        statement.on_conflict_do_update(
            index_elements=[TaxRate.year],
            set_={
                column: getattr(statement.excluded, column)
                for column in (
                    "municipal",
                    "county",
                    "local_school",
                    "state_school",
                    "total",
                    "ratio",
                    "source_url",
                )
            },
        )
    )


def main() -> int:
    bootstrap("tax-rates")
    try:
        records = read_seed()
    except (ValidationError, OSError) as exc:
        logfire.error("tax rates seed is not valid: {error}", error=str(exc))
        print(f"tax-rates: {exc}", file=sys.stderr)
        return 1
    with open_session() as session:
        with logfire.span("save tax rates", rows=len(records)):
            save(session, records)
        session.commit()
    print(f"✓ {len(records)} tax rates saved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
