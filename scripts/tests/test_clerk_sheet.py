from datetime import date
from pathlib import Path

import pytest

from scripts.ingest.clerk_sheet import parse_sheet
from scripts.models.election import ParsedRace, ParsedSheet, SheetParseError

FIXTURES = Path(__file__).parent / "fixtures" / "elections"


def sheet(name: str) -> ParsedSheet:
    return parse_sheet((FIXTURES / f"{name}.csv").read_text())


def race(parsed: ParsedSheet, office: str, ballot: str | None = None) -> ParsedRace:
    return next(
        r
        for r in parsed.races
        if r.office == office and (ballot is None or r.ballot == ballot)
    )


def turnout(parsed: ParsedSheet, measure: str, grouping: str = "total"):
    return next(
        t for t in parsed.turnout if t.measure == measure and t.grouping == grouping
    )


@pytest.mark.parametrize("path", sorted(FIXTURES.glob("*.csv")), ids=lambda p: p.stem)
def test_every_fixture_parses_with_a_date_and_something_in_it(path):
    parsed = parse_sheet(path.read_text())

    assert parsed.election_date.year >= 2015
    assert parsed.races or parsed.turnout


class TestTitle:
    def test_the_2015_title_gives_date_kind_and_status(self):
        parsed = sheet("2015-city")

        assert parsed.election_date == date(2015, 3, 10)
        assert parsed.kind == "city"
        assert parsed.status == "final"

    def test_preliminary_is_read_from_the_title(self):
        assert sheet("2024-municipal-preliminary").status == "preliminary"

    def test_a_recount_date_in_the_title_is_not_the_election_date(self):
        parsed = sheet("2017-municipal-recount")

        assert parsed.election_date == date(2017, 3, 14)
        assert parsed.note == "Revised after Recount"

    def test_a_recount_note_beside_a_candidate_is_not_a_race(self):
        parsed = sheet("2017-municipal-recount")

        at_large = [r for r in parsed.races if r.office == "Councilor At-Large"]
        assert len(at_large) == 1
        assert [c.candidate for c in at_large[0].results] == [
            "Catherine Patch",
            "Michael G. Balog",
            "Karen Liot Hill",
        ]
        assert not any("Recounted" in r.office for r in parsed.races)

    @pytest.mark.parametrize(
        ("name", "kind"),
        [
            ("2018-general-party-column", "general"),
            ("2018-primary-turnout-by-party", "primary"),
            ("2024-presidential-primary", "presidential"),
            ("2024-primary-side-by-side", "primary"),
        ],
    )
    def test_the_kind_of_election(self, name, kind):
        assert sheet(name).kind == kind

    def test_a_title_naming_no_election_kind_is_an_error(self):
        text = '"City of Lebanon\nFINAL RESULTS\nMarch 10, 2026"\nRACE,Candidate,WARD 1,WARD 2,WARD 3,TOTAL\n'

        with pytest.raises(SheetParseError, match="kind"):
            parse_sheet(text)

    def test_an_impossible_date_is_a_parse_error(self):
        text = '"City of Lebanon\nFINAL RESULTS\nFebruary 31, 2026 MUNICIPAL ELECTION"\nRACE,Candidate,WARD 1,WARD 2,WARD 3,TOTAL\n'

        with pytest.raises(SheetParseError, match="date"):
            parse_sheet(text)

    def test_a_sheet_with_no_title_is_an_error(self):
        with pytest.raises(SheetParseError):
            parse_sheet("RACE,Candidate,WARD 1,WARD 2,WARD 3,TOTAL\n")


