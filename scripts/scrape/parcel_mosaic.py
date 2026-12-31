"""Lebanon's parcel outlines from the NH Parcel Mosaic (NH DRA, hosted by NH GRANIT).

    uv run parcel-shapes

One count query, then the features in pages. Only `pid` and the geometry are requested.
Every reply is archived as fetched. The `parcel_shapes` table is replaced in one
transaction, and a failed check leaves the old one. See docs/specs/parcel-shapes/design.md.
"""

import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
import logfire
from bootstrap import bootstrap
from mongo.archive import ArchivedResponse, RawArchive, archive_collection
from mongo.client import get_db
from postgres import get_engine, open_session
from postgres.lock import PARCEL_SHAPES, advisory_lock
from postgres.models.parcel_shape import ParcelShape
from postgres.models.property import Property
from sqlalchemy import func, insert, select, text
from sqlalchemy.orm import Session

from scripts.models import ParcelShapeRecord
from scripts.scrape.parcel_geometry import (
    MultiPolygon,
    as_multipolygon,
    pid_to_mblu,
    simplify,
)

LAYER_URL = "https://nhgeodata.unh.edu/hosting/rest/services/Hosted/CAD_ParcelMosaic/FeatureServer/1/query"
WHERE = "Town='Lebanon'"
# The layer also holds owner names and street addresses, which are never requested.
OUT_FIELDS = "pid"
PAGE_SIZE = 2000
ARCHIVE_SOURCE = "parcel_mosaic"
TIMEOUT_SECONDS = 120
SAVE_CHUNK_ROWS = 500
# Validation measured 0.990, any parent counted.
MIN_MATCHED_SHARE = 0.90
# Records, not features: about 4,300 from 4,369 features.
FIRST_LOAD_FLOOR = 4000
MAX_COUNT_CHANGE = 0.10


@dataclass(frozen=True)
class FetchResult:
    features: list[dict[str, Any]]
    # From the count query.
    expected: int


@dataclass(frozen=True)
class ParsedShapes:
    records: list[ParcelShapeRecord]
    skipped_no_id: int
    repeats_merged: int


def _query(
    client: httpx.Client, archive: RawArchive, params: dict[str, str | int]
) -> dict[str, Any]:
    response = client.get(LAYER_URL, params={"where": WHERE} | params)
    response.raise_for_status()
    archive.add(
        ARCHIVE_SOURCE,
        str(response.request.url),
        ArchivedResponse(
            url=str(response.url),
            status=response.status_code,
            content_type=response.headers.get("Content-Type"),
            body=response.content,
            fetched_at=datetime.now(UTC),
            spider="parcel_mosaic",
        ),
    )
    reply = response.json()
    # ArcGIS reports a bad query as an error object with status 200.
    if not isinstance(reply, dict) or "error" in reply:
        raise ValueError(f"the layer returned an error for {response.request.url}")
    return reply


def fetch(client: httpx.Client, archive: RawArchive) -> FetchResult:
    count = _query(client, archive, {"returnCountOnly": "true", "f": "json"})
    expected = count.get("count")
    if not isinstance(expected, int):
        raise ValueError("the count query returned no count")
    features: list[dict[str, Any]] = []
    while True:
        reply = _query(
            client,
            archive,
            {
                "outFields": OUT_FIELDS,
                "outSR": 4326,
                "f": "geojson",
                # Paging without an order can skip or repeat features.
                "orderByFields": "objectid",
                "resultRecordCount": PAGE_SIZE,
                "resultOffset": len(features),
            },
        )
        page = reply.get("features")
        if not isinstance(page, list):
            raise ValueError("a page returned no feature list")
        features += page
        # The count bounds the loop if the layer ignores the offset.
        if len(page) < PAGE_SIZE or len(features) >= expected:
            return FetchResult(features, expected)


def parse(features: list[dict[str, Any]], fetched_at: datetime) -> ParsedShapes:
    """One record per MBLU. Features without a parcel id are counted and skipped."""
    shapes: dict[str, MultiPolygon] = {}
    merged: dict[str, int] = {}
    skipped = 0
    for feature in features:
        pid = (feature.get("properties") or {}).get("pid")
        mblu = pid_to_mblu(pid) if isinstance(pid, str) else None
        if mblu is None:
            skipped += 1
            continue
        # A parcel in several parts comes as several features with one pid.
        shapes.setdefault(mblu, []).extend(
            as_multipolygon(feature.get("geometry") or {})
        )
        merged[mblu] = merged.get(mblu, 0) + 1
    records = [
        ParcelShapeRecord(
            mblu=mblu,
            shape=simplify(shape),
            features=merged[mblu],
            fetched_at=fetched_at,
        )
        for mblu, shape in shapes.items()
    ]
    repeats = sum(merged.values()) - len(records)
    return ParsedShapes(records, skipped, repeats)


