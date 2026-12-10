from decimal import Decimal

import pytest
from postgres.models.budget_line_item import BudgetLineItem
from sqlalchemy import select

from scripts.ingest.budget_line_items import main
from scripts.ingest.budget_line_parser import BudgetParseError, parse_line_items

PAGE_HEADER = """BUDGET REPORT FOR CITY OF LEBANON
Calculations As Of 12/31/2025
GL Number
Description
2025
Amended Budget
2026
Requested
2026
Approved
"""

CAPITAL_PAGE_HEADER = """BUDGET REPORT FOR CITY OF LEBANON
Calculations As Of 12/31/2025
GL Number
Description
2026
Requested
2026
Approved
"""

PAGE_FOOTER = "01/19/2026 11:07 AM Page: 1/2\n"

ELECTIONS = """ELECTIONS
1100-4140-0030-1200-0000 TEMPORARY PT WAGES 1,000.50 2,000.00 1,500.00
1100-4140-0030-2200-0000 FICA & MEDICARE TAXES 200.00 300.00 300.00
    Total Department ELECTIONS: 1,200.50 2,300.00 1,800.00
"""

REPORT = (
    PAGE_HEADER
    + "CITY CLERK\nAppropriations\n"
    + ELECTIONS
    + "  Appropriations 1,200.50 2,300.00 1,800.00 \n"
    + "CITY CLERK (1,200.50) (2,300.00) (1,800.00)\n"
    + PAGE_FOOTER
)


def test_a_department_parses_into_line_items():
    parsed = parse_line_items(REPORT)

    first, second = parsed.line_items
    assert first.model_dump() == {
        "gl_number": "1100-4140-0030-1200-0000",
        "fund_code": "1100",
        "fund_name": "General Fund",
        "department": "ELECTIONS",
        "description": "TEMPORARY PT WAGES",
        "prior_year_amended": Decimal("1000.50"),
        "year_requested": Decimal("2000.00"),
        "year_approved": Decimal("1500.00"),
    }
    assert second.description == "FICA & MEDICARE TAXES"
    assert (parsed.departments, parsed.gl_rows) == (1, 2)


def test_negatives_whole_dollars_six_part_numbers_and_numbers_in_descriptions():
    text = """RENTS OF PROPERTY
2147-3503-0010-9530-0120 14 28 30 MAIN STREET (200.00) 0 1,500
2200-3110-0010-9010-0000-2200 WARRANT 55,400 96,500 96,500
    Total Department RENTS OF PROPERTY: 55,200 96,500 98,000
"""

    street, warrant = parse_line_items(text).line_items

    assert street.description == "14 28 30 MAIN STREET"
    assert street.prior_year_amended == Decimal("-200.00")
    assert street.year_approved == Decimal("1500")
    assert street.fund_name == "Properties Revolving Fund"
    assert warrant.gl_number == "2200-3110-0010-9010-0000-2200"
    assert warrant.fund_name == "Downtown Lebanon"


def test_a_department_continues_across_a_page_break():
    text = (
        "ELECTIONS\n"
        "1100-4140-0030-1200-0000 WAGES 1.00 1.00 1.00 \n"
        + PAGE_FOOTER
        + PAGE_HEADER
        + "CITY CLERK\nAppropriations\n"
        "1100-4140-0030-2200-0000 TAXES 2.00 2.00 2.00 \n"
        "    Total Department ELECTIONS: 3.00 3.00 3.00 \n"
    )

    parsed = parse_line_items(text)

    assert [item.department for item in parsed.line_items] == ["ELECTIONS"] * 2


def test_a_total_row_with_a_cut_off_name_keeps_the_full_heading():
    text = """OTHER SANITATION- LANDFILL GAS TO ENERGY
2108-4329-0000-5800-0000 TRAVEL 1.00 1.00 1.00
    Total Department OTHER SANITATION- LANDFILL GAS TO ENERG 1.00 1.00 1.00
"""

    [item] = parse_line_items(text).line_items

    assert item.department == "OTHER SANITATION- LANDFILL GAS TO ENERGY"
    assert item.fund_name == "Solid Waste"


