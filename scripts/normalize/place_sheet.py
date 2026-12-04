"""Put places on the map by hand, in bulk, from a spreadsheet.

    uv run place-sheet export [PATH] [--since 2026-01-01]
    uv run place-sheet import PATH
    uv run place-sheet keep PATH
    uv run place-sheet restore PATH

`export` writes the places that still sit on their street's point, busiest first: a
CSV with the address, street, current coordinates, calls, and a link to OpenStreetMap,
and two empty columns, `lat` and `lng`. Fill them in for the places you can find, and
leave the rest blank.

`import` reads the file back. A row with both columns filled moves that location to those
coordinates as a `manual` pin, which no job replaces. If the row also has a `source_url`
(an http or https link to the page that gave the spot), it is a `research` pin instead,
with the link kept. A blank row is skipped, and a row with a bad number, or a point outside
Lebanon, is rejected with its line number and changes nothing.

`keep` writes the hand work that a reset of the location tables would lose: every pin the
geocoder did not find, placed by hand or researched, and every spelling a person decided
on. `restore` puts them back, creating a location that is not there yet, and fails unless
every pin and every decision in the file is in place afterwards. It can set a location's
privacy flag but never clear it. A `human` spelling's own flag is restored as the person
left it. The files hold location text, so keep them in tmp/.
"""

import argparse
import csv
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse

from bootstrap import bootstrap
from locations.geocode import in_city_bounds
from postgres import get_engine, open_session, utc_now
from postgres.location_store import PERSON, join_location, location_key
from postgres.lock import GEOCODE, advisory_lock
from postgres.models.location import Location, LocationSpelling
from sqlalchemy import CursorResult, func, select, text, update
from sqlalchemy.orm import Session

from scripts.normalize.csv_cells import cell, uncell
from scripts.normalize.match_review import DEFAULT_DIR

DEFAULT_SINCE = date(2026, 1, 1)
COLUMNS = (
    "normalized_address",
    "name",
    "street",
    "current_lat",
    "current_lng",
    "calls",
    "openstreetmap",
    "lat",
    "lng",
    "source_url",
)
# The same tolerance on a coordinate that was written to the sheet and read back.
_SAME_POINT = 1e-7

# Places and house addresses on a street point, with the calls the map counts for them:
# every call except road traffic. A bare street is a road, so it is not listed. The
# category lives in the call_category() function, so the list exists once.
_APPROXIMATE_PLACES = text(
    """
    SELECT l.name AS normalized_address, l.lat, l.lng, l.street,
           COUNT(*) FILTER (
               WHERE call_category(le.incident_type, le.call_source) <> 'traffic'
           ) AS calls
    FROM locations l
    JOIN location_spellings s ON s.location_id = l.id
    JOIN log_entries le ON le.location = s.raw_address
    WHERE l.names_person_set_by <> 'person'
      AND l.coordinate_precision = 'approximate'
      AND l.kind IN ('place', 'address')
      AND (strpos(l.name, ', ') > 0 OR l.name ~ '^\\d')
      AND le.parse_error = false
      AND le.log_date >= :since
    GROUP BY l.id
    HAVING COUNT(*) FILTER (
               WHERE call_category(le.incident_type, le.call_source) <> 'traffic'
           ) > 0
    ORDER BY calls DESC, l.name
    """
)

# The pins no lookup would find again.
KEPT_PINS = ("manual", "research")
PLACE_COLUMNS = (
    "name",
    "kind",
    "street",
    "lat",
    "lng",
    "coordinate_precision",
    "geocoded_via",
    "geocode_source_url",
    "osm_ref",
    "names_person",
    "names_person_set_by",
)
# Filled for a decision about one spelling, and blank in the row of a pin.
SPELLING_COLUMNS = ("raw_address", "source", "spelling_names_person", "needs_review")
KEPT_COLUMNS = PLACE_COLUMNS + SPELLING_COLUMNS


@dataclass(frozen=True)
class Restored:
    """What a kept file holds, and how much of it is in place after a restore."""

    pins: int
    pins_carried: int
    decisions: int
    decisions_carried: int

    @property
    def complete(self) -> bool:
        return (self.pins, self.decisions) == (
            self.pins_carried,
            self.decisions_carried,
        )


@dataclass
class ImportResult:
    changed_places: int = 0
    blank: int = 0
    # (line number in the file, why)
    rejected: list[tuple[int, str]] = field(default_factory=list)


def export_sheet(session: Session, path: Path, since: date = DEFAULT_SINCE) -> int:
    """Write the sheet, and return how many places it lists."""
    rows = session.execute(_APPROXIMATE_PLACES, {"since": since}).all()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        for row in rows:
            writer.writerow(
                [
                    cell(row.normalized_address),
                    cell(row.normalized_address.split(", ")[0]),
                    cell(row.street or ""),
                    row.lat,
                    row.lng,
                    row.calls,
                    _map_link(row.lat, row.lng),
                    "",
                    "",
                    "",
                ]
            )
    return len(rows)


