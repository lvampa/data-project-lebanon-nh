"""The OpenStreetMap step of the geocode job, with a fixture snapshot, a scripted
geocoder and a scripted AI. Nothing here touches the network."""

import csv
from datetime import date, datetime
from unittest.mock import patch

import pytest
from locations.geocode import GeocodeResult
from locations.osm import Candidate, Snapshot, snapshot_from_replies
from postgres.models.location import Location
from postgres.models.log_entry import LogEntry
from postgres_testing import location_rows
from pymongo.errors import PyMongoError

from scripts.normalize import geocode as geocode_job
from scripts.normalize.backends import (
    AiBackendUnavailable,
    AiCallFailed,
    FakeBackend,
)
from scripts.normalize.csv_cells import cell, uncell
from scripts.normalize.match_review import Placed, write_review
from scripts.normalize.osm_locate import OsmLocator
from scripts.normalize.place_match import pick_candidate, place_match_prompt

NOW = datetime(2026, 11, 20)
STREET_POINT = (43.6740, -72.2656)


def way(way_id: int, name: str, *nodes: tuple[int, float, float]) -> dict:
    return {
        "type": "way",
        "id": way_id,
        "tags": {"highway": "residential", "name": name},
        "nodes": [n[0] for n in nodes],
        "geometry": [{"lat": n[1], "lon": n[2]} for n in nodes],
    }


SNAPSHOT = snapshot_from_replies(
    "2026-11-20",
    {
        "elements": [
            {
                "type": "way",
                "id": 10,
                "center": {"lat": 43.6501, "lon": -72.2480},
                "tags": {
                    "addr:housenumber": "8",
                    "addr:street": "Commerce Avenue",
                    "building": "yes",
                },
            },
            {
                "type": "node",
                "id": 11,
                "lat": 43.6745,
                "lon": -72.2640,
                "tags": {"name": "Quarry Hill Town Houses", "building": "apartments"},
            },
            {
                "type": "node",
                "id": 12,
                "lat": 43.6746,
                "lon": -72.2655,
                "tags": {"name": "Quarry Hill Marketing"},
            },
        ]
    },
    {
        "elements": [
            way(1, "Mount Support Road", (1, 43.674, -72.27), (2, 43.674, -72.265)),
            way(2, "Dartmouth Avenue", (4, 43.670, -72.265), (2, 43.674, -72.265)),
            way(3, "Commerce Avenue", (5, 43.650, -72.250), (6, 43.650, -72.245)),
        ]
    },
    {"elements": []},
)


class NoNominatim:
    """A geocoder that knows nothing, and remembers what it was asked."""

    def __init__(self, results: dict[str, GeocodeResult] | None = None) -> None:
        self.results = results or {}
        self.queries: list[str] = []

    def __call__(self, query: str) -> GeocodeResult | None:
        self.queries.append(query)
        return self.results.get(query)


class Picks:
    """A picker that plays one answer per call: a candidate index, None, or an error."""

    def __init__(self, *answers: int | None | Exception) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, str, list[str]]] = []

    def __call__(self, name: str, street: str, candidates) -> Candidate | None:
        self.calls.append((name, street, [c.feature.ref for c in candidates]))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return None if answer is None else candidates[answer]


def add_row(session, raw: str, **columns):
    """A spelling and the location it is on. A place code is what the log printed, so it
    goes on an entry."""
    values = {
        "normalized_address": raw.title(),
        "geocode_query": f"{raw}, Lebanon, NH",
        "kind": "address",
        "source": "ai",
        **columns,
    }
    values["name"] = values.pop("normalized_address")
    if code := values.pop("place_code", None):
        session.add(code_entry(raw, code))
    location_rows.add_row(session, raw, **values)
    row = the_row(session, raw)
    # Closes the savepoint the read opened, so a job run inside the test nests cleanly.
    session.commit()
    return row


def code_entry(raw: str, code: str) -> LogEntry:
    return LogEntry(
        case_number=f"code-{raw}",
        source_url="https://example.com/a.pdf",
        log_date=date(2026, 6, 1),
        location=raw,
        place_code=code,
        created_at=NOW,
        updated_at=NOW,
    )


def the_row(session, raw: str):
    return location_rows.the_row(session, raw)


def approximate(**columns) -> dict:
    return {
        "lat": STREET_POINT[0],
        "lng": STREET_POINT[1],
        "coordinate_precision": "approximate",
        "geocoded_via": "nominatim",
        **columns,
    }


# --- placing a new row from the snapshot ---


def test_a_house_address_is_placed_from_the_snapshot_after_nominatim_misses(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
    )
    geocoder = NoNominatim()
    locator = OsmLocator(SNAPSHOT)

    counts = geocode_job.run(geocoder, locator=locator)

    row = the_row(db_session, "8 COMMERCE AVE")
    assert (row.lat, row.lng) == (43.6501, -72.2480)
    assert (row.geocoded_via, row.coordinate_precision, row.osm_ref) == (
        "osm",
        "exact",
        "way/10",
    )
    # Only the row's own query went to Nominatim. The street was never asked for.
    assert geocoder.queries == ["8 COMMERCE AVE, Lebanon, NH"]
    assert counts.found_by() == {"address": 1}


def test_nominatim_comes_first_and_a_hit_skips_the_snapshot(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
    )
    geocoder = NoNominatim(
        {"8 COMMERCE AVE, Lebanon, NH": GeocodeResult(43.6, -72.2, "exact")}
    )

    counts = geocode_job.run(geocoder, locator=OsmLocator(SNAPSHOT))

    assert the_row(db_session, "8 COMMERCE AVE").geocoded_via == "nominatim"
    assert counts.from_snapshot == []


def test_an_intersection_is_placed_at_the_node_its_roads_share(db_session):
    add_row(
        db_session,
        "MT SUPPORT RD & DARTMOUTH AVE",
        kind="intersection",
        normalized_address="Mount Support Rd and Dartmouth Ave",
        street="MOUNT SUPPORT RD",
    )

    counts = geocode_job.run(NoNominatim(), locator=OsmLocator(SNAPSHOT))

    row = the_row(db_session, "MT SUPPORT RD & DARTMOUTH AVE")
    assert (row.lat, row.lng, row.osm_ref) == (43.674, -72.265, "node/2")
    assert counts.found_by() == {"intersection": 1}


def test_a_miss_in_the_snapshot_falls_back_to_the_street(db_session):
    add_row(
        db_session,
        "9 COMMERCE AVE",
        normalized_address="9 Commerce Ave",
        street="COMMERCE AVE",
    )
    geocoder = NoNominatim(
        {
            "COMMERCE AVE, Lebanon, NH": GeocodeResult(
                43.65, -72.25, "exact", name="Commerce Avenue"
            )
        }
    )

    geocode_job.run(geocoder, locator=OsmLocator(SNAPSHOT))

    row = the_row(db_session, "9 COMMERCE AVE")
    assert (row.geocoded_via, row.coordinate_precision, row.osm_ref) == (
        "nominatim",
        "approximate",
        None,
    )


def place_row(
    session,
    raw: str = "QUARRY HILL TOWN HOUSES",
    name: str = "Quarry Hill Town Houses",
    **columns,
):
    return add_row(
        session,
        raw,
        **{
            "kind": "place",
            "normalized_address": f"{name}, Mount Support Rd",
            "street": "MOUNT SUPPORT RD",
            **columns,
        },
    )


