"""The export's elections queries, run against the test database.

The queries live in files that report-gen includes, so this is the same SQL.
"""

from datetime import date, datetime
from pathlib import Path

from postgres.models.ballot import BallotDocument, BallotQuestion
from postgres.models.election import (
    Election,
    ElectionRace,
    ElectionResult,
    ElectionSheet,
    ElectionTurnout,
)
from postgres.models.population_estimate import PopulationEstimate
from sqlalchemy import text

SQL = (
    Path(__file__).resolve().parents[3]
    / "tools"
    / "report-gen"
    / "src"
    / "elections_sql"
)
NOW = datetime(2026, 12, 1)


def rows(session, name: str) -> list:
    return list(session.execute(text((SQL / name).read_text())).mappings())


def add_election(session, day: date, kind: str, *titles: str) -> list[ElectionSheet]:
    election = Election(election_date=day, kind=kind)
    session.add(election)
    session.flush()
    sheets = [
        ElectionSheet(
            election_id=election.id,
            source_url=f"https://example.com/{day}/{index}.csv",
            page_url="https://www.lebanonnh.gov/1925",
            label=title,
            title=title,
            content_hash="x",
            scraped_at=NOW,
        )
        for index, title in enumerate(titles)
    ]
    session.add_all(sheets)
    session.flush()
    return sheets


def test_a_municipal_sheet_sorts_before_the_school_sheet_of_its_day(db_session):
    add_election(db_session, date(2024, 3, 12), "city", "SCHOOL ELECTION", "MUNICIPAL")

    result = rows(db_session, "election_sheets.sql")

    assert [r["label"] for r in result] == ["MUNICIPAL", "SCHOOL ELECTION"]


def test_elections_come_out_by_date(db_session):
    add_election(db_session, date(2024, 3, 12), "city", "B")
    add_election(db_session, date(2015, 3, 10), "city", "A")

    result = rows(db_session, "election_sheets.sql")

    assert [str(r["election_date"]) for r in result] == ["2015-03-10", "2024-03-12"]


def test_turnout_reads_only_the_all_voters_rows(db_session):
    (sheet,) = add_election(db_session, date(2018, 9, 11), "primary", "T")
    db_session.add_all(
        [
            ElectionTurnout(
                sheet_id=sheet.id, measure="checklist", grouping="total", ward_1=10
            ),
            ElectionTurnout(
                sheet_id=sheet.id, measure="checklist", grouping="Democrat", ward_1=4
            ),
        ]
    )
    db_session.flush()

    result = rows(db_session, "election_turnout.sql")

    assert [(r["measure"], r["ward_1"], r["ward_2"]) for r in result] == [
        ("checklist", 10, None)
    ]


def add_race(session, sheet, position: int, office: str, *candidates: str) -> None:
    race = ElectionRace(
        sheet_id=sheet.id, position=position, kind="office", office=office
    )
    session.add(race)
    session.flush()
    session.add_all(
        ElectionResult(
            race_id=race.id, position=index, candidate=name, party="Democrat", ward_1=1
        )
        for index, name in enumerate(candidates)
    )
    session.flush()


def test_every_race_comes_out_in_sheet_order_and_carries_no_party(db_session):
    (city,) = add_election(db_session, date(2024, 3, 12), "city", "M")
    (general,) = add_election(db_session, date(2024, 11, 5), "general", "G")
    add_race(db_session, city, 1, "Second", "C")
    add_race(db_session, city, 0, "First", "A", "B")
    add_race(db_session, general, 0, "Governor", "D")

    result = rows(db_session, "election_races.sql")

    assert [(r["office"], r["candidate"]) for r in result] == [
        ("First", "A"),
        ("First", "B"),
        ("Second", "C"),
        ("Governor", "D"),
    ]
    assert "party" not in result[0]


def add_question(session, sheet, position: int, office: str) -> None:
    race = ElectionRace(
        sheet_id=sheet.id, position=position, kind="question", office=office
    )
    session.add(race)
    session.flush()
    session.add_all(
        ElectionResult(race_id=race.id, position=index, candidate=answer, ward_1=1)
        for index, answer in enumerate(["Yes", "No"])
    )
    session.flush()


