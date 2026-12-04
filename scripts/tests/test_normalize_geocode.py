"""The geocode job, with a scripted geocoder: no request ever leaves the machine."""

from datetime import datetime

import pytest
from locations.geocode import (
    GeocodeBackOff,
    GeocodeResult,
    GeocodeUnavailable,
    Precision,
)
from postgres.lock import GEOCODE, advisory_lock
from postgres.models.address_normalization import AddressNormalization
from sqlalchemy import select, update

from scripts.normalize import geocode as geocode_job

NOW = datetime(2026, 11, 13)


@pytest.fixture(autouse=True)
def _no_snapshot_or_review_files(tmp_path, monkeypatch):
    """A snapshot or a review file on a developer's machine must not change these tests."""
    monkeypatch.setattr(geocode_job, "DEFAULT_SNAPSHOT_DIR", tmp_path / "no-snapshot")
    monkeypatch.setattr(geocode_job, "REVIEW_DIR", tmp_path / "review")


# Inside the city's bounds, and outside (Concord, NH).
IN_CITY = (43.6426, -72.2518)
CONCORD = (43.2081, -71.5376)


class FakeGeocoder:
    """Plays results by query; a query it does not know is a miss."""

    def __init__(self, results: dict[str, GeocodeResult | None] | None = None) -> None:
        self.results = results or {}
        self.queries: list[str] = []

    def __call__(self, query: str) -> GeocodeResult | None:
        self.queries.append(query)
        return self.results.get(query)


def hit(
    coordinates: tuple[float, float] = IN_CITY,
    precision: Precision = "exact",
    name: str | None = None,
    ref: str | None = None,
) -> GeocodeResult:
    lat, lng = coordinates
    return GeocodeResult(lat, lng, precision, name=name, ref=ref)


def add_row(session, raw: str, **columns) -> None:
    values = {
        "normalized_address": raw.title(),
        "geocode_query": f"{raw}, Lebanon, NH",
        "kind": "address",
        "source": "ai",
        **columns,
    }
    session.add(
        AddressNormalization(raw_address=raw, created_at=NOW, updated_at=NOW, **values)
    )
    session.commit()


def the_row(session, raw: str) -> AddressNormalization:
    session.expire_all()
    row = session.scalar(
        select(AddressNormalization).where(AddressNormalization.raw_address == raw)
    )
    assert row is not None, raw
    return row


# --- placing a row ---


def test_a_matched_query_places_the_row_with_the_precision_the_geocoder_gave(
    db_session,
):
    add_row(db_session, "12 MAIN ST")
    geocoder = FakeGeocoder({"12 MAIN ST, Lebanon, NH": hit(precision="exact")})

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "12 MAIN ST")
    assert (row.lat, row.lng) == IN_CITY
    assert (row.geocoded_via, row.coordinate_precision) == ("nominatim", "exact")
    assert (counts.placed, counts.requests) == (1, 1)


def test_rule_rows_are_geocoded_too(db_session):
    add_row(db_session, "12 MAIN ST", source="rule")
    geocoder = FakeGeocoder({"12 MAIN ST, Lebanon, NH": hit()})

    geocode_job.run(geocoder)

    assert the_row(db_session, "12 MAIN ST").lat == IN_CITY[0]


def test_a_query_that_misses_falls_back_to_the_street_and_is_approximate(db_session):
    add_row(db_session, "12 MAIN ST", street="MAIN ST")
    geocoder = FakeGeocoder(
        {"MAIN ST, Lebanon, NH": hit(precision="exact", name="Main Street")}
    )

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "12 MAIN ST")
    assert (row.lat, row.lng) == IN_CITY
    # A street matched without a point on it is approximate, whatever the match said.
    assert row.coordinate_precision == "approximate"
    assert geocoder.queries == ["12 MAIN ST, Lebanon, NH", "MAIN ST, Lebanon, NH"]
    assert counts.requests == 2


def test_an_intersection_that_finds_only_a_street_point_is_a_miss(db_session):
    raw = "MAIN ST + HANOVER ST"
    add_row(db_session, raw, kind="intersection", street="MAIN ST")
    geocoder = FakeGeocoder({f"{raw}, Lebanon, NH": hit(precision="approximate")})

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, raw)
    # The middle of one of its streets is not the crossing.
    assert (row.lat, row.geocode_attempts) == (None, 1)
    assert (counts.placed, counts.missed) == (0, 1)


