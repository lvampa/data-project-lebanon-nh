"""Building normalization cases without hand labels, and the checks that keep real
text out of them. Source rows here are made up; "Qxname" stands for a real name."""

import json

import pytest
from locations.osm import Candidate, Feature

from scripts.evals.cli import SUITES
from scripts.evals.labels import (
    GATE_MINIMUMS,
    PLACEHOLDER_NUMBERS,
    Allowlist,
    LocationRow,
    check_cases,
    gate_shortfalls,
    leaks,
    location_template_items,
    place_match_label,
    scrub_location,
    unknown_tokens,
)

ALLOWLIST = Allowlist(
    streets=frozenset({"Example St", "Sample Ave"}),
    places=frozenset({"Example Market"}),
)


def test_the_committed_cases_hold_no_unknown_token():
    assert check_cases() == []


def test_a_name_beside_a_street_becomes_a_placeholder_and_the_street_stays():
    row = LocationRow(
        raw="QXNAME RESIDENCE, SAMPLE AVE",
        kind="place",
        normalized="Qxname Residence",
        street="Sample Ave",
        names_person=True,
        name_names_person=True,
    )

    scrubbed = scrub_location(row, ALLOWLIST)

    assert scrubbed is not None
    text = json.dumps(scrubbed.item)
    assert "qxname" not in text.lower()
    assert "SAMPLE AVE" in scrubbed.item["raw"]
    assert scrubbed.item["names_person"] is True
    assert leaks(text, scrubbed.replaced) == []


def test_a_house_number_becomes_a_placeholder_number():
    row = LocationRow(
        raw="4821 EXAMPLE ST",
        kind="address",
        normalized="4821 Example St",
        street="Example St",
        names_person=False,
        name_names_person=False,
    )

    scrubbed = scrub_location(row, ALLOWLIST)

    assert scrubbed is not None
    assert "4821" not in json.dumps(scrubbed.item)
    assert scrubbed.item["raw"].split()[0] in PLACEHOLDER_NUMBERS


def test_a_row_labeled_not_a_person_with_an_unknown_word_is_left_out():
    row = LocationRow(
        raw="QXNAME FORD, EXAMPLE ST",
        kind="place",
        normalized="Qxname Ford",
        street="Example St",
        names_person=False,
        name_names_person=False,
    )

    assert scrub_location(row, ALLOWLIST) is None


def test_a_swapped_token_left_in_a_case_is_a_leak():
    assert leaks('{"raw": "Qxname Residence"}', {"qxname"}) == ["qxname"]


def test_an_unknown_word_or_a_real_house_number_is_refused():
    found = unknown_tokens('{"raw": "4821 Qxname St"}', ALLOWLIST)

    assert set(found) == {"4821", "qxname"}


def test_template_items_cover_the_privacy_rules_and_use_only_placeholders():
    items = location_template_items()

    assert any(item["names_person"] for item in items)
    assert any(item["name_names_person"] for item in items)
    assert any(item["kind"] == "place" and not item["names_person"] for item in items)
    empty = Allowlist(streets=frozenset(), places=frozenset())
    assert unknown_tokens(json.dumps(items), empty) == []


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


@pytest.mark.parametrize(
    "suite",
    [s for s in SUITES.values() if s.gated and s.name in GATE_MINIMUMS],
    ids=lambda s: s.name,
)
def test_a_gated_normalization_suite_has_enough_cases(suite):
    assert gate_shortfalls(suite.name) == []


def test_the_placeholder_location_cases_are_not_enough_to_gate():
    assert gate_shortfalls("normalize-location")