def test_a_state_election_gives_its_races_and_questions(db_session):
    (general,) = add_election(db_session, date(2024, 11, 5), "general", "G")
    add_race(db_session, general, 0, "Governor", "D")
    add_question(db_session, general, 1, "Question 1")

    result = rows(db_session, "election_races.sql")

    assert {(r["office"], r["kind"], r["election_kind"]) for r in result} == {
        ("Governor", "office", "general"),
        ("Question 1", "question", "general"),
    }


def test_a_school_sheets_questions_say_so(db_session):
    (city, school) = add_election(
        db_session, date(2024, 3, 12), "city", "MUNICIPAL", "SCHOOL ELECTION"
    )
    add_question(db_session, city, 0, "Charter Amendment")
    add_question(db_session, school, 0, "ARTICLE 2")

    result = rows(db_session, "election_races.sql")

    assert {(r["office"], r["is_school"]) for r in result} == {
        ("Charter Amendment", False),
        ("ARTICLE 2", True),
    }


def test_ballot_questions_come_out_by_year_body_and_order(db_session):
    document = BallotDocument(
        election_year=2025,
        body="school",
        source_url="https://www.lebanonnh.gov/DocumentCenter/View/1",
        label="School Ballot",
        pages=["x"],
        content_hash="h",
        scraped_at=NOW,
    )
    db_session.add(document)
    db_session.flush()
    db_session.add_all(
        BallotQuestion(
            document_id=document.id,
            ordinal=ordinal,
            text=f"Wording {ordinal}",
            ai_title="Title",
            ai_summary="Summary.",
            recommendations=[{"by": "School Board", "yes": 9, "no": 0}],
            text_hash="t",
            prompt_version="p",
            ai_backend="fake",
            model="m",
            extracted_at=NOW,
        )
        for ordinal in (2, 1)
    )
    db_session.flush()

    result = rows(db_session, "ballot_questions.sql")

    assert [r["text"] for r in result] == ["Wording 1", "Wording 2"]
    assert '"yes": 9' in result[0]["recommendations"]


def test_each_ballots_questions_stay_together(db_session):
    def add(url: str, *ordinals: int) -> None:
        document = BallotDocument(
            election_year=2025,
            body="city",
            source_url=url,
            label="City Ballot",
            pages=["x"],
            content_hash="h",
            scraped_at=NOW,
        )
        db_session.add(document)
        db_session.flush()
        db_session.add_all(
            BallotQuestion(
                document_id=document.id,
                ordinal=n,
                text=f"{url} {n}",
                ai_title="T",
                ai_summary="S.",
                text_hash="t",
                prompt_version="p",
                ai_backend="fake",
                model="m",
                extracted_at=NOW,
            )
            for n in ordinals
        )
        db_session.flush()

    add("https://x/a", 1, 2)
    add("https://x/b", 1, 2)

    result = rows(db_session, "ballot_questions.sql")

    assert [r["text"] for r in result] == [
        "https://x/a 1",
        "https://x/a 2",
        "https://x/b 1",
        "https://x/b 2",
    ]
    assert len({r["document_id"] for r in result}) == 2


def estimate(
    geoid: str, name: str, year: int, population: int, vintage: int, base: int
):
    return PopulationEstimate(
        geoid=geoid,
        name=name,
        year=year,
        population=population,
        vintage=vintage,
        estimates_base=base,
        source_url="https://example.com",
        scraped_at=NOW,
    )


def test_population_is_the_2020_base_with_the_newest_vintage_for_a_year(db_session):
    db_session.add_all(
        [
            estimate("3341300", "Lebanon", 2015, 13665, 2019, 2010),
            estimate("3341300", "Lebanon", 2015, 13918, 2020, 2020),
            estimate("3341300", "Lebanon", 2021, 14992, 2025, 2020),
            estimate("3341300", "Lebanon", 2021, 15000, 2026, 2020),
        ]
    )
    db_session.flush()

    result = rows(db_session, "population.sql")

    assert [(r["year"], r["population"]) for r in result] == [
        (2015, 13918),
        (2021, 15000),
    ]
