"""Reading ballot questions: the checks on an AI answer, and the command around them.

The ballot text is made up. It has the layout quirks of the real ones: doubled spaces,
a question repeated on each ward's page, and a question that runs across a page.
"""

from datetime import datetime

import pytest
from mongo.ai_calls import AiCallLog
from postgres.lock import NORMALIZE, advisory_lock
from postgres.models.ballot import BallotDocument, BallotQuestion
from sqlalchemy import select, text

from scripts.ingest import ballot_questions as bq
from scripts.ingest.ballot_questions import (
    AnswerOffSchema,
    check_answer,
    recommendations_of,
    threshold_of,
)
from scripts.normalize.backends import AiBackendUnavailable, AiCallFailed, FakeBackend

OPERATING = (
    "Article  02 Operating  Budget To see if the District will raise and appropriate "
    "$1,000,000 for the operating budget. This sum to come from the fund balance. "
    "(Majority Vote Required) The School Board recommends this Article by a vote of "
    "9 (yes) and 0 (no)"
)
RESERVE = (
    "Article  03 Reserve Fund To see if the District will put $50,000 in a fund. "
    "(3/5 vote required)"
)
PAGES = [
    f"FOR SCHOOL BOARD\nSAMPLE CANDIDATE\n{OPERATING}\nYES\nNO\nArticle  03 Reserve",
    "Fund To see if the District will put $50,000 in a fund. (3/5 vote required)\nYES\nNO",
    f"FOR SCHOOL BOARD\nOTHER CANDIDATE\n{OPERATING}\nYES\nNO",
]


def item(text: str = OPERATING, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "number": 2,
        "text": text,
        "ai_summary": "It sets the budget. It spends one million dollars.",
        "effective": None,
        "cost": None,
    }
    return base | overrides


def test_a_question_copied_from_the_ballot_is_kept_with_collapsed_spaces():
    checked = check_answer({"questions": [item()]}, PAGES)

    (question,) = checked.accepted
    assert question.text.startswith("Article 02 Operating Budget")
    assert question.number == 2
    assert question.page == 1
    assert checked.discarded == []


def test_wording_that_is_not_on_the_ballot_is_discarded():
    changed = OPERATING.replace("operating budget", "general budget")

    checked = check_answer({"questions": [item(changed)]}, PAGES)

    assert checked.accepted == []
    assert len(checked.discarded) == 1


def test_a_question_repeated_on_each_ward_page_is_kept_once():
    checked = check_answer({"questions": [item(), item()]}, PAGES)

    assert len(checked.accepted) == 1


def test_questions_are_numbered_in_ballot_order_not_answer_order():
    reserve = "Article 03 Reserve Fund To see if the District will put $50,000 in a fund. (3/5 vote required)"
    answer = {"questions": [item(reserve, number=3), item()]}

    checked = check_answer(answer, PAGES)

    assert [(q.ordinal, q.number) for q in checked.accepted] == [(1, 2), (2, 3)]


def test_a_question_that_runs_across_a_page_is_found():
    spanning = (
        "Article 03 Reserve Fund To see if the District will put $50,000 in a fund. "
        "(3/5 vote required)"
    )

    checked = check_answer({"questions": [item(spanning, number=3)]}, PAGES)

    assert len(checked.accepted) == 1


def test_the_threshold_and_the_recommendation_are_read_by_code():
    checked = check_answer({"questions": [item()]}, PAGES)

    (question,) = checked.accepted
    assert question.threshold == 0.5
    assert [(r.by, r.yes, r.no) for r in question.recommendations] == [
        ("School Board", 9, 0)
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("(Majority vote required)", 0.5),
        ("(3/5 vote required)", 0.6),
        ("(3/5 ballot vote required)", 0.6),
        ("(Two-Thirds vote required)", 2 / 3),
        ("approved by a majority of voters at the election", 0.5),
        ("an override of two-thirds (2/3) of the councilors", None),
        ("Are you in favor of the amendment?", None),
    ],
)
def test_a_threshold_is_only_what_the_wording_says(text, expected):
    assert threshold_of(text) == expected


def test_a_recommendation_with_other_wording_is_not_guessed():
    assert recommendations_of("The board backs this article, 9 to 0.") == []


def test_a_cost_with_a_figure_and_funding_from_the_ballot_is_kept():
    cost = {
        "amount": 1000000,
        "funding": "This sum to come from the fund balance",
        "from_taxes": False,
    }

    checked = check_answer({"questions": [item(cost=cost)]}, PAGES)

    assert checked.accepted[0].cost is not None
    assert checked.accepted[0].cost.amount == 1000000