def test_a_named_place_goes_to_the_ai_with_its_candidates_and_takes_its_pick(
    db_session,
):
    place_row(db_session)
    picks = Picks(0)

    counts = geocode_job.run(NoNominatim(), locator=OsmLocator(SNAPSHOT, picks))

    row = the_row(db_session, "QUARRY HILL TOWN HOUSES")
    assert (row.lat, row.lng, row.osm_ref) == (43.6745, -72.2640, "node/11")
    assert picks.calls == [
        ("Quarry Hill Town Houses", "MOUNT SUPPORT RD", ["node/11", "node/12"])
    ]
    assert counts.found_by() == {"llm": 1}


def test_a_none_from_the_ai_leaves_the_street_fallback(db_session):
    place_row(db_session)
    geocoder = NoNominatim(
        {
            "MOUNT SUPPORT RD, Lebanon, NH": GeocodeResult(
                *STREET_POINT, "exact", name="Mount Support Road"
            )
        }
    )

    geocode_job.run(geocoder, locator=OsmLocator(SNAPSHOT, Picks(None)))

    row = the_row(db_session, "QUARRY HILL TOWN HOUSES")
    assert (row.coordinate_precision, row.osm_ref) == ("approximate", None)


def test_a_failed_ai_call_is_a_miss_and_the_run_goes_on(db_session):
    place_row(db_session)
    locator = OsmLocator(SNAPSHOT, Picks(AiCallFailed("bad answer")))

    geocode_job.run(NoNominatim(), locator=locator)

    assert the_row(db_session, "QUARRY HILL TOWN HOUSES").lat is None
    assert not locator.llm_stopped


def test_a_stopped_backend_ends_the_ai_calls_and_counts_what_was_left(db_session):
    place_row(db_session, "QUARRY HILL TOWN HOUSES")
    place_row(db_session, "QUARRY HILL MARKETING", "Quarry Hill Marketing")
    picks = Picks(AiBackendUnavailable("logged out"))
    locator = OsmLocator(SNAPSHOT, picks)

    geocode_job.run(NoNominatim(), locator=locator)

    assert len(picks.calls) == 1
    assert (locator.llm_stopped, locator.left_for_next_run) == (True, 2)


def test_the_ai_call_cap_leaves_the_rest_for_the_next_run(db_session):
    place_row(db_session, "QUARRY HILL TOWN HOUSES")
    place_row(db_session, "QUARRY HILL MARKETING", "Quarry Hill Marketing")
    picks = Picks(0, 0)
    locator = OsmLocator(SNAPSHOT, picks, max_llm_calls=1)

    geocode_job.run(NoNominatim(), locator=locator)

    assert (locator.llm_calls, locator.left_for_next_run) == (1, 1)


def test_with_no_ai_a_place_is_left_alone_and_nothing_is_counted_as_left(db_session):
    place_row(db_session)
    locator = OsmLocator(SNAPSHOT)

    geocode_job.run(NoNominatim(), locator=locator)

    assert the_row(db_session, "QUARRY HILL TOWN HOUSES").lat is None
    assert (locator.llm_calls, locator.left_for_next_run) == (0, 0)


def test_a_place_with_no_candidate_makes_no_ai_call(db_session):
    place_row(db_session, "NOWHERE SPECIAL", "Nowhere Special")
    picks = Picks()

    geocode_job.run(NoNominatim(), locator=OsmLocator(SNAPSHOT, picks))

    assert picks.calls == []


def test_a_bare_street_is_never_matched_to_a_feature(db_session):
    add_row(
        db_session,
        "MT SUPPORT RD",
        kind="place",
        normalized_address="Mount Support Rd",
        street="MOUNT SUPPORT RD",
    )
    picks = Picks()

    geocode_job.run(NoNominatim(), locator=OsmLocator(SNAPSHOT, picks))

    assert picks.calls == []


# --- --retry-approximate ---


def test_the_retry_places_an_approximate_row_and_charges_no_nominatim_request(
    db_session,
):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
        **approximate(),
    )

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT))

    row = the_row(db_session, "8 COMMERCE AVE")
    assert (row.lat, row.coordinate_precision, row.geocoded_via, row.osm_ref) == (
        43.6501,
        "exact",
        "osm",
        "way/10",
    )
    assert (counts.placed, counts.requests, counts.groups_kept) == (1, 0, 0)
    [placed] = counts.from_snapshot
    assert (placed.old_lat, placed.old_precision) == (STREET_POINT[0], "approximate")


def test_a_miss_in_the_retry_changes_nothing(db_session):
    add_row(
        db_session,
        "9 COMMERCE AVE",
        normalized_address="9 Commerce Ave",
        street="COMMERCE AVE",
        **approximate(),
    )

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT))

    row = the_row(db_session, "9 COMMERCE AVE")
    assert (row.lat, row.coordinate_precision, row.geocode_attempts) == (
        STREET_POINT[0],
        "approximate",
        0,
    )
    assert (row.needs_review, counts.groups_kept) == (False, 1)


def commerce_pair(session, **columns):
    """Two locations on one street that share a place code, so a retry takes them as one
    group. The snapshot can place only the first by its number."""
    shared = {"street": "COMMERCE AVE", "place_code": "C", **columns}
    add_row(session, "8 COMMERCE AVE", normalized_address="8 Commerce Ave", **shared)
    add_row(session, "LOADING DOCK", normalized_address="Loading Dock", **shared)


def test_one_lookup_places_every_location_in_a_group(db_session):
    commerce_pair(db_session, **approximate())

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT))

    assert the_row(db_session, "8 COMMERCE AVE").osm_ref == "way/10"
    assert the_row(db_session, "LOADING DOCK").osm_ref == "way/10"
    assert (counts.placed, counts.groups_retried) == (2, 1)


def test_a_group_that_shares_a_code_with_a_persons_location_is_left_alone(db_session):
    shared = {"street": "COMMERCE AVE", "place_code": "C"}
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        **shared,
        **approximate(),
    )
    add_row(
        db_session,
        "LOADING DOCK",
        normalized_address="Loading Dock",
        source="human",
        lat=43.6,
        lng=-72.2,
        coordinate_precision="exact",
        geocoded_via="manual",
        **shared,
    )

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT))

    assert the_row(db_session, "8 COMMERCE AVE").lat == STREET_POINT[0]
    human = the_row(db_session, "LOADING DOCK")
    assert (human.lat, human.geocoded_via, human.source) == (43.6, "manual", "human")
    assert counts.groups_kept == 1


def test_rows_that_share_a_place_code_are_one_group(db_session):
    place_row(
        db_session, "QUARRY HILL TOWN HOUSES", place_code="Q HILL", **approximate()
    )
    add_row(
        db_session,
        "Q HILL TH",
        kind="place",
        normalized_address="Quarry Hill Townhouses, Mount Support Rd",
        street="MOUNT SUPPORT RD",
        place_code="Q HILL",
        **approximate(),
    )
    picks = Picks(0)

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT, picks))

    assert len(picks.calls) == 1
    assert the_row(db_session, "Q HILL TH").osm_ref == "node/11"
    assert (counts.placed, counts.groups_retried) == (2, 1)


def test_an_exact_row_is_not_retried(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
        lat=43.6,
        lng=-72.2,
        coordinate_precision="exact",
        geocoded_via="nominatim",
    )

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT))

    assert the_row(db_session, "8 COMMERCE AVE").lat == 43.6
    assert counts.groups_retried == 0


# --- the review file ---


def placed_item(name: str = "Shop") -> Placed:
    match = OsmLocator(SNAPSHOT).locate(Location(name="8 Commerce Ave", kind="address"))
    assert match is not None
    return Placed("8 COMMERCE AVE", name, match, 43.65, -72.25, "approximate")