def test_an_intersection_that_misses_never_falls_back_to_its_street(db_session):
    raw = "MAIN ST + HANOVER ST"
    add_row(db_session, raw, kind="intersection", street="MAIN ST")
    geocoder = FakeGeocoder({"MAIN ST, Lebanon, NH": hit(name="Main Street")})

    geocode_job.run(geocoder)

    assert the_row(db_session, raw).lat is None
    assert geocoder.queries == [f"{raw}, Lebanon, NH"]


def test_an_intersection_with_a_point_from_the_geocoder_is_placed(db_session):
    raw = "MAIN ST + HANOVER ST"
    add_row(db_session, raw, kind="intersection", street="MAIN ST")
    geocoder = FakeGeocoder({f"{raw}, Lebanon, NH": hit(precision="exact")})

    geocode_job.run(geocoder)

    row = the_row(db_session, raw)
    assert (row.lat, row.coordinate_precision) == (IN_CITY[0], "exact")


def test_a_result_outside_the_city_is_discarded_and_the_street_is_tried(db_session):
    add_row(db_session, "12 MAIN ST", street="MAIN ST")
    geocoder = FakeGeocoder(
        {
            "12 MAIN ST, Lebanon, NH": hit(CONCORD),
            "MAIN ST, Lebanon, NH": hit(name="Main Street"),
        }
    )

    geocode_job.run(geocoder)

    row = the_row(db_session, "12 MAIN ST")
    assert (row.lat, row.lng) == IN_CITY
    assert row.coordinate_precision == "approximate"


def test_a_street_result_outside_the_city_is_discarded_too(db_session):
    add_row(db_session, "12 MAIN ST", street="MAIN ST")
    geocoder = FakeGeocoder(
        {"12 MAIN ST, Lebanon, NH": hit(CONCORD), "MAIN ST, Lebanon, NH": hit(CONCORD)}
    )

    geocode_job.run(geocoder)

    row = the_row(db_session, "12 MAIN ST")
    assert (row.lat, row.lng, row.geocode_attempts) == (None, None, 1)


def test_a_row_with_no_geocode_query_is_looked_up_by_its_address(db_session):
    add_row(
        db_session, "HANNAFORDS", geocode_query=None, normalized_address="Hannaford"
    )
    geocoder = FakeGeocoder({"Hannaford, Lebanon, NH": hit()})

    geocode_job.run(geocoder)

    assert the_row(db_session, "HANNAFORDS").lat == IN_CITY[0]


# --- place codes ---


def test_a_place_code_with_coordinates_on_another_row_is_reused_with_no_request(
    db_session,
):
    add_row(
        db_session,
        "HANNAFORDS - MARKET ST",
        place_code="L HANNAF",
        kind="place",
        street="MARKET ST",
        lat=43.65,
        lng=-72.26,
        geocoded_via="nominatim",
        coordinate_precision="exact",
    )
    add_row(
        db_session,
        "HANNAFORDS MARKET",
        place_code="L HANNAF",
        kind="place",
        street="MARKET ST",
    )
    geocoder = FakeGeocoder()

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "HANNAFORDS MARKET")
    assert (row.lat, row.lng, row.geocoded_via) == (43.65, -72.26, "place_code")
    assert row.coordinate_precision == "exact"
    assert geocoder.queries == []
    assert (counts.reused, counts.requests) == (1, 0)


AREA_PIN = (43.6001, -72.2001)


def add_placed_with_code(session, raw: str, street: str | None, **columns) -> None:
    add_row(
        session,
        raw,
        place_code="E",
        kind="place",
        street=street,
        lat=AREA_PIN[0],
        lng=AREA_PIN[1],
        geocoded_via="nominatim",
        coordinate_precision="exact",
        **columns,
    )


def test_places_with_an_area_code_on_different_streets_do_not_share_a_pin(db_session):
    add_placed_with_code(db_session, "SHOP ON DANIELS DR", "DANIELS DR")
    add_row(
        db_session,
        "SHOP ON OAK HILL RD",
        place_code="E",
        kind="place",
        street="OAK HILL RD",
    )
    geocoder = FakeGeocoder({"SHOP ON OAK HILL RD, Lebanon, NH": hit()})

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "SHOP ON OAK HILL RD")
    assert (row.lat, row.lng) == IN_CITY
    assert row.geocoded_via == "nominatim"
    assert counts.reused == 0


