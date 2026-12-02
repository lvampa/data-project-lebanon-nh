from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from postgres.models.election import (
    Election,
    ElectionRace,
    ElectionResult,
    ElectionSheet,
    ElectionTurnout,
)
from sqlalchemy import func, select, text

from scripts.scrape import clerk_results
from scripts.scrape.clerk_results import SITE, csv_url, run, sheet_links

FIXTURES = Path(__file__).parent / "fixtures" / "elections"
MUNICIPAL = (FIXTURES / "2024-municipal-preliminary.csv").read_text()
PRIMARY = (FIXTURES / "2018-primary-turnout-by-party.csv").read_text()
YEAR_PAGE = (FIXTURES / "year-page.html").read_text()
GOOGLE = "https://docs.google.com/spreadsheets/d/"
MUNICIPAL_URL = (
    f"{GOOGLE}e/2PACX-1vQv3vnPRf4ruw-PC-IWLiHP4ndWU0SUP2gD52_nkt7h7NZmIQWbVQpZ44"
    "etYOpZ4FbRTqvZTRTY-57f/pub?gid=1718344986&single=true&output=csv"
)
SECOND_URL = (
    f"{GOOGLE}16b0Qm6a8VSkPYC0_V70ErQJkxoxN3LvgSi2tZHXB2UY/pub"
    "?gid=1080394639&single=true&output=csv"
)


@pytest.mark.parametrize(
    ("published", "expected"),
    [
        (
            f"{GOOGLE}e/2PACX-1vSerg/pubhtml",
            f"{GOOGLE}e/2PACX-1vSerg/pub?output=csv",
        ),
        (
            f"{GOOGLE}e/2PACX-1vSXg/pubhtml?gid=1130505780&single=true",
            f"{GOOGLE}e/2PACX-1vSXg/pub?gid=1130505780&single=true&output=csv",
        ),
    ],
)
def test_the_csv_url_swaps_pubhtml_for_pub_with_output_csv(published, expected):
    assert csv_url(published) == expected


def test_a_2015_link_in_the_old_form_exports_from_the_sheet_address():
    old = "https://docs.google.com/spreadsheet/ccc?key=0AmABC123&usp=sharing"

    assert csv_url(old) == f"{GOOGLE}0AmABC123/export?format=csv"


def test_a_year_page_gives_each_sheet_once_with_the_best_label():
    links = sheet_links(YEAR_PAGE, f"{SITE}/1176")

    assert [link.csv_url for link in links] == [
        f"{GOOGLE}e/2PACX-1vSergvjZ7o8eJF02Kct_aMtEakD9fhIfW5QoZSKQc4QADDJRtBMDAdvjMIcsSp7duAk0W8wugcXRthI/pub?output=csv",
        SECOND_URL,
        MUNICIPAL_URL,
        f"{GOOGLE}0AmABC123/export?format=csv",
    ]
    # The same link appears twice, once with no text.
    assert links[1].label == "November 8, 2016"
    assert links[2].label == "School Election Results"
    assert all(link.page_url == f"{SITE}/1176" for link in links)


class FakeSite:
    """The year pages and the sheets, with no network."""

    def __init__(self, sheets: dict[str, str]) -> None:
        self.sheets = sheets
        # Links on the page that the sheet host does not serve.
        self.unlisted_links: list[str] = []
        self.requested: list[str] = []

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requested.append(url)
        if url.startswith(SITE):
            return httpx.Response(200, text=self._page())
        if url in self.sheets:
            return httpx.Response(200, text=self.sheets[url])
        return httpx.Response(404)

    def _page(self) -> str:
        anchors = "".join(
            f'<a href="{url.replace("/pub?", "/pubhtml?").replace("&output=csv", "")}">x</a>'
            for url in self.sheets
        )
        anchors += "".join(f'<a href="{url}">x</a>' for url in self.unlisted_links)
        return f"<html><body>{anchors}</body></html>"


def test_a_run_saves_each_sheet_with_its_source_url(db_session):
    site = FakeSite({MUNICIPAL_URL: MUNICIPAL, SECOND_URL: PRIMARY})
    archive = MagicMock()

    counts = run(site.client(), archive)

    assert (counts.saved, counts.unchanged, counts.failed) == (2, 0, [])
    sheets = db_session.scalars(select(ElectionSheet)).all()
    assert {sheet.source_url for sheet in sheets} == {MUNICIPAL_URL, SECOND_URL}
    assert {sheet.page_url for sheet in sheets} == {f"{SITE}/1925"}
    elections = db_session.scalars(select(Election)).all()
    assert {(e.election_date.isoformat(), e.kind) for e in elections} == {
        ("2024-03-12", "city"),
        ("2018-09-11", "primary"),
    }
    assert archive.add.call_count == 2
    archive.flush.assert_called_once()


def test_turnout_and_results_are_saved_with_blanks_as_null(db_session):
    run(FakeSite({MUNICIPAL_URL: MUNICIPAL}).client(), MagicMock())

    checklist = db_session.scalars(
        select(ElectionTurnout).where(ElectionTurnout.measure == "checklist")
    ).one()
    assert (checklist.ward_1, checklist.ward_2, checklist.ward_3) == (2994, 2943, 3056)
    ward_one = db_session.scalars(
        select(ElectionResult).where(ElectionResult.candidate == "Christian A. Simon")
    ).one()
    assert (ward_one.ward_1, ward_one.ward_2, ward_one.ward_3) == (275, None, None)


