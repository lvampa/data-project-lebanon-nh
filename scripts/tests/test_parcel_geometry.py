import math

import pytest

from scripts.scrape.parcel_geometry import (
    METERS_PER_DEGREE_LAT,
    METERS_PER_DEGREE_LNG,
    as_multipolygon,
    pid_to_mblu,
    simplify,
)

LNG, LAT = -72.25, 43.64


def at(x_m: float, y_m: float) -> tuple[float, float]:
    """A point this many metres east and north of the test origin."""
    return (LNG + x_m / METERS_PER_DEGREE_LNG, LAT + y_m / METERS_PER_DEGREE_LAT)


def rounded(ring):
    return [(round(x, 6), round(y, 6)) for x, y in ring]


def square_with_notch(depth_m: float):
    points = [(0, 0), (100, 0), (100, 100), (50, 100 - depth_m), (0, 100), (0, 0)]
    return [at(x, y) for x, y in points]


SQUARE = [at(x, y) for x, y in [(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)]]


@pytest.mark.parametrize(
    ("pid", "mblu"),
    [
        ("0106 0032 00000", "106/32///"),
        ("0074 0003 00908", "74/3/908//"),
        ("0106 0046 0000A", "106/46/A//"),
        ("0000 0000 00000", "0/0///"),
        ("0010 0011 02500", "10/11/2500//"),
        ("NO ID", None),
        ("0106 0032 00000 extra", None),
        ("106 32 0", None),
        ("", None),
    ],
)
def test_pid_to_mblu(pid, mblu):
    assert pid_to_mblu(pid) == mblu


def test_a_polygon_becomes_a_multipolygon():
    geometry = {"type": "Polygon", "coordinates": [SQUARE]}

    assert as_multipolygon(geometry) == [[SQUARE]]
    assert as_multipolygon({"type": "MultiPolygon", "coordinates": [[SQUARE]]}) == [
        [SQUARE]
    ]


@pytest.mark.parametrize(
    "geometry",
    [
        None,
        {"type": "Point", "coordinates": [LNG, LAT]},
        {"type": "Polygon", "coordinates": [SQUARE[:3]]},
        {"type": "Polygon", "coordinates": []},
        {"type": "Polygon", "coordinates": None},
        {"type": "Polygon", "coordinates": [[[math.nan, LAT]] * 4]},
        {"type": "Polygon", "coordinates": [[["x", LAT]] * 4]},
        {"type": "Polygon", "coordinates": [[[LNG]] * 4]},
    ],
)
def test_bad_geometry_is_a_value_error(geometry):
    with pytest.raises(ValueError):
        as_multipolygon(geometry)


def test_a_half_metre_notch_is_simplified_away():
    assert simplify([[square_with_notch(0.5)]]) == [[rounded(SQUARE)]]


def test_a_two_metre_notch_stays():
    notched = square_with_notch(2)

    assert simplify([[notched]]) == [[rounded(notched)]]


def test_a_ring_never_drops_under_four_points():
    tiny = [at(x, y) for x, y in [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2), (0, 0)]]

    [[ring]] = simplify([[tiny]])

    assert ring == rounded(tiny)
