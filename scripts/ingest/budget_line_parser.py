"""Parse the text of the city's Line Items budget PDF.

The printed "Total Department" rows are the proof: a parse is returned only if every
department adds up to its total in all three columns and every GL row was read.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal

import logfire

from scripts.models import BudgetLineItemRecord

AMOUNT = r"(\([\d,]+(?:\.\d{2})?\)|-?\d[\d,]*(?:\.\d{2})?)"
THREE_AMOUNTS = rf"{AMOUNT}\s+{AMOUNT}\s+{AMOUNT}"
GL_START = re.compile(r"\d{4}-\d{4}-")
LINE_ITEM = re.compile(rf"(\d{{4}}(?:-\d{{4}}){{4,5}})\s+(.+?)\s+{THREE_AMOUNTS}")
TOTAL_START = "Total Department"
# The report cuts a long department name off, and the colon with it.
DEPARTMENT_TOTAL = re.compile(rf"{TOTAL_START}\s+(.+?)\s*:?\s+{THREE_AMOUNTS}")
PAGE_START = "BUDGET REPORT FOR"
# Only pages with a prior year column have this header line. The capital projects
# page has two amount columns and no department totals.
PRIOR_YEAR_HEADER = "Amended Budget"
LAST_HEADER_LINE = "Approved"
SECTION_HEADINGS = ("Estimated Revenues", "Appropriations")

AMOUNT_COLUMNS = ("prior_year_amended", "year_requested", "year_approved")
FUND_NAMES = {
    "1100": "General Fund",
    "2108": "Solid Waste",
    "2110": "Water",
    "2115": "Wastewater",
    "2120": "Airport",
    # The report prints no name for these two.
    "2135": "Fund 2135",
    "2142": "Fund 2142",
    "2147": "Properties Revolving Fund",
    "2200": "Downtown Lebanon",
    "2210": "Airport Technology Park",
}
CAPITAL_FUND_CODES = range(1455, 1478)


class BudgetParseError(ValueError):
    """The text could not be read in full, or a department did not add up."""


@dataclass(frozen=True)
class ParsedBudget:
    line_items: list[BudgetLineItemRecord]
    departments: int
    gl_rows: int
    capital_rows: int
    repeated_rows: int
    # The years printed above the amount columns.
    header_years: frozenset[int]


@dataclass
class _Department:
    """The rows read since the last total row."""

    heading: str
    rows: list[BudgetLineItemRecord] = field(default_factory=list)


def parse_line_items(text: str) -> ParsedBudget:
    items: dict[str, BudgetLineItemRecord] = {}
    problems: list[str] = []
    departments = gl_rows = capital_rows = repeated_rows = 0
    department: _Department | None = None
    previous_line = page_title = ""
    has_prior_year = True
    unlisted_funds: dict[str, str] = {}
    lines = [line.strip() for line in text.splitlines()]

    for number, line in enumerate(lines, start=1):
        if line in SECTION_HEADINGS and _follows_header(lines, number - 2):
            page_title = previous_line

        if line.startswith(PAGE_START):
            page_title = ""
            has_prior_year = False
        elif line == PRIOR_YEAR_HEADER:
            has_prior_year = True

        if GL_START.match(line):
            gl_rows += 1
            match = LINE_ITEM.fullmatch(line)
            if not has_prior_year:
                # Capital rows have one or two amounts. Three means a line items
                # page whose header was not recognized.
                if match is None:
                    capital_rows += 1
                else:
                    problems.append(
                        f"Line {number}: three amounts on a page with no "
                        f"{PRIOR_YEAR_HEADER!r} header: {line!r}"
                    )
                continue
            department = department or _Department(heading=previous_line)
            if match is None:
                problems.append(f"Line {number}: cannot read the row {line!r}")
                continue
            gl_number, description, *amounts = match.groups()
            if not department.heading:
                problems.append(
                    f"Line {number}: no department heading above {gl_number}"
                )
                continue
            fund_code = gl_number[:4]
            fund_name = _fund_name(fund_code) or unlisted_funds.get(fund_code)
            if fund_name is None:
                fund_name = unlisted_funds[fund_code] = _unlisted_fund_name(
                    fund_code, page_title
                )
                logfire.warning(
                    "unknown fund code {fund_code}, named {fund_name}",
                    fund_code=fund_code,
                    fund_name=fund_name,
                )
            department.rows.append(
                BudgetLineItemRecord(
                    gl_number=gl_number,
                    fund_code=fund_code,
                    fund_name=fund_name,
                    department=department.heading,
                    description=description,
                    **dict(zip(AMOUNT_COLUMNS, map(_amount, amounts), strict=True)),
                )
            )
        elif line.startswith(TOTAL_START):
            match = DEPARTMENT_TOTAL.fullmatch(line)
            if match is None:
                problems.append(f"Line {number}: cannot read the total row {line!r}")
                continue
            name, *printed = match.groups()
            department = department or _Department(heading=name)
            problems += _check_total(
                department, name, [_amount(value) for value in printed], number
            )
            departments += 1
            for row in department.rows:
                seen = items.setdefault(row.gl_number, row)
                if seen is row:
                    continue
                repeated_rows += 1
                if seen != row:
                    problems.append(
                        f"{row.gl_number} is printed twice with different values"
                    )
            department = None

        previous_line = line

    if department is not None:
        problems.append(f"{department.heading}: no Total Department row after its rows")
    # The importer deletes a year's rows that are not in the parse, so an empty
    # one must never pass.
    if not items:
        problems.append("No line item rows found")
    if problems:
        raise BudgetParseError("\n".join(problems))

    return ParsedBudget(
        line_items=list(items.values()),
        departments=departments,
        gl_rows=gl_rows,
        capital_rows=capital_rows,
        repeated_rows=repeated_rows,
        header_years=_header_years(lines),
    )


def _header_years(lines: list[str]) -> frozenset[int]:
    return frozenset(
        int(above)
        for above, line in zip(lines, lines[1:], strict=False)
        if line == LAST_HEADER_LINE and above.isdigit()
    )


def _check_total(
    department: _Department, name: str, printed: list[Decimal], line_number: int
) -> list[str]:
    where = f"{department.heading} (line {line_number})"
    if not department.heading.startswith(name):
        return [f"{where}: the total row names {name}"]
    problems = []
    for column, expected in zip(AMOUNT_COLUMNS, printed, strict=True):
        parsed = sum((getattr(row, column) for row in department.rows), Decimal(0))
        if parsed != expected:
            label = column.removeprefix("year_")
            problems.append(
                f"{where}: {label} adds up to {parsed}, the report prints "
                f"{expected}, difference {parsed - expected}"
            )
    return problems


def _follows_header(lines: list[str], index: int) -> bool:
    """Whether the line at `index` is a page title, right under the column header."""
    return (
        index > 0
        and lines[index - 1] == LAST_HEADER_LINE
        and lines[index] not in SECTION_HEADINGS
    )


def _fund_name(code: str) -> str | None:
    if int(code) in CAPITAL_FUND_CODES:
        return "Capital and Airport Projects"
    return FUND_NAMES.get(code)


def _unlisted_fund_name(code: str, page_title: str) -> str:
    # Most page titles name a department, such as the city clerk's report.
    if page_title.endswith(" FUND"):
        return page_title
    return f"Fund {code}"


def _amount(printed: str) -> Decimal:
    digits = printed.strip("()").replace(",", "")
    value = Decimal(digits)
    return -value if printed.startswith("(") else value