def _map_link(lat: float, lng: float) -> str:
    return f"https://www.openstreetmap.org/?mlat={lat}&mlon={lng}#map=18/{lat}/{lng}"


def import_sheet(session: Session, path: Path) -> ImportResult:
    result = ImportResult()
    with path.open(newline="") as handle:
        for line, row in enumerate(csv.DictReader(handle), start=2):
            _import_row(session, line, row, result)
    session.commit()
    return result


def _import_row(
    session: Session, line: int, row: dict[str, str], result: ImportResult
) -> None:
    typed_lat = (row.get("lat") or "").strip()
    typed_lng = (row.get("lng") or "").strip()
    if not typed_lat and not typed_lng:
        result.blank += 1
        return
    try:
        lat, lng = float(typed_lat), float(typed_lng)
        current = (float(row["current_lat"]), float(row["current_lng"]))
    except (ValueError, KeyError):
        result.rejected.append((line, "lat and lng must both be numbers"))
        return
    if not in_city_bounds(lat, lng):
        result.rejected.append((line, f"{lat}, {lng} is outside Lebanon"))
        return
    source_url = uncell((row.get("source_url") or "").strip())
    if source_url and not _is_web_url(source_url):
        result.rejected.append((line, "source_url must be an http or https link"))
        return
    changed = _place_by_hand(
        session,
        uncell(row.get("normalized_address", "")),
        current,
        lat,
        lng,
        source_url or None,
    )
    if changed == 0:
        result.rejected.append(
            (
                line,
                "the place is no longer on that street point, so nothing was changed",
            )
        )
        return
    result.changed_places += 1


def _place_by_hand(
    session: Session,
    name: str,
    current: tuple[float, float],
    lat: float,
    lng: float,
    source_url: str | None,
) -> int:
    """Move the location of that name, if it still sits on the sheet's point. A person's
    location is never matched, and one the geocode job moved since is left as it is.

    With a source URL the pin is `research`: found on a page, not checked by a person.
    Without one it is the person's own placement. Neither touches the privacy flag."""
    changed = cast(
        "CursorResult[Any]",
        session.execute(
            update(Location)
            .where(
                Location.key == location_key(name),
                Location.names_person_set_by != PERSON,
                Location.coordinate_precision == "approximate",
                func.abs(Location.lat - current[0]) < _SAME_POINT,
                func.abs(Location.lng - current[1]) < _SAME_POINT,
            )
            .values(
                lat=lat,
                lng=lng,
                geocoded_via="research" if source_url else "manual",
                # A point typed by hand is a point, whatever the last lookup said.
                coordinate_precision="exact",
                osm_ref=None,
                geocode_source_url=source_url,
                updated_at=utc_now(),
            )
        ),
    )
    return changed.rowcount


def keep_hand_work(session: Session, path: Path) -> tuple[int, int]:
    """Write every pin placed by hand or researched, and every spelling a person decided
    on. Returns how many of each."""
    pins = session.scalars(
        select(Location)
        .where(Location.geocoded_via.in_(KEPT_PINS))
        .order_by(Location.key)
    ).all()
    decisions = session.scalars(
        select(LocationSpelling)
        .where(
            LocationSpelling.source == "human",
            LocationSpelling.location_id.is_not(None),
        )
        .order_by(LocationSpelling.raw_address)
    ).all()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=KEPT_COLUMNS, restval="")
        writer.writeheader()
        for location in pins:
            writer.writerow(_place_cells(location))
        for spelling in decisions:
            assert spelling.location is not None
            writer.writerow(
                _place_cells(spelling.location)
                | {
                    "raw_address": cell(spelling.raw_address),
                    "source": spelling.source,
                    "spelling_names_person": spelling.names_person,
                    "needs_review": spelling.needs_review,
                }
            )
    return len(pins), len(decisions)


def _place_cells(location: Location) -> dict[str, Any]:
    values = {column: getattr(location, column) for column in PLACE_COLUMNS}
    return {k: cell("" if v is None else v) for k, v in values.items()}


def restore_hand_work(session: Session, path: Path) -> Restored:
    """Put a kept file back, pins first. Everything is carried unless something is wrong,
    such as two pins for one place."""
    with path.open(newline="") as handle:
        rows = [
            {column: uncell(value) for column, value in row.items()}
            for row in csv.DictReader(handle)
        ]
    pins = [row for row in rows if not row["raw_address"]]
    decisions = [row for row in rows if row["raw_address"]]
    for row in pins:
        _restore_pin(_restore_place(session, row), row)
    for row in decisions:
        _restore_decision(session, row)
    session.flush()
    carried_places = {
        location_key(row["name"])
        for row in pins
        if _carries_pin(_location_named(session, row["name"]), row)
    }
    result = Restored(
        pins=len(pins),
        pins_carried=len(carried_places),
        decisions=len(decisions),
        decisions_carried=sum(_carries_decision(session, row) for row in decisions),
    )
    session.commit()
    return result