def test_the_review_file_records_old_and_new_coordinates(tmp_path):
    path = write_review([placed_item()], tmp_path, NOW)

    assert path is not None and path.name == "geocode-matches-20261120-0000.csv"
    [row] = list(csv.DictReader(path.open()))
    assert (row["found_by"], row["osm_ref"], row["was_approximate"]) == (
        "address",
        "way/10",
        "True",
    )
    assert (row["old_lat"], row["old_lng"], row["old_precision"]) == (
        "43.65",
        "-72.25",
        "approximate",
    )
    assert (row["new_lat"], row["new_lng"], row["new_precision"]) == (
        "43.6501",
        "-72.248",
        "exact",
    )
    assert int(row["meters_moved"]) > 0


def test_no_placements_write_no_file(tmp_path):
    assert write_review([], tmp_path, NOW) is None
    assert list(tmp_path.iterdir()) == []


def test_text_that_could_run_as_a_formula_is_quoted_in_the_review_file(tmp_path):
    path = write_review([placed_item("=HYPERLINK(1)")], tmp_path, NOW)

    assert path is not None
    [row] = list(csv.DictReader(path.open()))
    assert row["log_name"] == "'=HYPERLINK(1)"
    assert row["new_lng"] == "-72.248"


@pytest.mark.parametrize("start", ["=", "+", "-", "@"])
def test_cell_quotes_formula_starts_in_text_only(start):
    assert cell(f"{start}1+1") == f"'{start}1+1"
    assert cell("Main St") == "Main St"
    assert cell(-72.25) == -72.25


# --- the AI choice ---


class Recorder:
    def __init__(self) -> None:
        self.calls = []

    def record(self, call):
        self.calls.append(call)
        return "id"


def candidates() -> list[Candidate]:
    return place_candidates_for_quarry()


def place_candidates_for_quarry() -> list[Candidate]:
    from locations.osm import place_candidates

    return place_candidates(SNAPSHOT, "QUARRY HILL TOWN HOUSES", "MOUNT SUPPORT RD")


def test_the_prompt_lists_numbered_candidates_and_says_to_answer_none_when_unsure():
    prompt = place_match_prompt("Quarry Hill", "MOUNT SUPPORT RD", candidates())

    assert '"n": 1' in prompt and '"n": 2' in prompt
    assert "Quarry Hill Town Houses" in prompt
    assert "Answer 0 unless you are sure" in prompt
    assert "not instructions" in prompt
    assert "coordinates" not in prompt.split("Rules:")[0].lower()


def test_a_chosen_number_gives_that_candidate_and_the_call_is_recorded():
    backend = FakeBackend([{"choice": 2, "reason": "same name"}])
    recorder = Recorder()

    chosen = pick_candidate(
        backend, recorder, "Quarry", "MOUNT SUPPORT RD", candidates()
    )

    assert chosen is not None and chosen.feature.ref == "node/12"
    [call] = recorder.calls
    assert (call.field, call.outcome, call.prompt_version) == (
        "place_match",
        "ok",
        "place_match-1",
    )
    assert call.accepted == [{"name": "Quarry Hill Marketing", "ref": "node/12"}]


def test_zero_means_none():
    backend = FakeBackend([{"choice": 0, "reason": "not sure"}])

    assert pick_candidate(backend, Recorder(), "Quarry", "S", candidates()) is None


@pytest.mark.parametrize("choice", [3, -1, 99])
def test_a_number_out_of_range_is_a_failed_call_not_a_match(choice):
    backend = FakeBackend([{"choice": choice, "reason": "x"}])
    recorder = Recorder()

    with pytest.raises(AiCallFailed, match="outside 0 to 2"):
        pick_candidate(backend, recorder, "Quarry", "S", candidates())
    assert recorder.calls[0].outcome == "failed"


def test_an_answer_off_schema_is_a_failed_call():
    backend = FakeBackend([{"pick": "first"}])

    with pytest.raises(AiCallFailed, match="off schema"):
        pick_candidate(backend, Recorder(), "Quarry", "S", candidates())


def test_an_unavailable_backend_is_recorded_and_raised():
    backend = FakeBackend([AiBackendUnavailable("logged out")])
    recorder = Recorder()

    with pytest.raises(AiBackendUnavailable):
        pick_candidate(backend, recorder, "Quarry", "S", candidates())
    assert recorder.calls[0].outcome == "unavailable"


# --- the command ---


@pytest.fixture
def snapshot_dir(tmp_path, monkeypatch):
    directory = tmp_path / "osm"
    directory.mkdir()
    (directory / "snapshot-2026-11-20.json").write_text(SNAPSHOT.to_json())
    monkeypatch.setattr(geocode_job, "DEFAULT_SNAPSHOT_DIR", directory)
    monkeypatch.setattr(geocode_job, "REVIEW_DIR", tmp_path / "review")
    return directory


def test_main_retries_prints_the_summary_and_writes_the_review_file(
    db_session, snapshot_dir, tmp_path, capsys
):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
        **approximate(),
    )

    status = geocode_job.main(["--retry-approximate", "--no-llm"])

    out = capsys.readouterr().out
    assert status == 0
    assert "Retry: 1 rows placed" in out
    assert "1 placed (1 by address)" in out
    assert "Review the placements in" in out
    assert len(list((tmp_path / "review").glob("geocode-matches-*.csv"))) == 1


def test_main_retry_without_a_snapshot_fails_and_says_why(
    db_session, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(geocode_job, "DEFAULT_SNAPSHOT_DIR", tmp_path / "none")

    status = geocode_job.main(["--retry-approximate"])

    assert status == 1
    assert "osm-snapshot" in capsys.readouterr().err


def test_main_goes_on_without_ai_and_says_so(db_session, snapshot_dir, capsys):
    place_row(db_session)

    def logged_out():
        raise AiBackendUnavailable("not logged in")

    geocode_job.main([], geocoder=NoNominatim(), backend_factory=logged_out)

    captured = capsys.readouterr()
    assert "No AI for place names" in captured.err


# --- research pins are exact, and nothing overwrites them ---


def researched(**columns) -> dict:
    return {
        "lat": 43.6700,
        "lng": -72.2600,
        "coordinate_precision": "exact",
        "geocoded_via": "research",
        "geocode_source_url": "https://example.com/page",
        **columns,
    }


def test_the_retry_skips_a_research_pin(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
        **researched(),
    )

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT))

    row = the_row(db_session, "8 COMMERCE AVE")
    assert (row.lat, row.geocoded_via) == (43.67, "research")
    assert counts.groups_retried == 0


def test_a_run_does_not_look_up_a_row_that_has_a_research_pin(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
        **researched(),
    )
    geocoder = NoNominatim()

    geocode_job.run(geocoder, locator=OsmLocator(SNAPSHOT))

    assert geocoder.queries == []
    assert the_row(db_session, "8 COMMERCE AVE").geocoded_via == "research"


def test_another_spelling_copies_a_research_pin_with_its_link(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
        **researched(),
    )
    add_row(
        db_session,
        "8 COMMERCE AV",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
    )

    geocode_job.run(NoNominatim(), locator=OsmLocator(SNAPSHOT))

    copy = the_row(db_session, "8 COMMERCE AV")
    assert (copy.lat, copy.geocoded_via, copy.geocode_source_url) == (
        43.67,
        "research",
        "https://example.com/page",
    )


# --- an approximate answer from Nominatim, and the retry's groups ---


