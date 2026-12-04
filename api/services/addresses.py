from typing import Any, cast

import logfire
from locations.geocode import GeocodeUnavailable, geocode
from postgres import utc_now
from postgres.models.address_normalization import (
    MAX_GEOCODE_ATTEMPTS,
    AddressNormalization,
)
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
    columns = (
        AddressNormalization.normalized_address,
        AddressNormalization.kind,
        AddressNormalization.source,
        AddressNormalization.needs_review,
        AddressNormalization.names_person,
        AddressNormalization.lat,
        AddressNormalization.lng,
    )
    stmt = (
        select(LogEntry.location, func.count().label("count"), *columns)
        .outerjoin(
            AddressNormalization,
            LogEntry.location == AddressNormalization.raw_address,
        )
        .where(LogEntry.location.isnot(None))
        .group_by(LogEntry.location, *columns)
    )
    stmt = apply_filter(
        stmt,
        AddressNormalization.source,
        AddressNormalization.needs_review,
        AddressNormalization.normalized_address,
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
        AddressNormalization.lat.is_(None),
        AddressNormalization.geocode_attempts >= MAX_GEOCODE_ATTEMPTS,
    )


def update_address(
    db: Session,
    raw_address: str,
    update: AddressUpdate,
    *,
    nominatim_contact: str | None,
) -> AddressResult:
    now = utc_now()
    # A human value has no prompt version. The AI call that came before it stays in
    # ai_call_id, so the AI's answer can be compared with this correction.
    changes = {
        "normalized_address": update.normalized_address,
        "names_person": update.names_person,
        "notes": update.notes,
        "source": "human",
        "needs_review": False,
        "prompt_version": None,
        "updated_at": now,
        **_new_coordinates(update, nominatim_contact),
        **({"kind": update.kind} if update.kind else {}),
    }
    with logfire.span(
        "upsert address normalization {raw_address}", raw_address=raw_address
    ):
        stored = db.execute(
            insert(AddressNormalization)
            .values(raw_address=raw_address, created_at=now, **changes)
            .on_conflict_do_update(index_elements=["raw_address"], set_=changes)
            .returning(
                AddressNormalization.lat,
                AddressNormalization.lng,
                AddressNormalization.geocoded_via,
            )
        ).one()
        db.commit()
    return AddressResult(
        raw_address=raw_address,
        normalized_address=update.normalized_address,
        lat=stored.lat,
        lng=stored.lng,
        geocoded_via=stored.geocoded_via,
    )


def _new_coordinates(update: AddressUpdate, nominatim_contact: str | None) -> dict:
    """Coordinates to write, or {} to keep whatever the row already has."""
    if update.lat is not None:
        return {
            "lat": update.lat,
            "lng": update.lng,
            "geocoded_via": "manual",
            # A point Connor typed is a point, whatever the last lookup said.
            "coordinate_precision": "exact",
            # The pin no longer comes from the map feature the row pointed at.
            "osm_ref": None,
            "geocode_source_url": None,
        }
    if update.geocode:
        try:
            found = geocode(
                f"{update.normalized_address}, Lebanon, NH, USA",
                contact=nominatim_contact,
            )
        except GeocodeUnavailable as exc:
            logfire.warning(
                "geocoder unavailable, keeping coordinates: {error}", error=str(exc)
            )
            return {}
        # Coordinates Connor types are accepted anywhere. geocode() already treats a
        # match outside Lebanon, NH as a miss.
        if found is not None:
            return {
                "lat": found.lat,
                "lng": found.lng,
                "geocoded_via": "nominatim",
                "coordinate_precision": found.precision,
                "osm_ref": None,
                "geocode_source_url": None,
            }
        logfire.info(
            "geocode miss keeps existing coordinates for {address}",
            address=update.normalized_address,
        )
    return {}


def delete_address(db: Session, raw_address: str) -> bool:
    """Hand a value back to AI: its row and its failed attempts go. False if no row."""
    with logfire.span(
        "delete address normalization {raw_address}", raw_address=raw_address
    ):
        result = db.execute(
            delete(AddressNormalization).where(
                AddressNormalization.raw_address == raw_address
            )
        )
        db.commit()
    return cast(CursorResult[Any], result).rowcount > 0
