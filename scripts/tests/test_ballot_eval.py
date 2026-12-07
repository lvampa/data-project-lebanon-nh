"""The labeled ballots, and the score of an extraction against them."""

import pytest

from scripts.ingest import ballot_eval
from scripts.ingest import ballot_questions as bq
from scripts.ingest.ballot_eval import Case, load_cases, run_eval, score
from scripts.normalize.backends import AiCallFailed, FakeBackend

CASES = load_cases()


def answer_for(case: Case, drop: int | None = None, add: str | None = None) -> dict:
    items = [
        {
            "number": label.number,
            "text": label.text,
            "ai_title": "A plain title",
            "ai_summary": "One sentence. Two sentences.",
            "effective": None,
            "cost": None,
        }
        for n, label in enumerate(case.questions)
        if n != drop
    ]
    if add:
        items.append(items[0] | {"text": add, "number": None})
    return {"questions": items}


def test_the_set_has_the_2025_and_2026_ballots():
    assert {case.name for case in CASES} >= {"2025-school", "2026-school"}
    assert sum(len(case.questions) for case in CASES) >= 15


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_every_label_is_wording_on_its_ballot_and_the_rules_agree_with_it(case):
    document = " ".join(bq.collapse(page) for page in case.pages)
    for label in case.questions:
        assert label.text in document
        assert bq.threshold_of(label.text) == label.threshold
        found = [
            {"by": r.by, "yes": r.yes, "no": r.no}
            for r in bq.recommendations_of(label.text)
        ]
        assert found == label.recommendations


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_an_answer_that_copies_every_label_passes(case):
    checked = bq.check_answer(answer_for(case), case.pages)

    result = score(case, checked)

    assert result.passed, result
    assert result.found == len(case.questions)


def test_a_missing_question_fails_the_case():
    case = CASES[0]
    checked = bq.check_answer(answer_for(case, drop=0), case.pages)

    result = score(case, checked)

    assert not result.passed
    assert len(result.missing) == 1


def test_a_question_nobody_labeled_fails_the_case():
    case = next(c for c in CASES if c.name == "2026-school")
    # Article 1, the election of officials, is on the ballot and is not a question.
    officials = bq.collapse(case.pages[0]).split("Article 02")[0]
    checked = bq.check_answer(answer_for(case, add=officials.strip()), case.pages)

    result = score(case, checked)

    assert not result.passed
    assert len(result.extra) == 1


def test_wording_cut_short_does_not_count_as_found():
    case = CASES[0]
    answer = answer_for(case)
    first = case.questions[0].text
    answer["questions"][0]["text"] = first[: len(first) // 2]

    result = score(case, bq.check_answer(answer, case.pages))

    assert not result.passed


def test_run_eval_makes_one_call_per_case_and_reports_pass():
    backend = FakeBackend(replies=[answer_for(case) for case in CASES])

    scores = run_eval(backend)

    assert len(backend.calls) == len(CASES)
    assert all(s.passed for s in scores)
    assert "PASS 2026-school" in ballot_eval.report(scores)


def test_the_command_exits_zero_when_the_prompt_passes(capsys):
    backend = FakeBackend(replies=[answer_for(case) for case in CASES])

    status = bq.main(["--eval"], backend_factory=lambda: backend)

    assert status == 0
    assert "FAIL" not in capsys.readouterr().out


def test_the_command_exits_one_when_a_case_fails(capsys):
    replies = [answer_for(case) for case in CASES]
    replies[0] = answer_for(CASES[0], drop=0)

    status = bq.main(["--eval"], backend_factory=lambda: FakeBackend(replies=replies))

    assert status == 1
    assert "FAIL" in capsys.readouterr().out


def test_the_command_exits_one_when_a_call_fails():
    backend = FakeBackend(replies=[AiCallFailed("boom")])

    assert bq.main(["--eval"], backend_factory=lambda: backend) == 1


def test_an_answer_of_the_wrong_shape_fails_the_case_instead_of_stopping_the_eval():
    replies = [{"questions": [{"text": "x"}]}, *[answer_for(c) for c in CASES[1:]]]

    scores = run_eval(FakeBackend(replies=replies))

    assert not scores[0].passed
    assert all(s.passed for s in scores[1:])