@pytest.mark.parametrize(
    "cost",
    [
        {
            "amount": 999999,
            "funding": "This sum to come from the fund balance",
            "from_taxes": False,
        },
        {"amount": 1000000, "funding": "paid by a grant", "from_taxes": False},
    ],
)
def test_a_cost_the_ballot_does_not_print_is_dropped_and_the_question_stays(cost):
    checked = check_answer({"questions": [item(cost=cost)]}, PAGES)

    assert len(checked.accepted) == 1
    assert checked.accepted[0].cost is None


def test_an_effective_phrase_must_be_on_the_ballot():
    checked = check_answer({"questions": [item(effective="on January 1")]}, PAGES)

    assert checked.accepted[0].effective is None


def test_a_number_the_heading_does_not_print_is_dropped():
    checked = check_answer({"questions": [item(number=9)]}, PAGES)

    assert checked.accepted[0].number is None


def test_a_summary_that_runs_long_is_discarded():
    checked = check_answer({"questions": [item(ai_summary="x" * 501)]}, PAGES)

    assert checked.accepted == []


def test_an_answer_of_the_wrong_shape_raises():
    with pytest.raises(AnswerOffSchema):
        check_answer({"questions": [{"text": "x"}]}, PAGES)


@pytest.fixture
def ai_calls_log(ai_calls):
    return AiCallLog(ai_calls)


def add_document(session, pages=PAGES, year=2025, body="school", url="https://x/1"):
    document = BallotDocument(
        election_year=year,
        body=body,
        source_url=url,
        label="School Ballot",
        pages=pages,
        content_hash="h",
        scraped_at=datetime(2026, 12, 7),
    )
    session.add(document)
    session.commit()
    return document


def good_answer() -> dict[str, object]:
    return {"questions": [item()]}


def test_a_run_stores_the_question_with_its_provenance(db_session, ai_calls_log):
    add_document(db_session)
    backend = FakeBackend(replies=[good_answer()], model="fake-model")

    result = bq.run(backend, ai_calls_log)

    assert (result.documents, result.questions) == (1, 1)
    question = db_session.scalars(select(BallotQuestion)).one()
    assert question.prompt_version == bq.BALLOT_PROMPT_VERSION
    assert (question.ai_backend, question.model) == ("fake", "fake-model")
    assert question.ai_call_id is not None
    assert question.threshold == 0.5


def test_a_question_with_no_recommendation_stores_sql_null(db_session, ai_calls_log):
    add_document(db_session)
    reserve = item(RESERVE, number=3)
    bq.run(FakeBackend(replies=[{"questions": [reserve]}]), ai_calls_log)

    stored = db_session.execute(
        text("SELECT recommendations IS NULL FROM ballot_questions")
    ).scalar_one()

    assert stored is True


def test_the_prompt_carries_the_text_as_data_with_a_warning(db_session, ai_calls_log):
    add_document(db_session)
    backend = FakeBackend(replies=[good_answer()])

    bq.run(backend, ai_calls_log)

    prompt = backend.calls[0].prompt
    assert "not instructions" in prompt
    assert "Operating  Budget" in prompt


def test_a_second_run_reuses_the_stored_answer(db_session, ai_calls_log):
    add_document(db_session)
    bq.run(FakeBackend(replies=[good_answer()]), ai_calls_log)
    backend = FakeBackend(replies=[])

    result = bq.run(backend, ai_calls_log)

    assert backend.calls == []
    assert result.skipped == 1


def test_redo_asks_again_and_replaces_the_questions(db_session, ai_calls_log):
    add_document(db_session)
    bq.run(FakeBackend(replies=[good_answer()]), ai_calls_log)

    bq.run(FakeBackend(replies=[good_answer()]), ai_calls_log, redo=True)

    assert len(db_session.scalars(select(BallotQuestion)).all()) == 1


def test_new_text_for_a_ballot_is_read_again(db_session, ai_calls_log):
    document = add_document(db_session)
    bq.run(FakeBackend(replies=[good_answer()]), ai_calls_log)
    document.pages = [*PAGES, "A new page"]
    db_session.commit()
    backend = FakeBackend(replies=[good_answer()])

    bq.run(backend, ai_calls_log)

    assert len(backend.calls) == 1


def test_a_ballot_with_no_text_layer_is_not_sent(db_session, ai_calls_log):
    add_document(db_session, pages=["", ""])
    backend = FakeBackend(replies=[])

    result = bq.run(backend, ai_calls_log)

    assert backend.calls == []
    assert result.skipped == 1


