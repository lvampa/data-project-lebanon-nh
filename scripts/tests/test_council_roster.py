from unittest.mock import MagicMock

import httpx
import pytest
from postgres.models.ballot import CouncilRosterMember
from sqlalchemy import select

from scripts.scrape.council_roster import PAGE_URL, RosterParseError, parse_roster, run

PAGE = """<html><body><h2 class="subhead1">City Councilors</h2><ul>
<li><a href="/1"><strong>Pat Example</strong></a><br>Mayor, Ward 1 (Term Expires: 3/27)</li>
<li><a href="/2">Sam Sample</a><br>Assistant Mayor, Ward 2 (Term Expires: 3/27)</li>
<li><a href="/3">Alex Placeholder</a><br>Councilor, At-Large (Term Expires: 3/28)</li>
</ul><h2>Meeting Time</h2><ul><li>Not a councilor</li></ul></body></html>"""


def test_each_councilor_has_a_role_seat_and_term_month():
    entries = parse_roster(PAGE)

    assert [(e.name, e.role, e.seat, e.term_ends) for e in entries] == [
        ("Pat Example", "Mayor", "Ward 1", "2027-03"),
        ("Sam Sample", "Assistant Mayor", "Ward 2", "2027-03"),
        ("Alex Placeholder", "Councilor", "At-large", "2028-03"),
    ]


def test_a_page_without_the_list_is_an_error_not_an_empty_roster():
    with pytest.raises(RosterParseError):
        parse_roster("<html><h2>City Councilors</h2></html>")


def test_a_line_in_a_new_format_is_an_error():
    page = PAGE.replace("(Term Expires: 3/27)", "(until March 2027)", 1)

    with pytest.raises(RosterParseError):
        parse_roster(page)


def test_a_run_replaces_the_roster(db_session):
    def client() -> httpx.Client:
        return httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, text=PAGE)
            )
        )

    archive = MagicMock()
    run(client(), archive)
    run(client(), archive)

    rows = db_session.scalars(select(CouncilRosterMember)).all()
    assert len(rows) == 3
    assert archive.add.call_args.args[1] == PAGE_URL
