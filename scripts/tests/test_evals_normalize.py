"""The normalization suites, on their placeholder cases and FakeBackend."""

from dataclasses import replace

from scripts.evals.harness import run_suite
from scripts.evals.normalize import (
    INCIDENT_TYPE_SUITE,
    LOCATION_SUITE,
    PLACE_MATCH_SUITE,
    load_incident_types,
    load_locations,
    load_place_matches,
)
from scripts.normalize.backends import FakeBackend
from scripts.normalize.prompts import incident_type_prompt


def labels_of(case):
    assert case.metadata is not None
    return case.metadata


def raw_only_flagged(case):
    """A value that names a person in its raw text but not in its clean name."""
    return next(
        label.raw
        for label in labels_of(case)
        if label.names_person and not any(a.name_names_person for a in label.accept)
    )


def residence(case):
    """A value whose first accepted clean name names a person."""
    return next(label for label in labels_of(case) if label.accept[0].name_names_person)


def answered_as(case, raw, **fields):
    """The right answer, except for these fields of one value."""
    reply = location_answer(labels_of(case))
    for item in reply["items"]:
        if item["raw"] == raw:
            item.update(fields)
    return reply


def one_run(suite):
    return replace(suite, runs=1, needed=1)


def incident_answer(labels, override=None):
    override = override or {}
    return {
        "items": [
            {
                "raw": label.raw,
                "unsure": False,
                "normalized_type": override.get(label.raw, label.accept[0]),
            }
            for label in labels
        ]
    }


def location_answer(labels, flip_names_person=None):
    return {
        "items": [
            {
                "raw": label.raw,
                "unsure": False,
                "kind": label.accept[0].kind,
                "normalized_address": label.accept[0].address,
                "geocode_query": f"{label.accept[0].address}, Lebanon, NH",
                "street": "",
                "names_person": (not label.names_person)
                if label.raw == flip_names_person
                else label.names_person,
                "name_names_person": label.accept[0].name_names_person,
            }
            for label in labels
        ]
    }


def choice_for(case, ref):
    numbers = [
        n for n, c in enumerate(case.inputs.candidates, 1) if c.feature.ref == ref
    ]
    return {"choice": numbers[0] if numbers else 0, "reason": "placeholder"}


def test_every_suite_has_at_least_one_case():
    for load in (load_incident_types, load_locations, load_place_matches):
        assert load().cases


def test_the_normalization_suites_are_not_gated_while_their_cases_are_placeholders():
    assert not any(
        suite.gated
        for suite in (INCIDENT_TYPE_SUITE, LOCATION_SUITE, PLACE_MATCH_SUITE)
    )


def test_the_incident_type_suite_sends_the_production_prompt_and_passes_right_names():
    case = load_incident_types().cases[0]
    backend = FakeBackend(replies=[incident_answer(labels_of(case))])

    result = run_suite(one_run(INCIDENT_TYPE_SUITE), backend)

    assert result.passed
    assert backend.calls[0].prompt == incident_type_prompt(
        case.inputs.raw_values, case.inputs.names_in_use
    )


def test_a_wrong_incident_type_name_fails_and_names_the_raw_value():
    case = load_incident_types().cases[0]
    raw = labels_of(case)[0].raw
    reply = incident_answer(labels_of(case), override={raw: "Something else"})

    result = run_suite(one_run(INCIDENT_TYPE_SUITE), FakeBackend(replies=[reply]))

    assert not result.passed
    assert raw in " ".join(result.cases[0].why)


def test_a_location_answer_that_copies_the_labels_passes():
    case = load_locations().cases[0]

    result = run_suite(
        one_run(LOCATION_SUITE), FakeBackend(replies=[location_answer(labels_of(case))])
    )

    assert result.passed


def test_a_missed_person_flag_fails_the_names_person_assertion():
    case = load_locations().cases[0]
    flagged = raw_only_flagged(case)
    reply = location_answer(labels_of(case), flip_names_person=flagged)

    result = run_suite(one_run(LOCATION_SUITE), FakeBackend(replies=[reply]))

    why = " ".join(result.cases[0].why)
    assert not result.passed
    assert "names_person" in why
    assert flagged in why