def check_parsed(
    parsed: ParsedShapes, fetched: FetchResult, current_rows: int, properties: int
) -> list[str]:
    """What is wrong with the reply, before anything is written."""
    problems: list[str] = []
    if len(fetched.features) != fetched.expected:
        problems.append(
            f"fetched {len(fetched.features)} features, the layer counts {fetched.expected}"
        )
    records = len(parsed.records)
    if not current_rows and records < FIRST_LOAD_FLOOR:
        problems.append(
            f"{records} records is under {FIRST_LOAD_FLOOR} for a first load"
        )
    if current_rows and abs(records - current_rows) > current_rows * MAX_COUNT_CHANGE:
        problems.append(
            f"{records} records is too far from the {current_rows} in the table"
        )
    if not properties:
        problems.append("properties is empty, run build_properties first")
    return problems


def check_matches(session: Session) -> list[str]:
    """Whether enough parcels match a shape. Read after the insert, before the commit."""
    matched, total = session.execute(
        text(
            "SELECT count(*) FILTER (WHERE match <> 'none'), count(*)"
            " FROM parcel_shape_matches"
        )
    ).one()
    if matched < total * MIN_MATCHED_SHARE:
        return [f"only {matched} of {total} parcels match a shape"]
    return []


def save(session: Session, records: list[ParcelShapeRecord]) -> None:
    session.execute(text("TRUNCATE parcel_shapes"))
    for start in range(0, len(records), SAVE_CHUNK_ROWS):
        chunk = records[start : start + SAVE_CHUNK_ROWS]
        session.execute(insert(ParcelShape), [r.model_dump() for r in chunk])


def _log_matches(session: Session, parsed: ParsedShapes) -> None:
    unused, refused = session.execute(
        text(
            "SELECT"
            " (SELECT count(*) FROM parcel_shapes s WHERE NOT EXISTS"
            "   (SELECT 1 FROM parcel_shape_matches m WHERE m.shape_mblu = s.mblu)),"
            " (SELECT count(*) FROM parcel_shape_matches WHERE match = 'other_owner')"
        )
    ).one()
    logfire.info(
        "parcel shapes saved: {rows}, NO ID skipped: {skipped}, repeats merged: {merged},"
        " shapes with no parcel: {unused}, parents refused as another owner's: {refused}",
        rows=len(parsed.records),
        skipped=parsed.skipped_no_id,
        merged=parsed.repeats_merged,
        unused=unused,
        refused=refused,
    )


def _replace(session: Session, parsed: ParsedShapes, fetched: FetchResult) -> list[str]:
    current_rows = session.scalar(select(func.count()).select_from(ParcelShape)) or 0
    properties = session.scalar(select(func.count()).select_from(Property)) or 0
    problems = check_parsed(parsed, fetched, current_rows, properties)
    if problems:
        return problems
    with logfire.span("save parcel shapes", rows=len(parsed.records)):
        save(session, parsed.records)
        problems = check_matches(session)
        if problems:
            session.rollback()
            return problems
        _log_matches(session, parsed)
        session.commit()
    return []


def run(
    client: httpx.Client | None = None, archive: RawArchive | None = None
) -> list[str]:
    """Fetch, check and replace the table. Returns what failed, empty when it saved."""
    archive = archive or RawArchive(archive_collection(get_db()))
    try:
        with client or httpx.Client(timeout=TIMEOUT_SECONDS) as http:
            fetched = fetch(http, archive)
    finally:
        archive.flush()
    parsed = parse(fetched.features, datetime.now(UTC))
    with open_session() as session:
        problems = _replace(session, parsed, fetched)
    for problem in problems:
        logfire.error("parcel shapes not saved: {problem}", problem=problem)
    return problems


def main() -> int:
    bootstrap("parcel-shapes")
    with advisory_lock(get_engine(), PARCEL_SHAPES) as acquired:
        if not acquired:
            print("Another parcel-shapes run is in progress.", file=sys.stderr)
            return 1
        try:
            problems = run()
        except (ValueError, httpx.HTTPError) as exc:
            logfire.error("parcel shapes failed: {error}", error=str(exc))
            print(f"parcel_shapes: {exc}", file=sys.stderr)
            return 1
    for problem in problems:
        print(f"parcel_shapes: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