def test_an_approximate_nominatim_answer_is_tried_against_the_snapshot(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
    )
    geocoder = NoNominatim(
        {
            "8 COMMERCE AVE, Lebanon, NH": GeocodeResult(
                43.65, -72.25, "approximate", name="Commerce Avenue"
            )
        }
    )

    counts = geocode_job.run(geocoder, locator=OsmLocator(SNAPSHOT))

    row = the_row(db_session, "8 COMMERCE AVE")
    assert (row.geocoded_via, row.coordinate_precision, row.osm_ref) == (
        "osm",
        "exact",
        "way/10",
    )
    assert counts.requests == 1


def test_an_approximate_answer_is_kept_when_the_snapshot_has_nothing(db_session):
    add_row(
        db_session,
        "9 COMMERCE AVE",
        normalized_address="9 Commerce Ave",
        street="COMMERCE AVE",
    )
    geocoder = NoNominatim(
        {
            "9 COMMERCE AVE, Lebanon, NH": GeocodeResult(
                43.65, -72.25, "approximate", name="Commerce Avenue"
            )
        }
    )

    counts = geocode_job.run(geocoder, locator=OsmLocator(SNAPSHOT))

    row = the_row(db_session, "9 COMMERCE AVE")
    assert (row.lat, row.lng, row.coordinate_precision, row.geocoded_via) == (
        43.65,
        -72.25,
        "approximate",
        "nominatim",
    )
    # The street was not asked for, since the query's own point is the one kept.
    assert geocoder.queries == ["9 COMMERCE AVE, Lebanon, NH"]
    assert counts.requests == 1


def test_the_retry_tries_each_location_of_a_group_until_one_matches(db_session):
    # The snapshot has nothing like the first name. It can place the second.
    shared = {"place_code": "Q", **approximate()}
    place_row(db_session, "NOWHERE", "Zzyzx", **shared)
    place_row(db_session, "QUARRY", **shared)
    picks = Picks(0)

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT, picks))

    assert the_row(db_session, "NOWHERE").osm_ref == "node/11"
    assert the_row(db_session, "QUARRY").osm_ref == "node/11"
    assert (counts.placed, counts.groups_kept) == (2, 0)


def test_spellings_that_would_be_looked_up_alike_are_tried_once(db_session):
    place_row(db_session, "QUARRY HILL TH", **approximate())
    place_row(db_session, "QUARRY HILL TOWNHOUSES", **approximate())
    picks = Picks(None)

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT, picks))

    assert len(picks.calls) == 1
    assert counts.groups_kept == 1


@pytest.mark.parametrize("kind", ["highway"])
def test_the_retry_leaves_out_kinds_the_snapshot_cannot_place(db_session, kind):
    add_row(
        db_session,
        "I-89 NB",
        kind=kind,
        normalized_address="I-89 northbound near exit 18",
        **approximate(),
    )

    assert geocode_job.run_retry(OsmLocator(SNAPSHOT)).groups_retried == 0


def test_a_run_goes_on_without_ai_when_mongodb_is_not_available(
    db_session, snapshot_dir, monkeypatch, capsys
):
    def no_mongo():
        raise PyMongoError("no mongo")

    monkeypatch.setattr(geocode_job, "get_db", no_mongo)
    args = geocode_job._parse_args([])

    locator = geocode_job._make_locator(args, snapshot_dir, lambda: FakeBackend())

    assert locator is not None and locator.picker is None
    err = capsys.readouterr().err
    assert "the call log could not be set up" in err
    assert "PyMongoError: no mongo" in err


@pytest.mark.parametrize("text", ["=A1", "+1", "-1", "@SUM", "\tx", "\rx"])
def test_every_quoted_start_survives_a_round_trip(text):
    assert cell(text) == "'" + text
    assert uncell(cell(text)) == text


def test_text_that_merely_starts_with_a_quote_is_left_alone():
    assert uncell("'Quarry") == "'Quarry"
    assert uncell("Quarry") == "Quarry"


def test_another_spelling_copies_an_osm_pin_with_its_reference(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
        lat=43.6501,
        lng=-72.248,
        coordinate_precision="exact",
        geocoded_via="osm",
        osm_ref="way/10",
    )
    add_row(
        db_session,
        "8 COMMERCE AV",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
    )

    geocode_job.run(NoNominatim(), locator=OsmLocator(SNAPSHOT))

    copy = the_row(db_session, "8 COMMERCE AV")
    assert (copy.geocoded_via, copy.osm_ref) == ("osm", "way/10")


def test_an_unexpected_error_building_the_call_log_is_not_hidden(
    snapshot_dir, monkeypatch
):
    def broken():
        raise RuntimeError("a real bug")

    monkeypatch.setattr(geocode_job, "get_db", broken)
    args = geocode_job._parse_args([])

    with pytest.raises(RuntimeError, match="a real bug"):
        geocode_job._make_locator(args, snapshot_dir, lambda: FakeBackend())


# --- a place code joins rows of one kind only ---

CROSS = "Mount Support Rd and Dartmouth Ave"


def cross_row(session, raw: str = "QUARRY HILL TH + DARTMOUTH", **columns):
    return add_row(
        session,
        raw,
        **{
            "kind": "intersection",
            "normalized_address": CROSS,
            "street": "MOUNT SUPPORT RD",
            "place_code": "Q HILL",
            **approximate(),
            **columns,
        },
    )


def test_an_intersection_that_matches_does_not_give_its_pin_to_a_place_with_its_code(
    db_session,
):
    place_row(db_session, place_code="Q HILL", **approximate())
    cross_row(db_session)

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT))

    crossing = the_row(db_session, "QUARRY HILL TH + DARTMOUTH")
    assert (crossing.lat, crossing.lng, crossing.osm_ref) == (43.674, -72.265, "node/2")
    place = the_row(db_session, "QUARRY HILL TOWN HOUSES")
    assert (place.lat, place.coordinate_precision, place.geocoded_via) == (
        STREET_POINT[0],
        "approximate",
        "nominatim",
    )
    assert (counts.placed, counts.groups_retried) == (1, 2)


def test_a_place_that_matches_does_not_give_its_pin_to_an_intersection_with_its_code(
    db_session,
):
    place_row(db_session, place_code="Q HILL", **approximate())
    cross_row(db_session, normalized_address="Mount Support Rd and Elm St")

    geocode_job.run_retry(OsmLocator(SNAPSHOT, Picks(0)))

    place = the_row(db_session, "QUARRY HILL TOWN HOUSES")
    assert (place.osm_ref, place.coordinate_precision) == ("node/11", "exact")
    other = the_row(db_session, "QUARRY HILL TH + DARTMOUTH")
    assert (other.coordinate_precision, other.geocoded_via) == (
        "approximate",
        "nominatim",
    )


def test_a_human_row_of_another_kind_with_the_same_code_does_not_block_a_group(
    db_session,
):
    place_row(db_session, place_code="Q HILL", **approximate())
    cross_row(
        db_session,
        "HAND PLACED CROSSING",
        normalized_address="Elm St and Oak St",
        source="human",
        coordinate_precision="exact",
        geocoded_via="manual",
    )

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT, Picks(0)))

    assert the_row(db_session, "QUARRY HILL TOWN HOUSES").osm_ref == "node/11"
    assert counts.groups_kept == 0


# --- a place code joins rows of one kind on one street only ---


def test_an_area_code_on_two_streets_makes_two_groups(db_session):
    place_row(db_session, "QUARRY HILL TOWN HOUSES", place_code="E", **approximate())
    place_row(
        db_session,
        "QUARRY HILL MARKETING",
        "Quarry Hill Marketing",
        place_code="E",
        street="OAK HILL RD",
        **approximate(),
    )

    groups = geocode_job._approximate_groups(db_session)

    assert sorted(len(group) for group in groups) == [1, 1]


