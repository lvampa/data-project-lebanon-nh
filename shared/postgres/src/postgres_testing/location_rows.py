"""A spelling and its location as one row, for tests that arrange and assert on both."""

from datetime import datetime
from types import SimpleNamespace
from typing import Any

from postgres.location_store import location_key
from postgres.models.location import Location, LocationSpelling
from sqlalchemy import select
from sqlalchemy.orm import Session

NOW = datetime(2026, 11, 23)
SPELLING_COLUMNS = (
    "source",
    "prompt_version",
    "ai_call_id",
    "needs_review",
    "failed_attempts",
)


def add_row(session: Session, raw: str, **columns: Any) -> LocationSpelling:
    """A spelling of `raw`. With a `name`, it sits on the location of that name, which is
    created with the other columns unless another spelling made it already."""
    spelling_values = {k: columns.pop(k) for k in SPELLING_COLUMNS if k in columns}
    # `names_person` is the location's. This is the spelling's own.
    spelling_values["names_person"] = columns.pop("spelling_names_person", False)
    name = columns.pop("name", None)
    location = None
    if name is not None:
        location = _location(session, name, spelling_values.get("source"), columns)
    spelling = LocationSpelling(
        raw_address=raw,
        location=location,
        created_at=NOW,
        updated_at=NOW,
        **spelling_values,
    )
    session.add(spelling)
    session.commit()
    return spelling


def _location(
    session: Session, name: str, source: str | None, columns: dict[str, Any]
) -> Location:
    existing = session.scalar(
        select(Location).where(Location.key == location_key(name))
    )
    if existing is not None:
        for column, value in columns.items():
            setattr(existing, column, value)
        return existing
    set_by = {"human": "person", "rule": "rule"}.get(source or "", "ai")
    location = Location(
        key=location_key(name),
        name=name,
        created_at=NOW,
        updated_at=NOW,
        **{"names_person_set_by": set_by, **columns},
    )
    session.add(location)
    return location


def find_row(session: Session, raw: str) -> SimpleNamespace | None:
    """The spelling's columns and its location's, read fresh. The location's are None for
    a spelling with none."""
    session.expire_all()
    spelling = session.scalar(
        select(LocationSpelling).where(LocationSpelling.raw_address == raw)
    )
    if spelling is None:
        return None
    location = spelling.location
    values = {
        column.name: getattr(location, column.name) if location is not None else None
        for column in Location.__table__.columns
    }
    values |= {column: getattr(spelling, column) for column in SPELLING_COLUMNS}
    values["spelling_names_person"] = spelling.names_person
    return SimpleNamespace(
        **values | {"location_id": spelling.location_id, "raw_address": raw}
    )


def the_row(session: Session, raw: str) -> SimpleNamespace:
    row = find_row(session, raw)
    assert row is not None, f"no spelling {raw!r}"
    return row
