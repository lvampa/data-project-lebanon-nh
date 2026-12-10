"""Parse one year's line items text and upsert it into budget_line_items.

Reads scripts/data/budgets/{year}-line_items.txt, which download_budget_pdfs.py
writes. Nothing is written unless every department adds up. Safe to run again.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import logfire
from bootstrap import bootstrap
from postgres import open_session

from scripts.ingest.budget_line_parser import BudgetParseError, parse_line_items
from scripts.ingest.import_budget_data import upsert_line_items
from scripts.scrape.download_budget_pdfs import output_path


def main(argv: Sequence[str] | None = None) -> int:
    bootstrap("budget-line-items")
    args = _parse_args(argv)
    path = args.file or output_path(args.year, "line_items")
    try:
        parsed = parse_line_items(path.read_text(encoding="utf-8"))
    except BudgetParseError as exc:
        logfire.error("budget {year} did not parse", year=args.year)
        print(f"Nothing written for {args.year}.\n{exc}", file=sys.stderr)
        return 1

    with (
        logfire.span("import budget line items", fiscal_year=args.year),
        open_session() as session,
    ):
        stored = upsert_line_items(session, args.year, parsed.line_items)
        session.commit()

    print(
        f"{args.year}: {stored} line items stored from {parsed.gl_rows} GL rows "
        f"({parsed.capital_rows} capital project rows skipped, "
        f"{parsed.repeated_rows} repeated). "
        f"All {parsed.departments} department totals match."
    )
    return 0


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