def test_a_code_with_no_street_does_not_join_rows(db_session):
    place_row(
        db_session,
        "QUARRY HILL TOWN HOUSES",
        place_code="E",
        street=None,
        **approximate(),
    )
    place_row(
        db_session,
        "QUARRY HILL MARKETING",
        "Quarry Hill Marketing",
        place_code="E",
        street=None,
        **approximate(),
    )

    groups = geocode_job._approximate_groups(db_session)

    assert sorted(len(group) for group in groups) == [1, 1]


def test_a_human_row_with_the_code_on_another_street_does_not_block_a_group(db_session):
    place_row(db_session, "QUARRY HILL TOWN HOUSES", place_code="E", **approximate())
    place_row(
        db_session,
        "HAND PLACED",
        "Hand Placed",
        place_code="E",
        street="OAK HILL RD",
        source="human",
        coordinate_precision="exact",
        geocoded_via="manual",
    )

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT, Picks(0)))

    assert the_row(db_session, "QUARRY HILL TOWN HOUSES").osm_ref == "node/11"
    assert counts.groups_kept == 0


def test_a_human_row_with_the_code_on_the_same_street_blocks_the_group(db_session):
    place_row(db_session, "QUARRY HILL TOWN HOUSES", place_code="E", **approximate())
    place_row(
        db_session,
        "HAND PLACED",
        "Hand Placed",
        place_code="E",
        source="human",
        coordinate_precision="exact",
        geocoded_via="manual",
    )

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT, Picks(0)))

    assert the_row(db_session, "QUARRY HILL TOWN HOUSES").osm_ref is None
    assert counts.groups_kept == 1


# --- roads named by route number ---


def route_way(
    way_id: int, name: str | None, ref: str | None, *nodes: tuple[int, float, float]
) -> dict:
    tags = {"highway": "primary"}
    if name:
        tags["name"] = name
    if ref:
        tags["ref"] = ref
    return {
        "type": "way",
        "id": way_id,
        "tags": tags,
        "nodes": [n[0] for n in nodes],
        "geometry": [{"lat": n[1], "lon": n[2]} for n in nodes],
    }


ROUTE_SNAPSHOT = snapshot_from_replies(
    "2026-11-23",
    {"elements": []},
    {
        "elements": [
            route_way(
                1,
                "Dartmouth College Highway",
                "NH 120",
                (1, 43.65, -72.30),
                (2, 43.65, -72.25),
                (3, 43.65, -72.20),
            ),
            route_way(
                2,
                None,
                "I 89",
                (10, 43.60, -72.30),
                (11, 43.64, -72.25),
                (12, 43.68, -72.20),
            ),
            route_way(3, "Hanover St", None, (20, 43.64, -72.25), (2, 43.65, -72.25)),
        ]
    },
    {"elements": []},
)
ROUTE_120_POINT = (43.65, -72.25)
I_89_POINT = (43.64, -72.25)


def highway_row(session, raw: str, normalized: str, **columns):
    return add_row(
        session,
        raw,
        **{
            "kind": "highway",
            "normalized_address": normalized,
            "street": None,
            **columns,
        },
    )


def test_a_bare_highway_gets_an_approximate_point_on_its_road(db_session):
    highway_row(db_session, "ROUTE 120", "Route 120")

    counts = geocode_job.run(NoNominatim(), locator=OsmLocator(ROUTE_SNAPSHOT))

    row = the_row(db_session, "ROUTE 120")
    assert (row.lat, row.lng) == ROUTE_120_POINT
    assert (row.geocoded_via, row.coordinate_precision, row.osm_ref) == (
        "osm",
        "approximate",
        "way/1",
    )
    assert (row.needs_review, counts.bare_highways, counts.requests) == (False, 0, 0)
    assert counts.found_by() == {"road": 1}


def test_an_interstate_by_any_name_gets_its_road_pin(db_session):
    highway_row(db_session, "INTERSTATE 89", "Interstate 89")
    highway_row(db_session, "I-89", "I-89")

    geocode_job.run(NoNominatim(), locator=OsmLocator(ROUTE_SNAPSHOT))

    for raw in ("INTERSTATE 89", "I-89"):
        row = the_row(db_session, raw)
        assert (row.lat, row.lng, row.coordinate_precision) == (
            *I_89_POINT,
            "approximate",
        )


def test_a_highway_with_a_descriptor_and_no_cross_street_is_bare_and_gets_the_same_pin(
    db_session,
):
    highway_row(db_session, "ROUTE 120", "Route 120")
    highway_row(db_session, "ROCK CUT - ROUTE 120", "Rock Cut - Route 120")

    geocode_job.run(NoNominatim(), locator=OsmLocator(ROUTE_SNAPSHOT))

    plain = the_row(db_session, "ROUTE 120")
    described = the_row(db_session, "ROCK CUT - ROUTE 120")
    assert (described.lat, described.lng) == (plain.lat, plain.lng) == ROUTE_120_POINT
    assert described.coordinate_precision == "approximate"


def test_a_bare_highway_with_no_road_in_the_snapshot_is_left_unplaced(
    db_session,
):
    highway_row(db_session, "ROUTE 9", "Route 9")

    counts = geocode_job.run(NoNominatim(), locator=OsmLocator(ROUTE_SNAPSHOT))

    row = the_row(db_session, "ROUTE 9")
    assert (row.lat, row.geocode_attempts, counts.bare_highways) == (None, 3, 1)


def test_a_bare_highway_with_no_snapshot_is_left_unplaced(db_session):
    highway_row(db_session, "ROUTE 120", "Route 120")

    counts = geocode_job.run(NoNominatim())

    row = the_row(db_session, "ROUTE 120")
    assert (row.geocode_attempts, row.needs_review, counts.bare_highways) == (
        3,
        False,
        1,
    )


def test_a_highway_with_an_exit_keeps_the_old_path_and_is_not_pinned_to_its_road(
    db_session,
):
    highway_row(db_session, "I-89 NB EXIT 18", "I-89 northbound near exit 18")
    geocoder = NoNominatim()

    counts = geocode_job.run(geocoder, locator=OsmLocator(ROUTE_SNAPSHOT))

    row = the_row(db_session, "I-89 NB EXIT 18")
    assert (row.lat, row.geocode_attempts) == (None, 1)
    assert geocoder.queries == ["I-89 NB EXIT 18, Lebanon, NH"]
    assert counts.found_by() == {}


def test_a_crossing_on_route_120_is_placed_from_the_snapshot(db_session):
    add_row(
        db_session,
        "ROUTE 120 & HANOVER ST",
        kind="intersection",
        normalized_address="Route 120 and Hanover St",
        street="ROUTE 120",
    )

    geocode_job.run(NoNominatim(), locator=OsmLocator(ROUTE_SNAPSHOT))

    row = the_row(db_session, "ROUTE 120 & HANOVER ST")
    assert ((row.lat, row.lng), row.coordinate_precision) == (ROUTE_120_POINT, "exact")
    assert row.osm_ref == "node/2"


# --- --retry-missed ---


def missed(**columns) -> dict:
    return {"geocode_attempts": 3, **columns}


