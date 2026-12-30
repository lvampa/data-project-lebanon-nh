from datetime import UTC, datetime
from unittest.mock import MagicMock

import httpx
import pytest
from postgres.lock import PARCEL_SHAPES, advisory_lock
from postgres.models.crawl_run import CrawlRun
from postgres.models.parcel_shape import ParcelShape
from postgres.models.property import Property
from sqlalchemy import select

from scripts.scrape import parcel_mosaic
from scripts.scrape.parcel_mosaic import fetch, parse, run

FETCHED_AT = datetime(2026, 12, 30, tzinfo=UTC)
RING = [
    [-72.25, 43.64],
    [-72.249, 43.64],
    [-72.249, 43.641],
    [-72.25, 43.641],
    [-72.25, 43.64],
]


def feature(pid: str, geometry: dict | None = None) -> dict:
    return {
        "type": "Feature",
        "properties": {"pid": pid},
        "geometry": geometry or {"type": "Polygon", "coordinates": [RING]},
    }


def features(count: int) -> list[dict]:
    return [feature(f"0001 {lot:04d} 00000") for lot in range(1, count + 1)]


def layer(served: list[dict], count: int | None = None, seen: list | None = None):
    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        params = request.url.params
        if "returnCountOnly" in params:
            total = len(served) if count is None else count
            return httpx.Response(200, json={"count": total})
        start = int(params["resultOffset"])
        size = int(params["resultRecordCount"])
        return httpx.Response(200, json={"features": served[start : start + size]})

    return httpx.Client(transport=httpx.MockTransport(handle))


@pytest.fixture
def small_floor(monkeypatch):
    monkeypatch.setattr(parcel_mosaic, "FIRST_LOAD_FLOOR", 2)


def add_properties(session, *mblus: str) -> None:
    crawl = CrawlRun(source="vgsi_property", started_at=datetime(2026, 11, 1))
    session.add(crawl)
    session.flush()
    for mblu in mblus:
        session.add(
            Property(
                mblu=mblu,
                vgsi_pid=mblu,
                crawl_run_id=crawl.id,
                fetched_at=datetime(2026, 11, 2),
            )
        )
    session.commit()


def add_shapes(session, count: int) -> None:
    session.add_all(
        ParcelShape(mblu=f"old/{i}", shape=[], features=1, fetched_at=FETCHED_AT)
        for i in range(count)
    )
    session.commit()


def saved(session) -> list[str]:
    return sorted(session.scalars(select(ParcelShape.mblu)))


def test_fetch_pages_until_a_short_page_and_archives_each_reply(monkeypatch):
    monkeypatch.setattr(parcel_mosaic, "PAGE_SIZE", 2)
    seen: list[httpx.Request] = []
    archive = MagicMock()

    result = fetch(layer(features(3), seen=seen), archive)

    assert (len(result.features), result.expected) == (3, 3)
    pages = [r.url.params for r in seen[1:]]
    assert [p["resultOffset"] for p in pages] == ["0", "2"]
    assert all(p["outFields"] == "pid" for p in pages)
    assert all(p["orderByFields"] == "objectid" for p in pages)
    for request in seen:
        query = str(request.url).lower()
        assert not any(word in query for word in ("name", "streetaddress", "*", "%2a"))
    assert [call.args[1] for call in archive.add.call_args_list] == [
        str(r.url) for r in seen
    ]
    assert {call.args[0] for call in archive.add.call_args_list} == {"parcel_mosaic"}


@pytest.mark.parametrize("count", [4, 3], ids=["a multiple of the page", "not one"])
def test_fetch_stops_at_the_count_when_the_layer_keeps_serving_full_pages(
    monkeypatch, count
):
    monkeypatch.setattr(parcel_mosaic, "PAGE_SIZE", 2)
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "returnCountOnly" in request.url.params:
            return httpx.Response(200, json={"count": count})
        # The offset is ignored. Fail the test, rather than hang, if paging goes on.
        assert len(seen) <= 3
        return httpx.Response(200, json={"features": features(2)})

    result = fetch(httpx.Client(transport=httpx.MockTransport(handle)), MagicMock())

    assert (len(result.features), len(seen)) == (4, 3)


def test_an_error_object_with_status_200_is_an_error():
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"error": {"code": 400}})
        )
    )

    with pytest.raises(ValueError, match="returned an error"):
        fetch(client, MagicMock())


def test_features_with_one_pid_become_one_record_and_no_id_is_skipped():
    no_id = {"properties": {"pid": "NO ID"}, "geometry": None}

    parsed = parse(
        [feature("0001 0001 00000"), feature("0001 0001 00000"), no_id], FETCHED_AT
    )

    [record] = parsed.records
    assert (record.mblu, record.features, len(record.shape)) == ("1/1///", 2, 2)
    assert (parsed.skipped_no_id, parsed.repeats_merged) == (1, 1)


def test_a_readable_pid_with_no_geometry_fails_the_parse():
    bad = {"properties": {"pid": "0001 0001 00000"}, "geometry": None}

    with pytest.raises(ValueError):
        parse([bad], FETCHED_AT)


def test_a_good_run_replaces_the_table(db_session, small_floor):
    add_properties(db_session, "1/1///", "1/2///")
    add_shapes(db_session, 2)

    assert run(layer(features(2)), MagicMock()) == []

    assert saved(db_session) == ["1/1///", "1/2///"]


@pytest.mark.parametrize(
    ("mblus", "count", "problem"),
    [
        (["1/1///", "9/1///"], None, "only 1 of 2 parcels match"),
        (["1/1///"], 3, "the layer counts 3"),
        ([], None, "properties is empty"),
    ],
    ids=["low match rate", "short fetch", "no properties"],
)
def test_a_failed_check_keeps_the_old_rows(
    db_session, small_floor, mblus, count, problem
):
    add_properties(db_session, *mblus)
    add_shapes(db_session, 2)

    [found] = run(layer(features(2), count=count), MagicMock())

    assert problem in found
    assert saved(db_session) == ["old/0", "old/1"]


def test_a_big_drop_from_the_current_rows_keeps_the_old_rows(db_session):
    add_properties(db_session, "1/1///")
    add_shapes(db_session, 4300)

    [found] = run(layer(features(3000)), MagicMock())

    assert "too far from the 4300" in found
    assert len(saved(db_session)) == 4300


def test_a_first_load_under_the_floor_saves_nothing(db_session):
    add_properties(db_session, "1/1///")

    [found] = run(layer(features(2)), MagicMock())

    assert "first load" in found
    assert saved(db_session) == []


def test_main_returns_1_and_prints_what_failed(db_connection, monkeypatch, capsys):
    monkeypatch.setattr(parcel_mosaic, "run", lambda: ["too few"])

    assert parcel_mosaic.main() == 1
    assert "too few" in capsys.readouterr().err


def test_a_second_run_while_one_holds_the_lock_fetches_nothing(
    test_engine, monkeypatch, capsys
):
    called = MagicMock()
    monkeypatch.setattr(parcel_mosaic, "run", called)

    with advisory_lock(test_engine, PARCEL_SHAPES):
        assert parcel_mosaic.main() == 1

    called.assert_not_called()
    assert "in progress" in capsys.readouterr().err