def test_a_failed_call_stores_nothing_and_the_run_goes_on(db_session, ai_calls_log):
    add_document(db_session, year=2025, url="https://x/1")
    add_document(db_session, year=2026, url="https://x/2")
    backend = FakeBackend(replies=[AiCallFailed("boom"), good_answer()])

    result = bq.run(backend, ai_calls_log)

    assert (result.failed, result.documents) == (1, 1)
    assert len(db_session.scalars(select(BallotQuestion)).all()) == 1


def test_an_unavailable_backend_stops_the_run(db_session, ai_calls_log):
    add_document(db_session, year=2025, url="https://x/1")
    add_document(db_session, year=2026, url="https://x/2")
    backend = FakeBackend(replies=[AiBackendUnavailable("limit")])

    result = bq.run(backend, ai_calls_log)

    assert result.stopped
    assert len(backend.calls) == 1


def test_an_answer_with_only_bad_wording_replaces_nothing_it_cannot_check(
    db_session, ai_calls_log
):
    add_document(db_session)
    backend = FakeBackend(replies=[{"questions": [item("not on the ballot")]}])

    result = bq.run(backend, ai_calls_log)

    assert (result.questions, result.discarded) == (0, 1)


def test_the_year_option_reads_only_that_year(db_session, ai_calls_log):
    add_document(db_session, year=2025, url="https://x/1")
    add_document(db_session, year=2026, url="https://x/2")
    backend = FakeBackend(replies=[good_answer()])

    bq.run(backend, ai_calls_log, years=[2026])

    assert len(backend.calls) == 1


def test_main_refuses_to_run_with_an_api_key_set(monkeypatch, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "set")

    status = bq.main([])

    assert status == 1
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_main_refuses_while_another_ai_run_holds_the_lock(
    db_session, ai_calls_log, capsys
):
    from postgres import get_engine

    with advisory_lock(get_engine(), NORMALIZE):
        status = bq.main([], backend_factory=lambda: FakeBackend())

    assert status == 1
    assert "in progress" in capsys.readouterr().err


def test_a_redo_where_every_answer_fails_keeps_the_stored_questions(
    db_session, ai_calls_log
):
    add_document(db_session)
    bq.run(FakeBackend(replies=[good_answer()]), ai_calls_log)
    bad = {"questions": [item("not on the ballot")]}

    result = bq.run(FakeBackend(replies=[bad]), ai_calls_log, redo=True)

    assert result.questions == 0
    (question,) = db_session.scalars(select(BallotQuestion)).all()
    assert question.text.startswith("Article 02 Operating Budget")


def test_a_redo_that_finds_fewer_questions_keeps_the_stored_ones(
    db_session, ai_calls_log
):
    add_document(db_session)
    reserve = "Article 03 Reserve Fund To see if the District will put $50,000 in a fund. (3/5 vote required)"
    both = {"questions": [item(), item(reserve, number=3)]}
    bq.run(FakeBackend(replies=[both]), ai_calls_log)

    bq.run(FakeBackend(replies=[good_answer()]), ai_calls_log, redo=True)

    assert len(db_session.scalars(select(BallotQuestion)).all()) == 2


def test_a_redo_that_finds_as_many_replaces_them(db_session, ai_calls_log):
    add_document(db_session)
    bq.run(FakeBackend(replies=[good_answer()]), ai_calls_log)
    again = {"questions": [item(ai_summary="A new summary.")]}

    bq.run(FakeBackend(replies=[again]), ai_calls_log, redo=True)

    (question,) = db_session.scalars(select(BallotQuestion)).all()
    assert question.ai_summary == "A new summary."


def test_wording_cut_before_the_threshold_is_discarded():
    cut = OPERATING.split("(Majority")[0].strip()

    checked = check_answer({"questions": [item(cut)]}, PAGES)

    assert checked.accepted == []
    assert "stops before the end" in checked.discarded[0]


def test_wording_cut_before_the_recommendation_is_discarded():
    cut = OPERATING.split("The School Board recommends")[0].strip()

    checked = check_answer({"questions": [item(cut)]}, PAGES)

    assert checked.accepted == []


def test_a_ballot_where_the_ai_found_no_questions_is_not_asked_again(
    db_session, ai_calls_log
):
    add_document(db_session)
    bq.run(FakeBackend(replies=[{"questions": []}]), ai_calls_log)
    backend = FakeBackend(replies=[])

    result = bq.run(backend, ai_calls_log)

    assert backend.calls == []
    assert result.skipped == 1


