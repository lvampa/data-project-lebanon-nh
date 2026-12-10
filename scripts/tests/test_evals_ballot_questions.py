"""The ballot question suite: its labeled cases, its scoring, and why a run fails."""

from dataclasses import replace

import pytest

from scripts.evals.ballot_questions import BALLOT_SUITE, load_dataset, score
from scripts.evals.harness import run_suite
from scripts.ingest import ballot_questions as bq
from scripts.normalize.backends import FakeBackend


def labels_of(case):
    return case.metadata


def answer_for(labels, drop=None, add=None):
    items = [
        {
            "number": label.number,
            "text": label.text,
            "ai_title": "A plain title",
            "ai_summary": "One sentence. Two sentences.",
            "effective": None,
            "cost": None,
        }
        for n, label in enumerate(labels)
        if n != drop
    ]
    if add:
        items.append(items[0] | {"text": add, "number": None})
    return {"questions": items}


def one_run(suite=BALLOT_SUITE):
    return replace(suite, runs=1, needed=1)


def test_the_set_has_the_2025_and_2026_ballots():
    cases = load_dataset().cases

    assert {case.name for case in cases} >= {"2025-school", "2026-school"}
    assert sum(len(labels_of(case)) for case in cases) >= 15


def test_every_label_is_wording_on_its_ballot_and_the_rules_agree_with_it():
    for case in load_dataset().cases:
        document = " ".join(bq.collapse(page) for page in case.inputs.pages)
        for label in labels_of(case):
            assert label.text in document
            assert bq.threshold_of(label.text) == label.threshold
            found = [
                {"by": r.by, "yes": r.yes, "no": r.no}
                for r in bq.recommendations_of(label.text)
            ]
            assert found == label.recommendations


def test_an_answer_that_copies_every_label_scores_as_passed():
    for case in load_dataset().cases:
        checked = bq.check_answer(answer_for(labels_of(case)), case.inputs.pages)

        result = score(labels_of(case), checked)

        assert result.passed, (case.name, result)


def test_a_missing_question_fails_the_score():
    case = load_dataset().cases[0]
    checked = bq.check_answer(answer_for(labels_of(case), drop=0), case.inputs.pages)

    result = score(labels_of(case), checked)

    assert not result.passed
    assert len(result.missing) == 1


def test_a_question_nobody_labeled_fails_the_score():
    case = next(c for c in load_dataset().cases if c.name == "2026-school")
    # Article 1, the election of officials, is on the ballot and is not a question.
    officials = bq.collapse(case.inputs.pages[0]).split("Article 02")[0]
    answer = answer_for(labels_of(case), add=officials.strip())

    result = score(labels_of(case), bq.check_answer(answer, case.inputs.pages))

    assert not result.passed
    assert len(result.extra) == 1


def test_wording_cut_short_does_not_count_as_found():
    case = load_dataset().cases[0]
    answer = answer_for(labels_of(case))
    first = labels_of(case)[0].text
    answer["questions"][0]["text"] = first[: len(first) // 2]

    assert not score(labels_of(case), bq.check_answer(answer, case.inputs.pages)).passed


def test_the_suite_passes_when_every_answer_copies_the_labels():
    cases = load_dataset().cases
    backend = FakeBackend(replies=[answer_for(labels_of(c)) for c in cases])

    result = run_suite(one_run(), backend)

    assert result.passed
    assert len(backend.calls) == len(cases)


def test_a_discarded_question_shows_its_discard_reason_in_the_report():
    cases = load_dataset().cases
    replies = [answer_for(labels_of(c)) for c in cases]
    replies[0]["questions"][0]["text"] = "Article 99 wording that is not on the ballot"

    result = run_suite(one_run(), FakeBackend(replies=replies))

    why = " ".join(result.cases[0].why)
    assert not result.cases[0].passed
    assert "found" in why
    assert "wording not on the ballot" in why


def test_an_answer_off_schema_fails_its_run_with_the_schema_error():
    cases = load_dataset().cases
    replies = [{"questions": [{"text": "x"}]}]
    replies += [answer_for(labels_of(c)) for c in cases[1:]]

    result = run_suite(one_run(), FakeBackend(replies=replies))

    assert not result.cases[0].passed
    assert "AnswerOffSchema" in result.cases[0].why[0]
    assert all(case.passed for case in result.cases[1:])


@pytest.mark.parametrize("field", ["number", "threshold"])
def test_a_wrong_field_fails_the_fields_assertion(field):
    case = load_dataset().cases[0]
    labels = [replace(labels_of(case)[0], **{field: 42}), *labels_of(case)[1:]]
    checked = bq.check_answer(answer_for(labels_of(case)), case.inputs.pages)

    result = score(labels, checked)

    assert not result.passed
    assert field in result.wrong[0]