def _location_named(session: Session, name: str) -> Location:
    return session.scalars(
        select(Location).where(Location.key == location_key(name))
    ).one()


def _restore_place(session: Session, row: dict[str, str]) -> Location:
    set_by = row["names_person_set_by"]
    # Joined as an answer, not as a person's edit, so the flag can only be set.
    location = join_location(
        session,
        row["name"],
        set_by="ai" if set_by == PERSON else set_by,
        names_person=row["names_person"] == "True",
        kind=row["kind"] or None,
        street=row["street"] or None,
    )
    if set_by == PERSON:
        location.names_person_set_by = PERSON
    location.updated_at = utc_now()
    return location


def _restore_pin(location: Location, row: dict[str, str]) -> None:
    location.lat, location.lng = float(row["lat"]), float(row["lng"])
    location.coordinate_precision = row["coordinate_precision"] or None
    location.geocoded_via = row["geocoded_via"]
    location.geocode_source_url = row["geocode_source_url"] or None
    location.osm_ref = row["osm_ref"] or None


def _restore_decision(session: Session, row: dict[str, str]) -> None:
    location = _restore_place(session, row)
    # The place's pin comes too, since no job looks up a place a person owns.
    if row["lat"] and location.lat is None:
        _restore_pin(location, row)
    spelling = session.scalar(
        select(LocationSpelling).where(
            LocationSpelling.raw_address == row["raw_address"]
        )
    )
    if spelling is None:
        spelling = LocationSpelling(
            raw_address=row["raw_address"], created_at=utc_now()
        )
        session.add(spelling)
    flagged = row["spelling_names_person"] == "True"
    # A person's word stands. Anything else can only set the flag.
    spelling.names_person = (
        flagged if row["source"] == "human" else flagged or bool(spelling.names_person)
    )
    spelling.location = location
    spelling.source = row["source"]
    spelling.needs_review = row["needs_review"] == "True"
    spelling.prompt_version = (
        None if row["source"] == "human" else spelling.prompt_version
    )
    spelling.updated_at = utc_now()
    session.flush()


def _carries_pin(location: Location, row: dict[str, str]) -> bool:
    return (location.lat, location.lng) == (float(row["lat"]), float(row["lng"]))


def _carries_decision(session: Session, row: dict[str, str]) -> bool:
    spelling = session.scalars(
        select(LocationSpelling).where(
            LocationSpelling.raw_address == row["raw_address"]
        )
    ).one()
    location = spelling.location
    return (
        location is not None
        and location.key == location_key(row["name"])
        and spelling.names_person == (row["spelling_names_person"] == "True")
        and (not row["lat"] or location.lat is not None)
    )


def _is_web_url(value: str) -> bool:
    parts = urlparse(value)
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def main(argv: Sequence[str] | None = None) -> int:
    bootstrap("place_sheet")
    args = _parse_args(argv)
    with advisory_lock(get_engine(), GEOCODE) as acquired:
        # The geocode lock, so a run of the job cannot move a row mid-import.
        if not acquired:
            print(
                "A geocode run is in progress. Try again when it finishes.",
                file=sys.stderr,
            )
            return 1
        with open_session() as session:
            if args.command == "keep":
                pins, decisions = keep_hand_work(session, args.path)
                print(f"Wrote {pins} pins and {decisions} decisions to {args.path}.")
                return 0
            if args.command == "restore":
                done = restore_hand_work(session, args.path)
                print(
                    f"{done.pins} pins in the file, {done.pins_carried} on their places. "
                    f"{done.decisions} decisions in the file, "
                    f"{done.decisions_carried} in place."
                )
                return 0 if done.complete else 1
            if args.command == "export":
                path = (
                    args.path or DEFAULT_DIR / f"place-sheet-{date.today():%Y%m%d}.csv"
                )
                count = export_sheet(session, path, args.since)
                print(
                    f"Wrote {count} places to {path}. Fill in lat and lng, then import it."
                )
                return 0
            result = import_sheet(session, args.path)
    print(
        f"{result.changed_places} places set by hand, "
        f"{result.blank} blank rows skipped, {len(result.rejected)} rejected."
    )
    for line, why in result.rejected:
        print(f"  line {line}: {why}")
    return 1 if result.rejected else 0


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="place-sheet",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="Write the sheet.")
    export.add_argument("path", type=Path, nargs="?")
    export.add_argument("--since", type=date.fromisoformat, default=DEFAULT_SINCE)
    read = commands.add_parser("import", help="Read the filled sheet back.")
    read.add_argument("path", type=Path)
    for name, text_ in (
        ("keep", "Write the hand work that a reset would lose."),
        ("restore", "Put a kept file back."),
    ):
        commands.add_parser(name, help=text_).add_argument("path", type=Path)
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.exit(main())
