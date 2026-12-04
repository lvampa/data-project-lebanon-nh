from datetime import datetime
from typing import Any, cast

import logfire
from locations.geocode import GeocodeUnavailable, geocode
from postgres import utc_now
from postgres.location_store import PERSON, join_location
from postgres.models.location import MAX_GEOCODE_ATTEMPTS, Location, LocationSpelling
from postgres.models.log_entry import LogEntry
from sqlalchemy import ColumnElement, CursorResult, and_, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from api.deps import NormalizationFilter, Paging
from api.schemas import AddressRecord, AddressResult, AddressUpdate, Page
from api.services.normalizations import apply_filter


def list_addresses(
    db: Session,
    paging: Paging,
    filters: NormalizationFilter,
    *,
    unplaced: bool | None = None,
) -> Page[AddressRecord]:
    """One row for each raw text in the log, with the location it is on."""
    columns = (
        Location.name.label("normalized_address"),
        Location.kind,
        LocationSpelling.source,
        LocationSpelling.needs_review,
        Location.names_person,
        LocationSpelling.names_person.label("spelling_names_person"),
        Location.lat,
        Location.lng,
    )
    stmt = (
        select(LogEntry.location, func.count().label("count"), *columns)
        .outerjoin(LocationSpelling, LogEntry.location == LocationSpelling.raw_address)
        .outerjoin(Location, Location.id == LocationSpelling.location_id)
        .where(LogEntry.location.isnot(None))
        .group_by(LogEntry.location, Location.id, LocationSpelling.id)
    )
    stmt = apply_filter(
        stmt,
        LocationSpelling.source,
        LocationSpelling.needs_review,
        LocationSpelling.location_id,
        filters,
    )
    if unplaced is not None:
        stmt = stmt.where(_unplaced() if unplaced else _unplaced().is_not(True))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(
        paging.apply(stmt.order_by(func.count().desc(), LogEntry.location))
    ).all()
    return Page[AddressRecord](
        total=total,
        page=paging.page,
        per_page=paging.per_page,
        items=[
            AddressRecord(
                raw_address=r.location,
                count=r.count,
                normalized_address=r.normalized_address,
                kind=r.kind,
                source=r.source,
                needs_review=bool(r.needs_review),
                names_person=bool(r.names_person),
                spelling_names_person=bool(r.spelling_names_person),
                lat=r.lat,
                lng=r.lng,
                is_normalized=r.normalized_address is not None,
            )
            for r in rows
        ],
    )


def _unplaced() -> ColumnElement[bool]:
    """No point, and the geocode job has stopped looking for one."""
    return and_(
        Location.lat.is_(None),
        Location.geocode_attempts >= MAX_GEOCODE_ATTEMPTS,
    )


def update_address(
    db: Session,
    raw_address: str,
    update: AddressUpdate,
    *,
    nominatim_contact: str | None,
) -> AddressResult:
    """Put the raw text on the location a person names, creating it if needed.

    The name, the place's flag, the notes and any pin belong to the location, so they reach
    every spelling on it. The spelling's own flag is about this text alone.
    """
    now = utc_now()
    with logfire.span("name a location {raw_address}", raw_address=raw_address):
        location = join_location(
            db,
            update.normalized_address,
            set_by=PERSON,
            names_person=update.names_person,
            kind=update.kind,
        )
        if update.notes is not None:
            location.notes = update.notes
        _place(location, update, nominatim_contact)
        _name_spelling(db, raw_address, location.id, update.spelling_names_person, now)
        db.flush()
        result = AddressResult(
            raw_address=raw_address,
            normalized_address=location.name,
            lat=location.lat,
            lng=location.lng,
            geocoded_via=location.geocoded_via,
            spellings=_spelling_count(db, location.id),
        )
        db.commit()
    return result


def _name_spelling(
    db: Session,
    raw_address: str,
    location_id: int,
    names_person: bool | None,
    now: datetime,
) -> None:
    # A human value has no prompt version. The AI call that came before it stays in
    # ai_call_id, so the AI's answer can be compared with this correction.
    changes = {
        "location_id": location_id,
        "source": "human",
        "needs_review": False,
        "prompt_version": None,
        "updated_at": now,
        **({} if names_person is None else {"names_person": names_person}),
    }
    db.execute(
        insert(LocationSpelling)
        .values(raw_address=raw_address, created_at=now, **changes)
        .on_conflict_do_update(index_elements=["raw_address"], set_=changes)
    )


def _spelling_count(db: Session, location_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(LocationSpelling)
            .where(LocationSpelling.location_id == location_id)
        )
        or 0
    )


def _place(
    location: Location, update: AddressUpdate, nominatim_contact: str | None
) -> None:
    """Write the typed pin, or look one up for a location that has none. An existing pin is
    never replaced by a lookup, since other spellings share it."""
    if update.lat is not None:
        location.lat, location.lng = update.lat, update.lng
        location.geocoded_via = "manual"
        # A point Connor typed is a point, whatever the last lookup said.
        location.coordinate_precision = "exact"
        # The pin no longer comes from the map feature it pointed at.
        location.osm_ref = None
        location.geocode_source_url = None
        return
    if not update.geocode or location.lat is not None:
        return
    try:
        found = geocode(f"{location.name}, Lebanon, NH, USA", contact=nominatim_contact)
    except GeocodeUnavailable as exc:
        logfire.warning("geocoder unavailable, left unplaced: {error}", error=str(exc))
        return
    # Coordinates Connor types are accepted anywhere. geocode() already treats a match
    # outside Lebanon, NH as a miss.
    if found is None:
        logfire.info("geocode miss for {address}", address=location.name)
        return
    location.lat, location.lng = found.lat, found.lng
    location.coordinate_precision = found.precision
    location.geocoded_via = "nominatim"


def delete_address(db: Session, raw_address: str) -> bool:
    """Hand a raw text back to AI: its spelling and failed attempts go, and the location
    stays. False if there was no spelling."""
    with logfire.span(
        "delete location spelling {raw_address}", raw_address=raw_address
    ):
        result = db.execute(
            delete(LocationSpelling).where(LocationSpelling.raw_address == raw_address)
        )
        db.commit()
    return cast(CursorResult[Any], result).rowcount > 0