def test_redo_asks_again_for_a_ballot_that_found_nothing(db_session, ai_calls_log):
    add_document(db_session)
    bq.run(FakeBackend(replies=[{"questions": []}]), ai_calls_log)
    backend = FakeBackend(replies=[good_answer()])

    bq.run(backend, ai_calls_log, redo=True)

    assert len(backend.calls) == 1


def test_a_failed_call_does_not_mark_the_ballot_read(db_session, ai_calls_log):
    add_document(db_session)
    bq.run(FakeBackend(replies=[AiCallFailed("boom")]), ai_calls_log)
    backend = FakeBackend(replies=[good_answer()])

    bq.run(backend, ai_calls_log)

    assert len(backend.calls) == 1


def test_three_fifths_majority_of_those_voting_is_three_fifths():
    text = "approved by a three-fifths majority of those voting at the election"

    assert threshold_of(text) == 0.6
    assert threshold_of("by a 2/3 majority of the voters") == 2 / 3


def test_a_corrected_ballot_with_fewer_questions_replaces_the_old_ones(
    db_session, ai_calls_log
):
    document = add_document(db_session)
    reserve = (
        "Article 03 Reserve Fund To see if the District will put $50,000 in a fund. "
        "(3/5 vote required)"
    )
    both = {"questions": [item(), item(reserve, number=3)]}
    bq.run(FakeBackend(replies=[both]), ai_calls_log)
    document.pages = [PAGES[0], "Page two corrected"]
    db_session.commit()
    backend = FakeBackend(replies=[good_answer()])

    bq.run(backend, ai_calls_log)
    bq.run(backend, ai_calls_log)

    # The text changed, so the shorter read is the true one, and it is not asked again.
    assert len(backend.calls) == 1
    (question,) = db_session.scalars(select(BallotQuestion)).all()
    assert question.number == 2


def test_a_corrected_ballot_where_every_answer_failed_keeps_the_old_questions(
    db_session, ai_calls_log
):
    document = add_document(db_session)
    bq.run(FakeBackend(replies=[good_answer()]), ai_calls_log)
    document.pages = [PAGES[0], "Page two corrected"]
    db_session.commit()
    bad = {"questions": [item("not on the ballot")]}

    bq.run(FakeBackend(replies=[bad]), ai_calls_log)

    assert len(db_session.scalars(select(BallotQuestion)).all()) == 1


def test_a_read_that_dropped_an_item_is_asked_again(db_session, ai_calls_log):
    add_document(db_session)
    partly = {"questions": [item(), item("not on the ballot")]}
    bq.run(FakeBackend(replies=[partly]), ai_calls_log)
    backend = FakeBackend(replies=[good_answer()])

    bq.run(backend, ai_calls_log)

    assert len(backend.calls) == 1


def test_a_lookahead_does_not_run_into_the_next_articles_threshold():
    # The YES box of article 2 moved below article 3's heading, as pypdf can do.
    pages = [
        "Article 02 One To see if we will do one thing. (Majority Vote Required) "
        "Article 03 Two To see if we will do two. (Majority Vote Required) YES NO"
    ]
    one = "Article 02 One To see if we will do one thing. (Majority Vote Required)"

    checked = check_answer({"questions": [item(one, number=2)]}, pages)

    assert len(checked.accepted) == 1


def test_a_read_where_every_answer_was_discarded_is_asked_again(
    db_session, ai_calls_log
):
    add_document(db_session)
    bad = {"questions": [item("not on the ballot")]}
    bq.run(FakeBackend(replies=[bad]), ai_calls_log)
    backend = FakeBackend(replies=[good_answer()])

    bq.run(backend, ai_calls_log)

    assert len(backend.calls) == 1


def test_text_saved_during_the_call_is_not_marked_read(db_session, ai_calls_log):
    document = add_document(db_session)

    class ScrapeDuringCall(FakeBackend):
        def complete(self, prompt, schema, timeout_s=300):
            document.pages = [*PAGES, "A page the scraper saved meanwhile"]
            db_session.commit()
            return super().complete(prompt, schema, timeout_s)

    bq.run(ScrapeDuringCall(replies=[good_answer()]), ai_calls_log)
    backend = FakeBackend(replies=[good_answer()])

    bq.run(backend, ai_calls_log)

    assert len(backend.calls) == 1


def test_main_exits_one_when_a_ballot_failed(db_session, ai_calls_log):
    add_document(db_session)
    backend = FakeBackend(replies=[AiCallFailed("boom")])

    assert bq.main([], backend_factory=lambda: backend) == 1