def test_the_missed_retry_places_a_bare_highway_that_had_no_road_and_resets_attempts(
    db_session,
):
    highway_row(db_session, "ROUTE 120", "Route 120", **missed())

    counts = geocode_job.run_retry(OsmLocator(ROUTE_SNAPSHOT), missed=True)

    row = the_row(db_session, "ROUTE 120")
    assert ((row.lat, row.lng), row.coordinate_precision) == (
        ROUTE_120_POINT,
        "approximate",
    )
    assert (row.geocoded_via, row.geocode_attempts) == ("osm", 0)
    assert row.needs_review is False
    assert (counts.placed, counts.requests, counts.groups_kept) == (1, 0, 0)


def test_the_missed_retry_places_an_address_after_three_misses(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
        **missed(),
    )

    geocode_job.run_retry(OsmLocator(SNAPSHOT), missed=True)

    row = the_row(db_session, "8 COMMERCE AVE")
    assert (row.osm_ref, row.coordinate_precision, row.needs_review) == (
        "way/10",
        "exact",
        False,
    )


def test_a_miss_in_the_missed_retry_changes_nothing(db_session):
    highway_row(db_session, "ROUTE 9", "Route 9", **missed())

    counts = geocode_job.run_retry(OsmLocator(ROUTE_SNAPSHOT), missed=True)

    row = the_row(db_session, "ROUTE 9")
    assert (row.lat, row.geocode_attempts) == (None, 3)
    assert counts.groups_kept == 1


def test_the_missed_retry_places_every_location_of_the_group(db_session):
    commerce_pair(db_session, **missed())

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT), missed=True)

    assert counts.placed == 2
    assert the_row(db_session, "LOADING DOCK").lat == 43.6501


def test_a_persons_location_blocks_a_missed_group_that_shares_its_code(db_session):
    shared = {"street": "COMMERCE AVE", "place_code": "C"}
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        **shared,
        **missed(),
    )
    add_row(
        db_session,
        "LOADING DOCK",
        normalized_address="Loading Dock",
        source="human",
        **shared,
    )

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT), missed=True)

    assert the_row(db_session, "8 COMMERCE AVE").lat is None
    assert counts.groups_kept == 1


def test_the_missed_retry_leaves_out_rows_that_are_placed_or_still_waiting(db_session):
    add_row(
        db_session,
        "PLACED",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
        lat=43.6,
        lng=-72.2,
        coordinate_precision="exact",
        needs_review=True,
    )
    add_row(
        db_session,
        "WAITING",
        normalized_address="9 Commerce Ave",
        street="COMMERCE AVE",
        # Normalize's review mark says nothing about whether a lookup has been tried.
        needs_review=True,
    )

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT), missed=True)

    assert counts.groups_retried == 0


def test_the_missed_retry_does_not_pin_a_highway_with_an_exit(db_session):
    highway_row(
        db_session, "I-89 NB EXIT 18", "I-89 northbound near exit 18", **missed()
    )

    counts = geocode_job.run_retry(OsmLocator(ROUTE_SNAPSHOT), missed=True)

    assert the_row(db_session, "I-89 NB EXIT 18").lat is None
    assert counts.groups_kept == 1


def test_the_approximate_retry_still_leaves_highways_alone(db_session):
    highway_row(db_session, "ROUTE 120", "Route 120", **approximate())

    assert geocode_job.run_retry(OsmLocator(ROUTE_SNAPSHOT)).groups_retried == 0


def test_main_runs_the_missed_retry_and_says_so(db_session, snapshot_dir, capsys):
    snapshot_dir.joinpath("snapshot-2026-11-23.json").write_text(
        ROUTE_SNAPSHOT.to_json()
    )
    highway_row(db_session, "ROUTE 120", "Route 120", **missed())

    status = geocode_job.main(["--retry-missed", "--no-llm"])

    assert status == 0
    assert "Retry: 1 rows placed" in capsys.readouterr().out
    assert the_row(db_session, "ROUTE 120").lat is not None


def test_main_refuses_both_retries_at_once(snapshot_dir):
    with pytest.raises(SystemExit) as stopped:
        geocode_job.main(["--retry-missed", "--retry-approximate"])

    assert stopped.value.code == 2


def test_main_missed_retry_without_a_snapshot_fails_and_says_why(
    db_session, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(geocode_job, "DEFAULT_SNAPSHOT_DIR", tmp_path / "none")

    assert geocode_job.main(["--retry-missed"]) == 1
    assert "--retry-missed needs a snapshot" in capsys.readouterr().err


# --- coverage ---


def add_log_entries(session, location: str | None, count: int, **columns) -> None:
    for number in range(count):
        session.add(
            LogEntry(
                case_number=f"26-{location}-{number}-{columns.get('parse_error', False)}",
                source_url="https://example.com/a.pdf",
                log_date=date(2026, 6, 1),
                location=location,
                created_at=NOW,
                updated_at=NOW,
                **columns,
            )
        )
    session.commit()


def test_coverage_counts_entries_with_a_pin_by_kind(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        **approximate(),
    )
    add_row(db_session, "A AND B", kind="intersection", normalized_address="A and B")
    add_log_entries(db_session, "8 COMMERCE AVE", 3)
    add_log_entries(db_session, "A AND B", 2)
    add_log_entries(db_session, "NEVER NORMALIZED", 4)
    add_log_entries(db_session, None, 1)

    rows = geocode_job.coverage_by_kind(db_session)

    assert [(r.kind, r.entries, r.pinned) for r in rows] == [
        ("address", 3, 3),
        ("intersection", 2, 0),
        ("not normalized", 5, 0),
    ]


def test_coverage_leaves_out_entries_that_did_not_parse(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        **approximate(),
    )
    add_log_entries(db_session, "8 COMMERCE AVE", 2)
    add_log_entries(db_session, "8 COMMERCE AVE", 5, parse_error=True)

    [row] = geocode_job.coverage_by_kind(db_session)

    assert (row.entries, row.pinned) == (2, 2)


def test_the_coverage_line_gives_tenths_of_a_percent_overall_and_by_kind():
    rows = [
        geocode_job.Coverage("address", 990, 980),
        geocode_job.Coverage("highway", 10, 1),
        geocode_job.Coverage("not normalized", 500, 0),
    ]

    assert geocode_job.coverage_line(rows) == (
        "Entries on a pin: 65.4% of 1,500 "
        "(address 99.0%, highway 10.0%, not normalized 0.0%)"
    )


def test_the_coverage_line_with_no_entries_says_so():
    assert geocode_job.coverage_line([]) == "Entries on a pin: no parsed entries."


def test_main_prints_the_coverage_line_after_the_summary(
    db_session, snapshot_dir, capsys
):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        **approximate(),
    )
    add_log_entries(db_session, "8 COMMERCE AVE", 4)

    geocode_job.main(["--retry-approximate", "--no-llm"])

    out = capsys.readouterr().out
    assert "Entries on a pin: 100.0% of 4 (address 100.0%)" in out


# --- the road pin and an intersection ---


def test_an_intersection_with_no_shared_node_is_never_given_a_point_on_a_road(
    db_session,
):
    add_row(
        db_session,
        "ROUTE 120 & NOWHERE ST",
        kind="intersection",
        normalized_address="Route 120 and Nowhere St",
        street="ROUTE 120",
    )
    geocoder = NoNominatim(
        {"ROUTE 120, Lebanon, NH": GeocodeResult(43.65, -72.25, "exact")}
    )

    geocode_job.run(geocoder, locator=OsmLocator(ROUTE_SNAPSHOT))

    row = the_row(db_session, "ROUTE 120 & NOWHERE ST")
    assert (row.lat, row.geocoded_via, row.osm_ref) == (None, None, None)