class TestRaces:
    def test_a_single_block_sheet_reads_seats_term_and_ward_counts(self):
        council = race(sheet("2024-municipal-preliminary"), "Councilor At-Large")

        assert council.seats == 2
        assert council.term == "2 year term"
        first = council.results[0]
        assert first.candidate == "Timothy J. McNamara"
        assert first.wards == (282, 269, 235)
        assert first.total == 786

    def test_a_ward_race_leaves_the_other_wards_blank(self):
        ward_one = race(sheet("2024-municipal-preliminary"), "Ward 1 Councilor")

        assert ward_one.results[0].wards == (275, None, None)

    def test_a_write_in_row_is_marked(self):
        council = race(sheet("2024-municipal-preliminary"), "Councilor At-Large")

        assert [r.is_write_in for r in council.results] == [False, False, True]

    def test_2015_puts_the_term_in_the_candidate_cell(self):
        council = race(sheet("2015-city"), "Councilors At-Large")

        assert council.results[0].candidate == "Karen Liot Hill"
        assert council.results[0].term == "2 Yr Term"

    def test_yes_and_no_rows_make_a_ballot_question(self):
        question = race(sheet("2024-municipal-preliminary"), "Charter Amendment")

        assert question.kind == "question"
        assert [(r.candidate, r.total) for r in question.results] == [
            ("YES", 651),
            ("NO", 122),
        ]

    def test_school_articles_are_questions_with_the_requirement_in_the_text(self):
        parsed = sheet("2021-school-articles")
        article = next(r for r in parsed.races if r.office.startswith("ARTICLE 2"))

        assert article.kind == "question"
        assert "majority" in article.office

    def test_the_party_column_is_kept_for_a_general_election(self):
        governor = race(sheet("2018-general-party-column"), "Governor")

        assert {r.candidate: r.party for r in governor.results}["Chris Sununu"] == (
            "Republican"
        )

    def test_a_race_with_no_party_column_has_no_party(self):
        assert all(
            r.party is None
            for item in sheet("2024-municipal-preliminary").races
            for r in item.results
        )

    def test_a_side_by_side_primary_keeps_each_ballot_apart(self):
        parsed = sheet("2024-primary-side-by-side")

        democratic = race(parsed, "Governor", "Democratic")
        republican = race(parsed, "Governor", "Republican")
        assert democratic.results[0].candidate == "Joyce Craig"
        assert republican.results[0].candidate == "Kelly Ayotte"
        assert republican.results[0].wards == (142, 132, 119)

    def test_a_presidential_primary_has_a_race_for_each_ballot(self):
        parsed = sheet("2024-presidential-primary")

        assert {r.ballot for r in parsed.races} == {"Democratic", "Republican"}
        assert {r.office for r in parsed.races} == {"President"}
        haley = next(
            r
            for r in race(parsed, "President", "Republican").results
            if r.candidate == "Nikki Haley"
        )
        assert haley.wards == (401, 358, 364)

    def test_a_footnote_is_not_a_race(self):
        offices = [r.office for r in sheet("2024-municipal-preliminary").races]

        assert not any("write-in" in office.lower() for office in offices)


class TestTurnout:
    def test_a_labelled_row_gives_the_three_wards_and_the_sheet_total(self):
        parsed = sheet("2024-municipal-preliminary")

        assert turnout(parsed, "checklist").wards == (2994, 2943, 3056)
        assert turnout(parsed, "checklist").total == 8993
        assert turnout(parsed, "ballots").wards == (313, 314, 281)

    def test_a_ward_table_gives_checklist_and_ballots_with_no_total(self):
        parsed = sheet("2024-general-ward-table")

        assert turnout(parsed, "checklist").wards == (3477, 3698, 3797)
        assert turnout(parsed, "ballots").wards == (2583, 2873, 2792)
        assert turnout(parsed, "ballots").total is None

    def test_a_ward_table_does_not_leak_into_the_races(self):
        offices = [r.office for r in sheet("2024-general-ward-table").races]

        assert "Ward 1" not in offices

    def test_a_party_breakdown_keeps_each_party_and_the_total(self):
        parsed = sheet("2018-primary-turnout-by-party")

        assert turnout(parsed, "checklist").wards == (2858, 2752, 3068)
        assert turnout(parsed, "checklist", "Democrat").wards == (1213, 1236, 1333)
        assert turnout(parsed, "ballots").total == 1926
        assert turnout(parsed, "ballots", "Libertarian").wards == (2, 12, 1)

    def test_blank_cells_stay_blank_and_zero_stays_zero(self):
        parsed = sheet("2024-presidential-primary")

        registered = turnout(parsed, "checklist")
        assert registered.wards == (None, None, None)
        assert registered.total == 0
        assert turnout(parsed, "ballots").wards == (1254, 1254, 1177)

    def test_a_presidential_primary_with_no_counts_has_no_turnout(self):
        assert sheet("2016-presidential-primary").turnout == []


class TestYesNoInThePartyColumn:
    def test_both_answers_of_a_constitutional_question_are_kept(self):
        parsed = sheet("2022-general-yes-no-in-party-column")

        questions = [r for r in parsed.races if r.kind == "question"]
        assert len(questions) == 2
        first = questions[0]
        assert first.office == "Constitutional Questions Question #1"
        assert [(r.candidate, r.party, r.total) for r in first.results] == [
            ("Yes", None, 3625),
            ("No", None, 1648),
        ]
        assert first.results[1].wards == (551, 553, 544)

    def test_no_row_of_the_sheet_with_counts_is_dropped(self):
        parsed = sheet("2022-general-yes-no-in-party-column")

        assert all(len(r.results) >= 1 for r in parsed.races)
        assert sum(len(r.results) for r in parsed.races if r.kind == "question") == 4