def test_places_with_one_code_on_one_street_share_a_pin(db_session):
    add_placed_with_code(db_session, "SHOP A ON DANIELS DR", "DANIELS DR")
    add_row(
        db_session,
        "SHOP B ON DANIELS DR",
        place_code="E",
        kind="place",
        street="DANIELS DR",
    )

    counts = geocode_job.run(FakeGeocoder())

    row = the_row(db_session, "SHOP B ON DANIELS DR")
    assert ((row.lat, row.lng), row.geocoded_via) == (AREA_PIN, "place_code")
    assert counts.reused == 1


@pytest.mark.parametrize(
    ("donor_street", "row_street"),
    [(None, None), ("DANIELS DR", None), (None, "DANIELS DR")],
    ids=["both-null", "row-null", "donor-null"],
)
def test_a_missing_street_is_never_a_match_for_a_place_code(
    db_session, donor_street, row_street
):
    add_placed_with_code(db_session, "PLACED", donor_street)
    add_row(db_session, "UNPLACED", place_code="E", kind="place", street=row_street)
    geocoder = FakeGeocoder({"UNPLACED, Lebanon, NH": hit()})

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "UNPLACED")
    assert (row.geocoded_via, counts.reused) == ("nominatim", 0)


def test_a_place_code_with_no_coordinates_anywhere_is_looked_up_normally(db_session):
    add_row(db_session, "HANNAFORDS MARKET", place_code="L HANNAF", kind="place")
    geocoder = FakeGeocoder({"HANNAFORDS MARKET, Lebanon, NH": hit()})

    geocode_job.run(geocoder)

    assert the_row(db_session, "HANNAFORDS MARKET").geocoded_via == "nominatim"


# --- misses and attempts ---


def test_a_miss_counts_an_attempt_and_changes_nothing_else(db_session):
    add_row(db_session, "NOWHERE")

    counts = geocode_job.run(FakeGeocoder())

    row = the_row(db_session, "NOWHERE")
    assert (row.geocode_attempts, row.needs_review, row.lat) == (1, False, None)
    assert counts.missed == 1


def test_the_third_miss_leaves_the_row_unplaced_with_no_review_mark(db_session):
    add_row(db_session, "NOWHERE")
    for _ in range(3):
        geocode_job.run(FakeGeocoder())
    again = FakeGeocoder()

    geocode_job.run(again)

    row = the_row(db_session, "NOWHERE")
    assert (row.geocode_attempts, row.needs_review) == (3, False)
    assert again.queries == []


# --- what is never geocoded ---


def test_a_bare_highway_is_left_unplaced_and_never_looked_up(db_session):
    add_row(
        db_session,
        "I-89 NB MM 18",
        kind="highway",
        normalized_address="I-89 northbound",
    )
    geocoder = FakeGeocoder()

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "I-89 NB MM 18")
    assert (row.geocode_attempts, row.needs_review, row.lat) == (3, False, None)
    assert geocoder.queries == []
    assert counts.bare_highways == 1


POINT_HIGHWAYS = [
    "I-89 and Route 4",
    "I-89 exit 18",
    "I-89 & Main St",
    "I-89 mile marker 19",
    "I-89 milepost 19",
    "I-89 NB MM 19",
    "I-89 rest area",
    "Walking bridge over I-89",
    "Route 4 under I-89",
]


@pytest.mark.parametrize("address", POINT_HIGHWAYS)
def test_a_highway_that_names_a_point_is_looked_up_and_takes_an_exact_point(
    db_session, address
):
    add_row(
        db_session,
        "HWY",
        kind="highway",
        normalized_address=address,
        geocode_query=address,
    )
    geocoder = FakeGeocoder({address: hit(precision="exact")})

    geocode_job.run(geocoder)

    row = the_row(db_session, "HWY")
    assert (row.lat, row.coordinate_precision) == (IN_CITY[0], "exact")


