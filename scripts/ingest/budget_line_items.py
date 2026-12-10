"""Parse one year's line items text into budget_line_items.

Reads scripts/data/budgets/{year}-line_items.txt, which download_budget_pdfs.py
writes. Nothing is written unless every department adds up and the file is for that
year. Safe to run again: the year's rows end up matching the file.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import logfire
from bootstrap import bootstrap
from postgres import open_session
from postgres.models.budget_line_item import BudgetLineItem
from sqlalchemy import delete
from sqlalchemy.orm import Session

from scripts.ingest.budget_line_parser import (
    BudgetParseError,
    ParsedBudget,
    parse_line_items,
)
from scripts.ingest.import_budget_data import upsert_line_items
from scripts.models import BudgetLineItemRecord
from scripts.scrape.download_budget_pdfs import output_path


def main(argv: Sequence[str] | None = None) -> int:
    bootstrap("budget-line-items")
    args = _parse_args(argv)
    path = args.file or output_path(args.year, "line_items")
    if not path.exists():
        print(
            f"{path} not found. Run scripts/scrape/download_budget_pdfs.py first.",
            file=sys.stderr,
        )
        return 1
    try:
        parsed = parse_line_items(path.read_text(encoding="utf-8"))
        _check_header_year(parsed, args.year)
    except BudgetParseError as exc:
        logfire.error(
            "budget {year} did not parse: {problems}",
            year=args.year,
            problems=str(exc),
        )
        print(f"Nothing written for {args.year}.\n{exc}", file=sys.stderr)
        return 1

    with (
        logfire.span("import budget line items", fiscal_year=args.year),
        open_session() as session,
    ):
        stored = upsert_line_items(session, args.year, parsed.line_items)
        removed = _delete_dropped_line_items(session, args.year, parsed.line_items)
        session.commit()

    print(
        f"{args.year}: {stored} line items stored from {parsed.gl_rows} GL rows "
        f"({parsed.capital_rows} capital project rows skipped, "
        f"{parsed.repeated_rows} repeated), {removed} old rows removed. "
        f"All {parsed.departments} department totals match."
    )
    return 0


def _check_header_year(parsed: ParsedBudget, year: int) -> None:
    if not parsed.header_years:
        raise BudgetParseError("The file has no year in its column header.")
    if parsed.header_years != {year}:
        printed = ", ".join(map(str, sorted(parsed.header_years)))
        raise BudgetParseError(f"The column header says {printed}, not {year}.")


def _delete_dropped_line_items(
    session: Session, fiscal_year: int, kept: list[BudgetLineItemRecord]
) -> int:
    statement = (
        delete(BudgetLineItem)
        .where(
            BudgetLineItem.fiscal_year == fiscal_year,
            BudgetLineItem.gl_number.not_in([item.gl_number for item in kept]),
        )
        .returning(BudgetLineItem.id)
    )
    return len(session.scalars(statement).all())


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="budget-line-items",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("year", type=int, help="Fiscal year, such as 2026.")
    parser.add_argument("--file", type=Path, help="Read this text file instead.")
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.exit(main())