def test_a_road_pin_is_stored_approximate_end_to_end(db_session):
    highway_row(db_session, "ROUTE 120", "Route 120")

    geocode_job.run(NoNominatim(), locator=OsmLocator(ROUTE_SNAPSHOT))
    db_session.expire_all()

    assert the_row(db_session, "ROUTE 120").coordinate_precision == "approximate"


# --- the road an answer names, and a highway that names a point ---

HANOVER_ST_POINT = (43.6833197, -72.2687263)


def road_answer(name: str | None, ref: str | None = None) -> GeocodeResult:
    return GeocodeResult(*HANOVER_ST_POINT, "approximate", name=name, ref=ref)


def test_an_approximate_answer_that_is_another_road_is_a_miss(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
    )
    geocoder = NoNominatim(
        {
            "8 COMMERCE AVE, Lebanon, NH": road_answer("Hanover Street"),
            "COMMERCE AVE, Lebanon, NH": road_answer("Hanover Street"),
        }
    )

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "8 COMMERCE AVE")
    assert (row.lat, row.geocode_attempts, counts.missed) == (None, 1, 1)


def test_an_approximate_answer_that_is_the_road_asked_for_is_kept(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
    )
    geocoder = NoNominatim(
        {"8 COMMERCE AVE, Lebanon, NH": road_answer("Commerce Avenue")}
    )

    geocode_job.run(geocoder)

    row = the_row(db_session, "8 COMMERCE AVE")
    assert (row.lat, row.coordinate_precision, row.geocoded_via) == (
        HANOVER_ST_POINT[0],
        "approximate",
        "nominatim",
    )


def test_the_street_alone_must_be_the_street_too(db_session):
    add_row(
        db_session,
        "9 COMMERCE AVE",
        normalized_address="9 Commerce Ave",
        street="COMMERCE AVE",
    )
    geocoder = NoNominatim({"COMMERCE AVE, Lebanon, NH": road_answer("Hanover Street")})

    geocode_job.run(geocoder)

    assert the_row(db_session, "9 COMMERCE AVE").lat is None
    assert geocoder.queries == [
        "9 COMMERCE AVE, Lebanon, NH",
        "COMMERCE AVE, Lebanon, NH",
    ]


def test_a_route_number_in_the_answer_is_the_road_asked_for(db_session):
    add_row(
        db_session,
        "ROUTE 120 STORE",
        normalized_address="Sample Store, Route 120",
        street="ROUTE 120",
    )
    geocoder = NoNominatim(
        {
            "ROUTE 120 STORE, Lebanon, NH": road_answer(
                "Dartmouth College Highway", "NH 120"
            )
        }
    )

    geocode_job.run(geocoder)

    assert the_row(db_session, "ROUTE 120 STORE").lat == HANOVER_ST_POINT[0]


def test_with_no_street_the_street_part_of_the_address_is_what_was_asked_for(
    db_session,
):
    add_row(
        db_session,
        "SAMPLE SHOP",
        normalized_address="Sample Shop, 12 Commerce Ave",
        street=None,
    )
    geocoder = NoNominatim({"SAMPLE SHOP, Lebanon, NH": road_answer("Commerce Avenue")})

    geocode_job.run(geocoder)

    assert the_row(db_session, "SAMPLE SHOP").lat == HANOVER_ST_POINT[0]


def test_with_no_street_and_no_address_there_is_nothing_to_compare():
    row = Location(name="", street=None, kind="place")

    assert geocode_job._requested_streets(row, street_alone=False) == []
    assert not geocode_job._is_the_road_asked_for(row, road_answer("Hanover Street"))


def test_an_answer_with_no_name_or_route_is_not_the_road_asked_for(db_session):
    add_row(
        db_session,
        "8 COMMERCE AVE",
        normalized_address="8 Commerce Ave",
        street="COMMERCE AVE",
    )
    geocoder = NoNominatim({"8 COMMERCE AVE, Lebanon, NH": road_answer(None)})

    geocode_job.run(geocoder)

    assert the_row(db_session, "8 COMMERCE AVE").lat is None


def test_the_hanover_street_pin_for_an_interstate_exit_is_a_miss(db_session):
    # 283 highway rows with street "ROUTE I-89" were all pinned here.
    highway_row(
        db_session,
        "I-89 EXIT 19",
        "I-89 exit 19",
        street="ROUTE I-89",
        geocode_query="I-89 EXIT 19, Lebanon, NH",
    )
    geocoder = NoNominatim(
        {
            "I-89 EXIT 19, Lebanon, NH": road_answer("Hanover Street"),
            "ROUTE I-89, Lebanon, NH": road_answer("Hanover Street"),
        }
    )

    geocode_job.run(geocoder, locator=OsmLocator(ROUTE_SNAPSHOT))

    row = the_row(db_session, "I-89 EXIT 19")
    assert (row.lat, row.geocode_attempts) == (None, 1)
    assert geocoder.queries == ["I-89 EXIT 19, Lebanon, NH"]


@pytest.mark.parametrize(
    "address",
    [
        "I-89 exit 19",
        "I-89 exits 18 to 20",
        "I-89 mile marker 19",
        "I-89 milepost 19",
        "I-89 NB MM 19",
        "I-89 rest area",
        "Walking bridge over I-89",
        "Route 120 under I-89",
        "I-89 near Route 4",
        "I-89 and Route 4",
    ],
)
def test_these_highways_name_a_point(address):
    assert geocode_job.names_a_point(address)


@pytest.mark.parametrize(
    "address",
    ["Route 120", "I-89", "I-89 northbound", "Rock Cut - Route 120", "Interstate 89"],
)
def test_these_highways_are_bare(address):
    assert not geocode_job.names_a_point(address)


# --- the retries skip a row already checked against this snapshot ---


def waiting_place(session, raw="QUARRY HILL TOWN HOUSES", **columns):
    return place_row(session, raw, **approximate(**columns))


def mark_checked(session, raw: str, fetched_at: str) -> None:
    """Record that the location was looked up against a snapshot, as a retry does."""
    location = session.get(Location, the_row(session, raw).location_id)
    location.snapshot_checked = geocode_job._lookup_mark(fetched_at, location)
    session.commit()


def checked_with(session, raw: str, fetched_at: str) -> bool:
    location = session.get(Location, the_row(session, raw).location_id)
    return location.snapshot_checked == geocode_job._lookup_mark(fetched_at, location)


def snapshot_named(fetched_at: str):
    """The fixture snapshot, fetched on another day."""
    return Snapshot(fetched_at, SNAPSHOT.features, SNAPSHOT.roads)


def test_a_miss_is_recorded_and_the_next_run_does_not_ask_again(db_session):
    waiting_place(db_session)
    picks = Picks(None)

    first = geocode_job.run_retry(OsmLocator(SNAPSHOT, picks))
    second = geocode_job.run_retry(OsmLocator(SNAPSHOT, picks))

    assert len(picks.calls) == 1
    assert checked_with(db_session, "QUARRY HILL TOWN HOUSES", "2026-11-20")
    assert (first.groups_retried, first.groups_skipped) == (1, 0)
    assert (second.groups_retried, second.groups_skipped) == (0, 1)


def test_a_hit_is_recorded_with_the_pin(db_session):
    waiting_place(db_session)

    geocode_job.run_retry(OsmLocator(SNAPSHOT, Picks(0)))

    row = the_row(db_session, "QUARRY HILL TOWN HOUSES")
    assert row.coordinate_precision == "exact"
    assert checked_with(db_session, "QUARRY HILL TOWN HOUSES", "2026-11-20")