@pytest.mark.parametrize("address", POINT_HIGHWAYS)
def test_a_highway_that_names_a_point_never_takes_a_road_point(db_session, address):
    add_row(
        db_session,
        "HWY",
        kind="highway",
        normalized_address=address,
        street="I-89",
        geocode_query=address,
    )
    geocoder = FakeGeocoder(
        {
            address: hit(precision="approximate", name="Interstate 89", ref="I 89"),
            "I-89, Lebanon, NH": hit(name="Interstate 89", ref="I 89"),
        }
    )

    geocode_job.run(geocoder)

    row = the_row(db_session, "HWY")
    assert (row.lat, row.geocode_attempts) == (None, 1)
    # The street alone is never tried, as it is not for an intersection.
    assert geocoder.queries == [address]


def test_a_human_row_is_never_touched(db_session):
    add_row(db_session, "12 MAIN ST", source="human")

    geocoder = FakeGeocoder({"12 MAIN ST, Lebanon, NH": hit()})
    geocode_job.run(geocoder)

    assert geocoder.queries == []
    assert the_row(db_session, "12 MAIN ST").lat is None


def test_rows_that_already_have_coordinates_or_no_address_are_skipped(db_session):
    add_row(db_session, "PLACED", lat=43.6, lng=-72.2, geocoded_via="manual")
    add_row(
        db_session, "WAITING", normalized_address=None, geocode_query=None, source=None
    )
    geocoder = FakeGeocoder()

    geocode_job.run(geocoder)

    assert geocoder.queries == []


# --- the request budget ---


def test_a_run_stops_at_the_request_limit_and_leaves_the_rest(db_session):
    for number in range(5):
        add_row(db_session, f"ROW {number}")
    geocoder = FakeGeocoder()

    counts = geocode_job.run(geocoder, max_requests=3)

    assert len(geocoder.queries) == 3
    assert counts.requests == 3
    assert counts.stopped_at_limit is True
    untouched = [the_row(db_session, f"ROW {n}").geocode_attempts for n in range(5)]
    assert untouched == [1, 1, 1, 0, 0]


def test_the_default_limit_is_six_hundred_requests():
    assert geocode_job.MAX_REQUESTS == 600


# --- the command ---


def test_the_command_places_rows_and_exits_zero(db_session, capsys):
    add_row(db_session, "12 MAIN ST")
    geocoder = FakeGeocoder({"12 MAIN ST, Lebanon, NH": hit()})

    status = geocode_job.main([], geocoder=geocoder)

    assert status == 0
    assert "1 placed" in capsys.readouterr().out


def test_another_geocode_run_stops_the_command(db_session, test_engine, capsys):
    add_row(db_session, "12 MAIN ST")
    geocoder = FakeGeocoder({"12 MAIN ST, Lebanon, NH": hit()})

    with advisory_lock(test_engine, GEOCODE) as acquired:
        assert acquired
        status = geocode_job.main([], geocoder=geocoder)

    assert status == 1
    assert geocoder.queries == []
    assert "Another geocode run is in progress" in capsys.readouterr().err


def test_the_lock_is_released_when_the_command_ends(db_session, test_engine):
    geocode_job.main([], geocoder=FakeGeocoder())

    with advisory_lock(test_engine, GEOCODE) as acquired:
        assert acquired


def test_help_prints_usage_and_never_runs_the_job(db_session, capsys):
    geocoder = FakeGeocoder({"12 MAIN ST, Lebanon, NH": hit()})
    add_row(db_session, "12 MAIN ST")

    with pytest.raises(SystemExit) as stopped:
        geocode_job.main(["--help"], geocoder=geocoder)

    assert stopped.value.code == 0
    assert "usage" in capsys.readouterr().out.lower()
    assert geocoder.queries == []
    assert the_row(db_session, "12 MAIN ST").lat is None


def test_an_unknown_argument_is_refused_and_never_runs_the_job(db_session):
    geocoder = FakeGeocoder()

    with pytest.raises(SystemExit):
        geocode_job.main(["--everything"], geocoder=geocoder)

    assert geocoder.queries == []


