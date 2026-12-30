"""Parcel ids and outlines from the NH Parcel Mosaic. Pure functions, no I/O."""

import math
import re
from typing import Any

Ring = list[tuple[float, float]]  # (lng, lat), closed
Polygon = list[Ring]  # shell first, then holes
MultiPolygon = list[Polygon]

PID = re.compile(r"([0-9A-Z]{4}) ([0-9A-Z]{4}) ([0-9A-Z]{5})")

# A flat projection is close enough over one town.
LEBANON_LATITUDE = 43.64
METERS_PER_DEGREE_LAT = 111_320.0
METERS_PER_DEGREE_LNG = METERS_PER_DEGREE_LAT * math.cos(math.radians(LEBANON_LATITUDE))
DECIMALS = 6
MIN_RING_POINTS = 4


def pid_to_mblu(pid: str) -> str | None:
    """The mosaic's `0106 0032 00000` as our `106/32///`, or None when it is not a parcel id."""
    match = PID.fullmatch(pid)
    if match is None:
        return None
    map_number, lot, sub = (part.lstrip("0") for part in match.groups())
    return f"{map_number or '0'}/{lot or '0'}/{sub}//"


def as_multipolygon(geometry: dict[str, Any]) -> MultiPolygon:
    """A GeoJSON Polygon or MultiPolygon as a MultiPolygon of finite (lng, lat) points."""
    if not isinstance(geometry, dict):
        raise ValueError("feature has no geometry")
    kind = geometry.get("type")
    coordinates: Any = geometry.get("coordinates")
    if kind == "Polygon":
        coordinates = [coordinates]
    elif kind != "MultiPolygon":
        raise ValueError(f"unexpected geometry type {kind!r}")
    try:
        shape = [[_ring(ring) for ring in polygon] for polygon in coordinates]
    except (TypeError, IndexError) as exc:
        raise ValueError("unreadable coordinates") from exc
    if not shape or not all(shape):
        raise ValueError("geometry has no rings")
    return shape


def _ring(points: list[list[float]]) -> Ring:
    ring = [(float(point[0]), float(point[1])) for point in points]
    if len(ring) < MIN_RING_POINTS:
        raise ValueError(f"ring has {len(ring)} points")
    if not all(math.isfinite(value) for point in ring for value in point):
        raise ValueError("ring has a coordinate that is not finite")
    return ring


def simplify(shape: MultiPolygon, tolerance_m: float = 1.0) -> MultiPolygon:
    """Douglas-Peucker on each ring, rounded to 6 decimals."""
    return [
        [_simplify_ring(ring, tolerance_m) for ring in polygon] for polygon in shape
    ]


def _simplify_ring(ring: Ring, tolerance_m: float) -> Ring:
    meters = [
        (lng * METERS_PER_DEGREE_LNG, lat * METERS_PER_DEGREE_LAT) for lng, lat in ring
    ]
    # A ring starts where it ends, which leaves no baseline to measure from. Split it at
    # the point farthest from its start and simplify the two halves as open lines.
    split = max(range(len(ring)), key=lambda i: math.dist(meters[0], meters[i]))
    kept = sorted(
        _kept_points(meters, 0, split, tolerance_m)
        | _kept_points(meters, split, len(ring) - 1, tolerance_m)
    )
    if len(kept) < MIN_RING_POINTS:
        kept = list(range(len(ring)))
    return [(round(ring[i][0], DECIMALS), round(ring[i][1], DECIMALS)) for i in kept]


def _kept_points(
    points: list[tuple[float, float]], first: int, last: int, tolerance_m: float
) -> set[int]:
    """The indices Douglas-Peucker keeps between `first` and `last`, both included."""
    kept = {first, last}
    # A stack, since a long ring would pass Python's recursion limit.
    spans = [(first, last)]
    while spans:
        start, end = spans.pop()
        if end - start < 2:
            continue
        farthest = max(
            range(start + 1, end),
            key=lambda i: _distance_to_segment(points[i], points[start], points[end]),
        )
        if _distance_to_segment(points[farthest], points[start], points[end]) > (
            tolerance_m
        ):
            kept.add(farthest)
            spans += [(start, farthest), (farthest, end)]
    return kept


def _distance_to_segment(
    point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]
) -> float:
    dx, dy = end[0] - start[0], end[1] - start[1]
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return math.dist(point, start)
    along = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length_squared
    along = max(0.0, min(1.0, along))
    return math.dist(point, (start[0] + along * dx, start[1] + along * dy))
