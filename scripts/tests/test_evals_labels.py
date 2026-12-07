"""Building normalization cases without hand labels, and the check that keeps real
text out of them. Names here are made up; "Qxname" stands for a real surname."""

import json

import pytest
from locations.osm import Candidate, Feature

from scripts.evals.cli import SUITES
from scripts.evals.labels import (
    GATE_MINIMUMS,
    PLACEHOLDER_PLACES,
    Allowlist,
    check_cases,
    gate_shortfalls,
    incident_type_problems,
    is_public_log_name,
    location_template_items,
    place_match_label,
    place_match_template_cases,
    unknown_words,
)

# A street named after a person, and a business.
ALLOWLIST = Allowlist(names=frozenset({"Qxname Rd", "Example Market"}))
EMPTY = Allowlist(names=frozenset())


def location_case(*raws):
    return {
        "name": "template-1",
        "streets": ["Example St"],
        "known_places": ["Example Market"],
        "items": [
            {
                "raw": raw,
                "accept": [
                    {
                        "address": "Example Market",
                        "kind": "place",
                        "name_names_person": False,
                    }
                ],
                "names_person": False,
            }
            for raw in raws
        ],
    }


def test_the_committed_cases_hold_no_unknown_word():
    assert check_cases() == []


def test_a_word_inside_a_whole_allowlisted_name_passes():
    assert unknown_words(location_case("10 QXNAME RD"), ALLOWLIST) == []


def test_a_word_from_an_allowlisted_name_used_outside_it_is_unknown():
    problems = unknown_words(location_case("QXNAME, EXAMPLE ST"), ALLOWLIST)

    assert len(problems) == 1
    assert "qxname" not in problems[0].lower()


def test_an_unknown_word_anywhere_in_the_case_is_refused():
    case = location_case("EXAMPLE MARKET")
    case["known_places"].append("Qxname Residence")

    assert unknown_words(case, ALLOWLIST)


def test_a_number_that_is_not_a_placeholder_is_refused():
    assert unknown_words(location_case("4821 EXAMPLE ST"), EMPTY)


def test_a_case_named_after_its_content_is_refused():
    case = location_case("EXAMPLE MARKET")
    case["name"] = "qxname-house"

    assert unknown_words(case, ALLOWLIST)


def test_a_real_shaped_pin_case_passes_with_map_ids_tags_and_house_numbers():
    case = {
        "name": "pin-1",
        "log_name": "Example Market",
        "street": "Qxname Rd",
        "candidates": [
            {
                "ref": "way/123456789",
                "name": "Example Market",
                "housenumber": "4821",
                "street": "Qxname Rd",
                "kind": "supermarket",
                "building": True,
                "lat": 43.64,
                "lng": -72.25,
                "meters_from_street": 18.5,
                "score": 0.93,
            }
        ],
        "expected_ref": "way/123456789",
    }

    assert unknown_words(case, ALLOWLIST) == []


def test_an_item_kind_outside_the_location_kinds_is_refused():
    case = location_case("EXAMPLE MARKET")
    case["items"][0]["accept"][0]["kind"] = "qxname"

    assert unknown_words(case, ALLOWLIST)


def test_a_log_name_is_public_only_as_a_whole_map_name_and_place_parts():
    assert is_public_log_name("Example Market Rear Entrance", ALLOWLIST)
    assert not is_public_log_name("Qxname Residence", ALLOWLIST)
    assert not is_public_log_name("Example Market Lot 9", ALLOWLIST)
    assert not is_public_log_name("Qxname", ALLOWLIST)


def test_location_templates_cover_the_privacy_rules_and_use_only_placeholders():
    items = location_template_items()

    names = [(i["names_person"], a) for i in items for a in i["accept"]]
    assert any(person and not a["name_names_person"] for person, a in names)
    assert any(a["name_names_person"] for _, a in names)
    assert any(not person and a["kind"] == "place" for person, a in names)
    case = {"name": "template-1", "streets": [], "known_places": [], "items": items}
    assert unknown_words(case, EMPTY) == []


def test_place_match_templates_include_a_list_with_no_right_candidate():
    cases = place_match_template_cases()

    assert any(case["expected_ref"] is None for case in cases)
    assert all(unknown_words(case, EMPTY) == [] for case in cases)


def candidate(ref, lat, lng):
    feature = Feature(ref, "Example Market", None, "Sample Ave", "shop", True, lat, lng)
    return Candidate(feature, meters_from_street=10.0, score=1.0)


# About 11 meters of latitude per 0.0001 degree.
PIN = (43.6400, -72.2500)


def test_a_pin_on_one_candidate_labels_that_candidate():
    near, far = candidate("way/1", 43.6401, -72.25), candidate("way/2", 43.65, -72.25)

    assert place_match_label(PIN, [near, far]) == "way/1"


def test_a_pin_far_from_every_candidate_labels_no_match():
    assert place_match_label(PIN, [candidate("way/2", 43.65, -72.25)]) is None


def test_a_pin_between_near_and_far_is_ambiguous():
    with pytest.raises(ValueError):
        place_match_label(PIN, [candidate("way/1", 43.6409, -72.25)])


def test_every_gated_normalization_suite_has_enough_cases():
    gated = [s for s in SUITES.values() if s.gated and s.name in GATE_MINIMUMS]

    for suite in gated:
        assert gate_shortfalls(suite.name) == [], suite.name


@pytest.mark.parametrize(
    "word",
    [
        "male",
        "female",
        "juvenile",
        "boy",
        "girl",
        "man",
        "woman",
        "child",
        "teen",
        "elderly",
        "m",
        "f",
    ],
)
def test_an_incident_type_with_a_word_about_a_person_is_refused(word):
    assert incident_type_problems(f"SAMPLE {word.upper()}") == [2]


def test_a_person_word_inside_a_longer_word_is_not_refused():
    assert incident_type_problems("MANHOLE BOYCOTT SAMPLE") == []


def test_parts_of_a_place_are_not_places_named_after_a_person(tmp_path):
    parts = [
        item
        for item in location_template_items()
        if all(a["address"] in PLACEHOLDER_PLACES for a in item["accept"])
    ]
    (tmp_path / "location").mkdir()
    (tmp_path / "location" / "template-1.json").write_text(json.dumps({"items": parts}))

    assert len(parts) >= 5
    assert "place_named_after_person: 0 of 5" in gate_shortfalls(
        "normalize-location", tmp_path
    )


def test_the_placeholder_location_cases_are_not_enough_to_gate():
    assert gate_shortfalls("normalize-location")
