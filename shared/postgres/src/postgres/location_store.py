"""How a name joins a location. Normalize, the admin API and the place sheet all come
through here, so the rule for a place's own flag has one home. `names_person` here is about
the place's name. What a raw text says is on its spelling.

A location is keyed on the canonical form of its name. A rule or AI answer that joins one
changes nothing but the flag, and can only set it. A person's edit writes what they typed.
"""

from locations.canonical import canonical_address
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from postgres.clock import utc_now
from postgres.models.location import Location

PERSON = "person"


def location_key(name: str) -> str:
    return canonical_address(name)


def join_location(
    session: Session,
    name: str,
    *,
    set_by: str,
    names_person: bool,
    kind: str | None = None,
    street: str | None = None,
    geocode_query: str | None = None,
) -> Location:
    """The location for `name`, created if there is none, and locked until commit.

    `set_by` is `rule`, `ai` or `person`. Kind, street and query are taken only by a new
    location, except that a person's kind and name replace the stored ones.
    """
    now = utc_now()
    key = location_key(name)
    session.execute(
        insert(Location)
        .values(
            key=key,
            name=name,
            kind=kind,
            street=street,
            geocode_query=geocode_query,
            names_person=names_person,
            names_person_set_by=set_by,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing(index_elements=["key"])
    )
    location = session.scalars(
        select(Location)
        .where(Location.key == key)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    if set_by == PERSON:
        location.name = name
        location.kind = kind or location.kind
        location.names_person = names_person
        location.names_person_set_by = PERSON
        location.updated_at = now
    elif names_person:
        _flag(location, set_by)
    session.flush()
    return location


def _flag(location: Location, set_by: str) -> None:
    """Set the place's flag for a rule or AI answer. There is no way to clear it here."""
    if location.names_person:
        return
    location.names_person = True
    # A person's location stays theirs: the jobs that skip it go on skipping it.
    if location.names_person_set_by != PERSON:
        location.names_person_set_by = set_by
    location.updated_at = utc_now()


def disagrees(location: Location, kind: str | None, street: str | None) -> bool:
    """Whether an answer that joined this location says something else about it."""
    other_kind = kind is not None and kind != location.kind
    other_street = bool(street and location.street and street != location.street)
    return other_kind or other_street