def test_a_total_mismatch_names_the_department_and_the_difference():
    text = REPORT.replace(
        "Total Department ELECTIONS: 1,200.50 2,300.00 1,800.00",
        "Total Department ELECTIONS: 1,200.50 2,300.00 1,900.00",
    )

    with pytest.raises(
        BudgetParseError,
        match=r"ELECTIONS.*approved.*1800\.00.*1900\.00.*difference -100\.00",
    ):
        parse_line_items(text)


@pytest.mark.parametrize(
    "broken_row",
    [
        "1100-4140-0030-2200-0000 FICA & MEDICARE\nTAXES 200.00 300.00 300.00",
        "1100-4140-0030-2200-0000 FICA & MEDICARE TAXES 200.00 300.00",
    ],
    ids=["wrapped", "missing amount"],
)
def test_a_row_that_cannot_be_read_fails_the_parse(broken_row):
    row = "1100-4140-0030-2200-0000 FICA & MEDICARE TAXES 200.00 300.00 300.00"
    assert row in REPORT
    text = REPORT.replace(row, broken_row)

    with pytest.raises(BudgetParseError, match="1100-4140-0030-2200-0000"):
        parse_line_items(text)


def test_a_zero_row_under_an_unrecognized_page_header_is_not_dropped():
    # The totals cannot catch a skipped row that is all zeros.
    joined_header = PAGE_HEADER.replace("2025\nAmended Budget", "2025 Amended Budget")
    assert joined_header != PAGE_HEADER
    zero_page = joined_header + (
        "LIBRARY\n"
        "1100-4550-0000-1100-0000 WAGES 0.00 0.00 0.00\n"
        "    Total Department LIBRARY: 0.00 0.00 0.00\n"
    )

    with pytest.raises(BudgetParseError, match="1100-4550-0000-1100-0000"):
        parse_line_items(REPORT + zero_page)


@pytest.mark.parametrize(
    "text",
    [
        ELECTIONS.replace("ELECTIONS\n", "ELECTIONS\n\n"),
        ELECTIONS.removeprefix("ELECTIONS\n"),
    ],
    ids=["blank line above", "row on the first line"],
)
def test_a_row_with_no_department_heading_fails_the_parse(text):
    with pytest.raises(BudgetParseError, match="no department heading"):
        parse_line_items(text)


def test_rows_with_no_total_row_fail_the_parse():
    text = "ELECTIONS\n1100-4140-0030-1200-0000 WAGES 1.00 1.00 1.00 \n"

    with pytest.raises(BudgetParseError, match="ELECTIONS.*no Total Department"):
        parse_line_items(text)


def test_a_total_for_another_department_fails_the_parse():
    text = REPORT.replace("Total Department ELECTIONS", "Total Department LIBRARY")

    with pytest.raises(BudgetParseError, match="ELECTIONS.*LIBRARY"):
        parse_line_items(text)


def test_text_with_no_rows_fails_the_parse():
    with pytest.raises(BudgetParseError, match="No line item rows"):
        parse_line_items(PAGE_HEADER)


@pytest.mark.parametrize(
    ("report", "fund_name"),
    [
        (REPORT.replace("CITY CLERK\nApp", "PARKING FUND\nApp"), "PARKING FUND"),
        (REPORT, "Fund 9999"),
        (REPORT.replace("CITY CLERK\nApp", "INTERFUND TRANSFER\nApp"), "Fund 9999"),
        (REPORT.replace("CITY CLERK\nAppropriations", "Appropriations"), "Fund 9999"),
        (ELECTIONS, "Fund 9999"),
    ],
    ids=[
        "title names a fund",
        "title is a department",
        "fund only inside a word",
        "page with no title",
        "no page header",
    ],
)
def test_an_unknown_fund_is_named_and_logged(report, fund_name, capfire):
    parsed = parse_line_items(report.replace("1100-4140", "9999-4140"))

    assert [item.fund_name for item in parsed.line_items] == [fund_name] * 2
    [warning] = capfire.exporter.exported_spans_as_dict()
    assert warning["attributes"]["fund_code"] == "9999"
    assert warning["attributes"]["fund_name"] == fund_name


def test_capital_page_rows_are_counted_but_not_line_items():
    capital = (
        CAPITAL_PAGE_HEADER
        + "CIP\nEstimated Revenues\n"
        + "1455-3359-4312-2009-7208-1455 BRIDGE 100 100 \n"
        + "1455-3912-2200-2026-7206-1455 ROAD 200 \n"
    )

    parsed = parse_line_items(REPORT + capital)

    assert len(parsed.line_items) == 2
    assert (parsed.gl_rows, parsed.capital_rows) == (4, 2)