def test_a_row_an_admin_makes_human_after_the_job_loaded_it_is_not_overwritten(
    db_session,
):
    add_row(db_session, "FIRST")
    add_row(db_session, "SECOND")

    class EditsSecondWhileLookingUpFirst(FakeGeocoder):
        def __call__(self, query: str) -> GeocodeResult | None:
            if query.startswith("FIRST"):
                db_session.execute(
                    update(AddressNormalization)
                    .where(AddressNormalization.raw_address == "SECOND")
                    .values(source="human", lat=1.0, lng=2.0, geocoded_via="manual")
                )
                db_session.commit()
            return super().__call__(query)

    geocoder = EditsSecondWhileLookingUpFirst(
        {"FIRST, Lebanon, NH": hit(), "SECOND, Lebanon, NH": hit()}
    )

    geocode_job.run(geocoder)

    second = the_row(db_session, "SECOND")
    assert (second.lat, second.lng, second.geocoded_via) == (1.0, 2.0, "manual")
    assert geocoder.queries == ["FIRST, Lebanon, NH"]


def test_an_unplaced_bare_highway_is_not_selected_again(db_session):
    add_row(
        db_session,
        "I-89 NB MM 18",
        kind="highway",
        normalized_address="I-89 northbound",
        geocode_attempts=3,
    )

    counts = geocode_job.run(FakeGeocoder())

    assert counts.bare_highways == 0


def test_a_miss_is_not_charged_when_the_street_fallback_was_skipped_for_the_budget(
    db_session,
):
    add_row(db_session, "12 MAIN ST", street="MAIN ST")
    geocoder = FakeGeocoder()

    counts = geocode_job.run(geocoder, max_requests=1)

    assert geocoder.queries == ["12 MAIN ST, Lebanon, NH"]
    assert the_row(db_session, "12 MAIN ST").geocode_attempts == 0
    assert counts.missed == 0


TIMEOUT = GeocodeUnavailable("geocode('X'): The read operation timed out")
BACK_OFF = GeocodeBackOff("geocode('X'): Client error '429 Too Many Requests'")


class Scripted(FakeGeocoder):
    """Plays one step per query: a result, a miss, or an exception to raise."""

    def __init__(self, *steps: GeocodeResult | Exception | None) -> None:
        super().__init__({})
        self.steps = list(steps)

    def __call__(self, query: str) -> GeocodeResult | None:
        self.queries.append(query)
        step = self.steps[min(len(self.queries), len(self.steps)) - 1]
        if isinstance(step, Exception):
            raise step
        return step


def add_rows(session, count: int) -> None:
    for number in range(count):
        add_row(session, f"ROW {number}")


def test_a_timeout_on_one_row_skips_it_and_the_next_row_is_still_geocoded(db_session):
    add_rows(db_session, 2)
    geocoder = Scripted(TIMEOUT, hit())

    counts = geocode_job.run(geocoder)

    assert (counts.skipped, counts.placed) == (1, 1)
    assert counts.geocoder_unavailable is False
    skipped, placed = the_row(db_session, "ROW 0"), the_row(db_session, "ROW 1")
    assert (skipped.lat, skipped.geocode_attempts) == (None, 0)
    assert placed.lat == IN_CITY[0]


def test_a_back_off_stops_the_run_at_once_and_charges_no_attempt(db_session):
    add_rows(db_session, 4)
    geocoder = Scripted(hit(), BACK_OFF)

    counts = geocode_job.run(geocoder)

    assert counts.placed == 1
    assert counts.geocoder_unavailable is True
    assert "429" in counts.geocoder_error
    assert len(geocoder.queries) == 2
    attempts = [the_row(db_session, f"ROW {n}").geocode_attempts for n in range(4)]
    assert attempts == [0, 0, 0, 0]


def test_timeouts_in_a_row_stop_the_run_at_the_limit(db_session):
    limit = geocode_job.MAX_CONSECUTIVE_FAILURES
    add_rows(db_session, limit + 3)
    geocoder = Scripted(TIMEOUT)

    counts = geocode_job.run(geocoder)

    assert len(geocoder.queries) == limit
    assert (counts.skipped, counts.geocoder_unavailable) == (limit, True)
    assert "read operation timed out" in counts.geocoder_error


def test_a_street_fallback_that_times_out_skips_the_row_uncharged(db_session):
    add_row(db_session, "12 MAIN ST", street="MAIN ST")
    geocoder = Scripted(None, TIMEOUT)

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "12 MAIN ST")
    assert (row.lat, row.geocode_attempts) == (None, 0)
    assert (counts.skipped, counts.missed) == (1, 0)