def test_most_runs_decide_a_case_and_the_privacy_flags_need_every_run():
    for suite in (INCIDENT_TYPE_SUITE, LOCATION_SUITE, PLACE_MATCH_SUITE):
        assert (suite.runs, suite.needed) == (3, 2)
    assert LOCATION_SUITE.strict == {"names_person", "name_names_person"}


def test_a_missed_person_flag_in_one_of_three_runs_fails_the_case():
    case = load_locations().cases[0]
    flagged = raw_only_flagged(case)
    good = location_answer(labels_of(case))
    bad = location_answer(labels_of(case), flip_names_person=flagged)

    result = run_suite(LOCATION_SUITE, FakeBackend(replies=[good, bad, good]))

    assert not result.passed
    assert result.cases[0].strict_failures == 1


def test_a_value_left_out_fails_answered_and_not_the_privacy_flags():
    case = load_locations().cases[0]
    flagged = raw_only_flagged(case)
    reply = location_answer(labels_of(case))
    reply["items"] = [item for item in reply["items"] if item["raw"] != flagged]

    result = run_suite(one_run(LOCATION_SUITE), FakeBackend(replies=[reply]))

    why = " ".join(result.cases[0].why)
    assert not result.passed
    assert "answered" in why
    assert "names_person" not in why
    assert result.cases[0].strict_failures == 0


def test_names_person_scores_the_flag_production_acts_on():
    case = load_locations().cases[0]
    both = residence(case).raw
    reply = location_answer(labels_of(case), flip_names_person=both)

    result = run_suite(one_run(LOCATION_SUITE), FakeBackend(replies=[reply]))

    assert result.passed


def test_a_residence_answered_as_its_bare_street_passes():
    case = load_locations().cases[0]
    reply = answered_as(
        case,
        residence(case).raw,
        normalized_address="Placeholder Rd",
        kind="address",
        name_names_person=False,
    )

    assert run_suite(one_run(LOCATION_SUITE), FakeBackend(replies=[reply])).passed


def test_a_residence_name_called_safe_is_a_strict_failure():
    case = load_locations().cases[0]
    reply = answered_as(case, residence(case).raw, name_names_person=False)

    result = run_suite(one_run(LOCATION_SUITE), FakeBackend(replies=[reply]))

    assert "name_names_person (strict)" in " ".join(result.cases[0].why)
    assert result.cases[0].strict_failures == 1


def test_an_unknown_clean_name_called_safe_fails_for_a_person_value():
    case = load_locations().cases[0]
    reply = answered_as(
        case,
        residence(case).raw,
        normalized_address="J Doe Place",
        name_names_person=False,
    )

    result = run_suite(one_run(LOCATION_SUITE), FakeBackend(replies=[reply]))

    why = " ".join(result.cases[0].why)
    assert "name_names_person (strict)" in why
    assert "kind:" not in why


def test_the_labeled_place_match_passes():
    case = load_place_matches().cases[0]
    reply = choice_for(case, labels_of(case).ref)

    assert run_suite(one_run(PLACE_MATCH_SUITE), FakeBackend(replies=[reply])).passed


def test_a_wrong_place_pick_fails_as_a_wrong_pick():
    case = load_place_matches().cases[0]
    wrong = next(
        c.feature.ref
        for c in case.inputs.candidates
        if c.feature.ref != labels_of(case).ref
    )

    result = run_suite(
        one_run(PLACE_MATCH_SUITE), FakeBackend(replies=[choice_for(case, wrong)])
    )

    assert not result.passed
    assert "no_wrong_pick" in " ".join(result.cases[0].why)


def test_no_pick_fails_found_but_is_not_a_wrong_pick():
    result = run_suite(
        one_run(PLACE_MATCH_SUITE), FakeBackend(replies=[{"choice": 0, "reason": "x"}])
    )

    why = " ".join(result.cases[0].why)
    assert not result.passed
    assert "found" in why
    assert "no_wrong_pick" not in why