def test_an_account_printed_in_two_reports_is_stored_once():
    parsed = parse_line_items(REPORT + REPORT)

    assert len(parsed.line_items) == 2
    assert (parsed.gl_rows, parsed.repeated_rows) == (4, 2)


def test_an_account_printed_twice_with_different_amounts_fails_the_parse():
    changed = REPORT.replace("2,000.00 1,500.00", "2,000.00 1,400.00").replace(
        "2,300.00 1,800.00", "2,300.00 1,700.00"
    )

    with pytest.raises(BudgetParseError, match="1100-4140-0030-1200-0000"):
        parse_line_items(REPORT + changed)


def stored_items(db_session) -> list[BudgetLineItem]:
    query = select(BudgetLineItem).order_by(BudgetLineItem.gl_number)
    return list(db_session.scalars(query))


def test_the_command_stores_a_year_and_can_run_again(tmp_path, db_session):
    text_file = tmp_path / "2026-line_items.txt"
    text_file.write_text(REPORT)

    assert main(["2026", "--file", str(text_file)]) == 0
    assert main(["2026", "--file", str(text_file)]) == 0

    first, second = stored_items(db_session)
    assert (first.fiscal_year, first.department) == (2026, "ELECTIONS")
    assert first.year_approved == Decimal("1500.00")
    assert second.prior_year_amended == Decimal("200.00")


def test_the_command_writes_nothing_when_a_total_is_off(tmp_path, db_session, capsys):
    good_then_bad = REPORT + (
        "LIBRARY\n"
        "1100-4550-0000-1100-0000 WAGES 5.00 5.00 5.00 \n"
        "    Total Department LIBRARY: 6.00 5.00 5.00 \n"
    )
    text_file = tmp_path / "2026-line_items.txt"
    text_file.write_text(good_then_bad)

    assert main(["2026", "--file", str(text_file)]) == 1

    assert stored_items(db_session) == []
    assert "LIBRARY" in capsys.readouterr().err


def run_command(tmp_path, year: int, report: str) -> int:
    text_file = tmp_path / "line_items.txt"
    text_file.write_text(report)
    return main([str(year), "--file", str(text_file)])


@pytest.mark.parametrize(
    ("year", "report", "message"),
    [
        (2025, REPORT, "column header says 2026"),
        (2026, ELECTIONS, "no year in its column header"),
    ],
    ids=["another year", "no header"],
)
def test_the_command_writes_nothing_unless_the_header_has_the_year_asked_for(
    tmp_path, db_session, capsys, year, report, message
):
    assert run_command(tmp_path, year, report) == 1

    assert stored_items(db_session) == []
    assert message in capsys.readouterr().err


def test_the_command_says_how_to_get_a_missing_text_file(tmp_path, capsys):
    assert main(["2026", "--file", str(tmp_path / "missing.txt")]) == 1

    assert "download_budget_pdfs.py" in capsys.readouterr().err


def test_a_rerun_drops_rows_that_are_gone_from_that_year_only(tmp_path, db_session):
    report_2025 = REPORT.replace("2026\n", "2025\n")
    assert run_command(tmp_path, 2025, report_2025) == 0
    assert run_command(tmp_path, 2026, REPORT) == 0
    row = "1100-4140-0030-2200-0000 FICA & MEDICARE TAXES 200.00 300.00 300.00\n"
    assert row in REPORT
    without_row = REPORT.replace(row, "").replace(
        "1,200.50 2,300.00 1,800.00", "1,000.50 2,000.00 1,500.00"
    )

    assert run_command(tmp_path, 2026, without_row) == 0

    stored = [(item.fiscal_year, item.gl_number) for item in stored_items(db_session)]
    assert sorted(stored) == [
        (2025, "1100-4140-0030-1200-0000"),
        (2025, "1100-4140-0030-2200-0000"),
        (2026, "1100-4140-0030-1200-0000"),
    ]


def test_a_file_with_only_capital_rows_fails_instead_of_emptying_the_year():
    text = CAPITAL_PAGE_HEADER + "1455-3359-4312-2009-7208-1455 BRIDGE 100 100\n"

    with pytest.raises(BudgetParseError, match="No line item rows"):
        parse_line_items(text)