def test_a_success_starts_the_count_of_failures_over(db_session):
    below_the_limit = geocode_job.MAX_CONSECUTIVE_FAILURES - 1
    add_rows(db_session, below_the_limit * 2 + 1)
    geocoder = Scripted(
        *[TIMEOUT] * below_the_limit, hit(), *[TIMEOUT] * below_the_limit
    )

    counts = geocode_job.run(geocoder)

    assert len(geocoder.queries) == below_the_limit * 2 + 1
    assert (counts.skipped, counts.placed) == (below_the_limit * 2, 1)
    assert counts.geocoder_unavailable is False


def test_the_command_says_how_many_were_skipped_and_why_it_stopped(db_session, capsys):
    limit = geocode_job.MAX_CONSECUTIVE_FAILURES
    add_rows(db_session, limit)

    status = geocode_job.main([], geocoder=Scripted(TIMEOUT))

    out = capsys.readouterr().out
    assert status == 1
    assert f"{limit} skipped (will retry next run)" in out
    assert (
        "Nominatim is unavailable or refused the request "
        "(geocode('X'): The read operation timed out). Stopped early."
    ) in out


def test_a_run_that_only_skipped_rows_exits_zero(db_session, capsys):
    add_rows(db_session, 2)
    geocoder = Scripted(TIMEOUT, hit())

    status = geocode_job.main([], geocoder=geocoder)

    assert status == 0
    assert "1 skipped (will retry next run)" in capsys.readouterr().out


def test_a_place_does_not_inherit_the_coordinates_of_an_address(db_session):
    add_row(
        db_session,
        "12 MAIN ST",
        place_code="L SHARED",
        kind="address",
        lat=43.6001,
        lng=-72.2001,
        geocoded_via="nominatim",
        coordinate_precision="exact",
    )
    add_row(db_session, "HANNAFORDS", place_code="L SHARED", kind="place")
    geocoder = FakeGeocoder({"HANNAFORDS, Lebanon, NH": hit()})

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "HANNAFORDS")
    assert (row.lat, row.lng) == IN_CITY
    assert counts.reused == 0


def test_an_intersection_does_not_copy_a_street_point_from_another_spelling(db_session):
    add_row(
        db_session,
        "MAIN ST + HANOVER ST",
        normalized_address="Main St and Hanover St",
        kind="intersection",
        lat=43.6001,
        lng=-72.2001,
        geocoded_via="nominatim",
        coordinate_precision="approximate",
    )
    add_row(
        db_session,
        "MAIN ST & HANOVER ST",
        normalized_address="Main St and Hanover St",
        kind="intersection",
    )

    counts = geocode_job.run(FakeGeocoder())

    assert the_row(db_session, "MAIN ST & HANOVER ST").lat is None
    assert counts.reused == 0


# --- a second spelling of an address that is already placed ---


def test_a_second_spelling_of_a_placed_address_is_reused_with_no_request(db_session):
    add_row(
        db_session,
        "12 MAIN ST",
        normalized_address="12 Main St",
        lat=43.6001,
        lng=-72.2001,
        geocoded_via="nominatim",
        coordinate_precision="exact",
    )
    add_row(db_session, "12 MAIN STREET", normalized_address="12 Main St")
    geocoder = FakeGeocoder()

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "12 MAIN STREET")
    assert (row.lat, row.lng) == (43.6001, -72.2001)
    assert (row.geocoded_via, row.coordinate_precision) == ("nominatim", "exact")
    assert geocoder.queries == []
    assert (counts.reused, counts.requests) == (1, 0)


def test_a_donor_of_another_kind_is_not_used_for_the_same_address(db_session):
    add_row(
        db_session,
        "HANNAFORDS",
        normalized_address="Hannafords",
        kind="place",
        lat=43.6001,
        lng=-72.2001,
        geocoded_via="nominatim",
        coordinate_precision="exact",
    )
    add_row(db_session, "HANNAFORDS ST", normalized_address="Hannafords")
    geocoder = FakeGeocoder({"HANNAFORDS ST, Lebanon, NH": hit()})

    counts = geocode_job.run(geocoder)

    assert the_row(db_session, "HANNAFORDS ST").lat == IN_CITY[0]
    assert (counts.reused, counts.requests) == (0, 1)