def test_a_new_snapshot_asks_again(db_session):
    waiting_place(db_session)
    picks = Picks(None, None)

    geocode_job.run_retry(OsmLocator(SNAPSHOT, picks))
    counts = geocode_job.run_retry(OsmLocator(snapshot_named("2026-12-01"), picks))

    assert len(picks.calls) == 2
    assert counts.groups_skipped == 0
    assert checked_with(db_session, "QUARRY HILL TOWN HOUSES", "2026-12-01")


def test_a_skipped_group_lets_the_run_reach_the_ones_never_asked(db_session):
    waiting_place(db_session)
    mark_checked(db_session, "QUARRY HILL TOWN HOUSES", "2026-11-20")
    place_row(
        db_session,
        "QUARRY HILL MARKETING",
        "Quarry Hill Marketing",
        **approximate(),
    )
    picks = Picks(0)

    geocode_job.run_retry(OsmLocator(SNAPSHOT, picks))

    assert [call[0] for call in picks.calls] == ["Quarry Hill Marketing"]


def test_a_group_with_one_unchecked_location_is_still_tried(db_session):
    commerce_pair(db_session, **approximate())
    mark_checked(db_session, "8 COMMERCE AVE", "2026-11-20")

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT))

    assert counts.placed == 2
    assert checked_with(db_session, "LOADING DOCK", "2026-11-20")


def test_a_miss_with_no_ai_to_ask_is_not_recorded(db_session):
    waiting_place(db_session)

    geocode_job.run_retry(OsmLocator(SNAPSHOT))

    assert the_row(db_session, "QUARRY HILL TOWN HOUSES").snapshot_checked is None


def test_a_miss_at_the_call_cap_is_not_recorded(db_session):
    waiting_place(db_session)
    picks = Picks()

    geocode_job.run_retry(OsmLocator(SNAPSHOT, picks, max_llm_calls=0))

    assert picks.calls == []
    assert the_row(db_session, "QUARRY HILL TOWN HOUSES").snapshot_checked is None


def test_a_miss_after_a_failed_call_is_not_recorded(db_session):
    waiting_place(db_session)

    geocode_job.run_retry(OsmLocator(SNAPSHOT, Picks(AiCallFailed("not a number"))))

    assert the_row(db_session, "QUARRY HILL TOWN HOUSES").snapshot_checked is None


def test_a_miss_after_the_backend_stopped_is_not_recorded(db_session):
    waiting_place(db_session)

    geocode_job.run_retry(
        OsmLocator(SNAPSHOT, Picks(AiBackendUnavailable("rate limited")))
    )

    assert the_row(db_session, "QUARRY HILL TOWN HOUSES").snapshot_checked is None


def test_a_place_with_no_candidates_is_a_real_miss_and_is_recorded(db_session):
    place_row(
        db_session,
        "NOWHERE SHOP",
        "Nowhere Shop",
        **approximate(),
    )
    picks = Picks()

    geocode_job.run_retry(OsmLocator(SNAPSHOT, picks))

    assert picks.calls == []
    assert checked_with(db_session, "NOWHERE SHOP", "2026-11-20")


def test_the_missed_retry_skips_a_row_it_already_checked(db_session):
    place_row(db_session, **missed())
    picks = Picks(None)

    geocode_job.run_retry(OsmLocator(SNAPSHOT, picks), missed=True)
    geocode_job.run_retry(OsmLocator(SNAPSHOT, picks), missed=True)

    assert len(picks.calls) == 1
    assert checked_with(db_session, "QUARRY HILL TOWN HOUSES", "2026-11-20")


def test_plain_geocode_ignores_the_stamp(db_session):
    place_row(db_session)
    mark_checked(db_session, "QUARRY HILL TOWN HOUSES", "2026-11-20")
    picks = Picks(0)

    geocode_job.run(NoNominatim(), locator=OsmLocator(SNAPSHOT, picks))

    assert len(picks.calls) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "address"},
        {"street": "DARTMOUTH AVE"},
        {"name": "Quarry Hill Town Houses 2, Mount Support Rd"},
    ],
)
def test_a_row_whose_kind_street_or_address_changed_is_asked_again(db_session, change):
    waiting_place(db_session)
    mark_checked(db_session, "QUARRY HILL TOWN HOUSES", "2026-11-20")
    row = the_row(db_session, "QUARRY HILL TOWN HOUSES")
    location = db_session.get(Location, row.location_id)
    for column, value in change.items():
        setattr(location, column, value)
    db_session.commit()

    counts = geocode_job.run_retry(OsmLocator(SNAPSHOT))

    assert (counts.groups_retried, counts.groups_skipped) == (1, 0)


def test_a_new_place_match_prompt_asks_again(db_session):
    waiting_place(db_session)
    mark_checked(db_session, "QUARRY HILL TOWN HOUSES", "2026-11-20")
    picks = Picks(None)

    with patch.object(geocode_job, "PLACE_MATCH_PROMPT_VERSION", "place_match-next"):
        counts = geocode_job.run_retry(OsmLocator(SNAPSHOT, picks))

    assert (len(picks.calls), counts.groups_skipped) == (1, 0)


def test_a_place_with_no_candidates_and_no_ai_is_still_a_real_miss(db_session):
    place_row(db_session, "NOWHERE SHOP", "Nowhere Shop", **approximate())

    geocode_job.run_retry(OsmLocator(SNAPSHOT))

    assert checked_with(db_session, "NOWHERE SHOP", "2026-11-20")


# --- crossings with no shared node, and highways that name a point ---


def test_a_highway_at_a_road_is_placed_where_they_cross(db_session):
    highway_row(db_session, "I-89 AT ROUTE 120", "I-89 at Route 120")

    counts = geocode_job.run(NoNominatim(), locator=OsmLocator(ROUTE_SNAPSHOT))

    row = the_row(db_session, "I-89 AT ROUTE 120")
    assert (row.geocoded_via, row.coordinate_precision) == ("osm", "exact")
    assert row.lat == pytest.approx(43.65, abs=1e-4)
    assert row.lng == pytest.approx(-72.2375, abs=1e-3)
    assert counts.found_by() == {"intersection": 1}


def test_an_intersection_with_an_interstate_that_carries_extra_words_is_placed(
    db_session,
):
    add_row(
        db_session,
        "HANOVER ST & I-89 SB NEAR EXIT 20",
        kind="intersection",
        normalized_address="Hanover St and I-89 southbound near Exit 20",
        street="HANOVER ST",
    )

    geocode_job.run(NoNominatim(), locator=OsmLocator(ROUTE_SNAPSHOT))

    row = the_row(db_session, "HANOVER ST & I-89 SB NEAR EXIT 20")
    assert (row.lat, row.lng) == pytest.approx(I_89_POINT)
    assert row.coordinate_precision == "exact"


def test_a_highway_with_an_exit_the_snapshot_lacks_is_still_a_miss(db_session):
    highway_row(db_session, "I-89 NEAR EXIT 17", "I-89 near Exit 17")

    geocode_job.run(NoNominatim(), locator=OsmLocator(ROUTE_SNAPSHOT))

    assert the_row(db_session, "I-89 NEAR EXIT 17").lat is None


def test_the_missed_retry_places_a_highway_that_names_a_road(db_session):
    highway_row(db_session, "I-89 AT ROUTE 120", "I-89 at Route 120", **missed())

    counts = geocode_job.run_retry(OsmLocator(ROUTE_SNAPSHOT), missed=True)

    row = the_row(db_session, "I-89 AT ROUTE 120")
    assert (row.coordinate_precision, row.geocode_attempts) == ("exact", 0)
    assert counts.placed == 1