def test_a_second_run_with_the_same_sheets_changes_nothing(db_session):
    site = FakeSite({MUNICIPAL_URL: MUNICIPAL})
    run(site.client(), MagicMock())

    counts = run(site.client(), MagicMock())

    assert (counts.saved, counts.unchanged) == (0, 1)
    assert db_session.scalar(select(func.count()).select_from(ElectionSheet)) == 1


def test_a_corrected_sheet_replaces_its_races_and_drops_the_one_that_went(db_session):
    run(FakeSite({MUNICIPAL_URL: MUNICIPAL}).client(), MagicMock())
    before = db_session.scalar(select(func.count()).select_from(ElectionRace))
    corrected = MUNICIPAL.replace("PRELIMINARY", "FINAL").replace(
        "Ward 1 Moderator (1)", "Ward 1 Moderator (2)"
    )
    # The Ward 3 Councilor race is gone from the corrected sheet.
    corrected = corrected.replace("Karen Zook,,,232,232", "Karen Zook,,,2,2")

    counts = run(FakeSite({MUNICIPAL_URL: corrected}).client(), MagicMock())

    assert counts.saved == 1
    assert db_session.scalar(select(func.count()).select_from(ElectionRace)) == before
    sheet = db_session.scalars(select(ElectionSheet)).one()
    assert sheet.status == "final"
    moderator = db_session.scalars(
        select(ElectionRace).where(ElectionRace.office == "Ward 1 Moderator")
    ).one()
    assert moderator.seats == 2
    zook = db_session.scalars(
        select(ElectionResult.total).where(ElectionResult.candidate == "Karen Zook")
    ).one()
    assert zook == 2


def test_a_bad_sheet_is_counted_and_the_good_ones_are_still_saved(db_session):
    site = FakeSite(
        {SECOND_URL: "<html>Sign in to Google</html>", MUNICIPAL_URL: MUNICIPAL}
    )

    counts = run(site.client(), MagicMock())

    assert counts.saved == 1
    assert counts.failed == [SECOND_URL]
    assert db_session.scalar(select(func.count()).select_from(ElectionSheet)) == 1


def test_an_unreachable_sheet_is_counted_as_failed(db_session):
    site = FakeSite({MUNICIPAL_URL: MUNICIPAL})
    site.unlisted_links.append(f"{GOOGLE}x/pubhtml")

    counts = run(site.client(), MagicMock())

    assert counts.failed == [f"{GOOGLE}x/pub?output=csv"]
    assert counts.saved == 1


def test_main_exits_1_when_a_source_failed(monkeypatch):
    counts = clerk_results.RunCounts(failed=["https://example.com"])
    monkeypatch.setattr(clerk_results, "run", lambda: counts)

    assert clerk_results.main() == 1


def test_main_exits_0_when_every_source_saved(monkeypatch):
    monkeypatch.setattr(clerk_results, "run", lambda: clerk_results.RunCounts(saved=3))

    assert clerk_results.main() == 0


def test_a_year_page_with_no_sheet_links_is_a_failure(db_session):
    site = FakeSite({})

    counts = run(site.client(), MagicMock())

    assert len(counts.failed) == 12
    assert counts.failed[0] == f"{SITE}/594"


def test_a_bad_new_version_keeps_the_stored_rows_and_the_next_run_retries(db_session):
    run(FakeSite({MUNICIPAL_URL: MUNICIPAL}).client(), MagicMock())
    stored_hash = db_session.scalar(select(ElectionSheet.content_hash))
    races_before = db_session.scalar(select(func.count()).select_from(ElectionRace))

    broken = run(
        FakeSite({MUNICIPAL_URL: "<html>Sign in to Google</html>"}).client(),
        MagicMock(),
    )

    assert broken.failed == [MUNICIPAL_URL]
    assert db_session.scalar(select(ElectionSheet.content_hash)) == stored_hash
    assert (
        db_session.scalar(select(func.count()).select_from(ElectionRace))
        == races_before
    )
    # The sheet comes back, and is read again because its hash was never replaced.
    fixed = MUNICIPAL.replace("PRELIMINARY", "FINAL")
    retried = run(FakeSite({MUNICIPAL_URL: fixed}).client(), MagicMock())
    assert (retried.saved, retried.failed) == (1, [])


def test_a_sheet_that_parses_to_nothing_is_an_error_not_an_empty_replace(db_session):
    run(FakeSite({MUNICIPAL_URL: MUNICIPAL}).client(), MagicMock())
    races_before = db_session.scalar(select(func.count()).select_from(ElectionRace))
    title_only = MUNICIPAL.splitlines()[1] + '\n,,"RACE,Candidate,WARD 1"\n'

    counts = run(FakeSite({MUNICIPAL_URL: title_only}).client(), MagicMock())

    assert counts.failed == [MUNICIPAL_URL]
    assert (
        db_session.scalar(select(func.count()).select_from(ElectionRace))
        == races_before
    )


def test_a_failure_while_saving_rolls_back_the_new_hash_and_rows(
    db_session, monkeypatch
):
    run(FakeSite({MUNICIPAL_URL: MUNICIPAL}).client(), MagicMock())
    stored_hash = db_session.scalar(select(ElectionSheet.content_hash))

    def explode(session, record):
        session.execute(text("DELETE FROM election_races"))
        session.execute(text("SELECT no_such_column FROM elections"))

    monkeypatch.setattr(clerk_results, "save_sheet", explode)
    counts = run(
        FakeSite({MUNICIPAL_URL: MUNICIPAL.replace("PRELIMINARY", "FINAL")}).client(),
        MagicMock(),
    )

    assert counts.failed == [MUNICIPAL_URL]
    assert db_session.scalar(select(ElectionSheet.content_hash)) == stored_hash
    assert db_session.scalar(select(func.count()).select_from(ElectionRace)) > 0