def test_a_hand_placed_pin_is_copied_to_another_spelling_and_the_source_stays(
    db_session,
):
    add_row(
        db_session,
        "12 MAIN ST",
        normalized_address="12 Main St",
        source="human",
        lat=43.6001,
        lng=-72.2001,
        geocoded_via="manual",
    )
    add_row(db_session, "12 MAIN STREET", normalized_address="12 Main St")
    geocoder = FakeGeocoder()

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "12 MAIN STREET")
    assert (row.lat, row.lng) == (43.6001, -72.2001)
    assert (row.geocoded_via, row.source) == ("manual", "ai")
    assert (counts.reused, counts.requests) == (1, 0)


def test_a_human_row_is_not_filled_from_a_donor_with_the_same_address(db_session):
    add_row(
        db_session,
        "12 MAIN ST",
        normalized_address="12 Main St",
        lat=43.6001,
        lng=-72.2001,
        geocoded_via="nominatim",
        coordinate_precision="exact",
    )
    add_row(
        db_session, "12 MAIN STREET", normalized_address="12 Main St", source="human"
    )

    counts = geocode_job.run(FakeGeocoder())

    assert the_row(db_session, "12 MAIN STREET").lat is None
    assert counts.reused == 0


# --- a highway that names a point takes only an exact pin from a donor ---

STREET_POINT = (43.6001, -72.2001)


def point_highway(session, raw: str, **columns) -> None:
    add_row(
        session,
        raw,
        normalized_address="I-89 northbound on-ramp at Exit 18",
        kind="highway",
        street="HANOVER ST",
        place_code="L X18",
        **columns,
    )


def test_a_highway_that_names_a_point_does_not_copy_an_approximate_pin(db_session):
    add_row(
        db_session,
        "BARE HIGHWAY",
        normalized_address="Exit 18 area",
        kind="highway",
        street="HANOVER ST",
        place_code="L X18",
        lat=STREET_POINT[0],
        lng=STREET_POINT[1],
        geocoded_via="nominatim",
        coordinate_precision="approximate",
    )
    point_highway(db_session, "I-89 NB ON-RAMP AT EXIT 18")
    geocoder = FakeGeocoder()

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "I-89 NB ON-RAMP AT EXIT 18")
    assert row.lat is None
    assert counts.reused == 0
    # It went on to a lookup of its own, which is where the exit is found.
    assert geocoder.queries == ["I-89 NB ON-RAMP AT EXIT 18, Lebanon, NH"]


def test_a_highway_that_names_a_point_still_copies_an_exact_pin(db_session):
    add_row(
        db_session,
        "I-89 AT EXIT 18",
        normalized_address="I-89 at Exit 18",
        kind="highway",
        street="HANOVER ST",
        place_code="L X18",
        lat=43.6502,
        lng=-72.2603,
        geocoded_via="osm",
        coordinate_precision="exact",
    )
    point_highway(db_session, "I-89 NB ON-RAMP AT EXIT 18")
    geocoder = FakeGeocoder()

    counts = geocode_job.run(geocoder)

    row = the_row(db_session, "I-89 NB ON-RAMP AT EXIT 18")
    assert (row.lat, row.lng, row.geocoded_via) == (43.6502, -72.2603, "place_code")
    assert (counts.reused, counts.requests) == (1, 0)


def test_a_bare_highway_still_copies_an_approximate_pin(db_session):
    add_row(
        db_session,
        "I-89",
        normalized_address="I-89",
        kind="highway",
        street="I-89",
        place_code="L I89",
        lat=STREET_POINT[0],
        lng=STREET_POINT[1],
        geocoded_via="osm",
        coordinate_precision="approximate",
    )
    add_row(
        db_session,
        "INTERSTATE 89",
        normalized_address="I-89",
        kind="highway",
        street="I-89",
        place_code="L I89",
    )

    counts = geocode_job.run(FakeGeocoder())

    row = the_row(db_session, "INTERSTATE 89")
    assert (row.lat, row.lng) == STREET_POINT
    assert counts.reused == 1


def test_a_review_mark_from_normalize_does_not_stop_a_highway_being_tried(db_session):
    add_row(
        db_session,
        "I-89 NB MM 18",
        kind="highway",
        normalized_address="I-89 northbound",
        needs_review=True,
    )

    counts = geocode_job.run(FakeGeocoder())

    assert counts.bare_highways == 1
