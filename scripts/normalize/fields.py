"""What differs between the two normalized fields, behind one interface.

The job asks each field to plan its run (settle what needs no AI, and say what to
send), build a call, check the answer, and store the result. Everything else, the
batching, the call budget, the call records and the exit code, is the same for both,
so it lives in job.py.

This is the only code that reads raw values or writes normalizations. A row
whose source is `human` is never selected and never written. A location answer is a
spelling and the location its name joins, and neither flag is ever cleared here.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from locations.canonical import canonical_address, canonical_crossing, crossing_key
from postgres import utc_now
from postgres.location_store import PERSON, disagrees, join_location, location_key
from postgres.models.incident_type_category import IncidentTypeCategory
from postgres.models.location import Location, LocationSpelling
from postgres.models.log_entry import LogEntry
from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from scripts.normalize.checks import (
    Accepted,
    Checked,
    check_incident_types,
    check_locations,
)
from scripts.normalize.prompts import (
    INCIDENT_TYPE_PROMPT_VERSION,
    LOCATION_PROMPT_VERSION,
    IncidentTypeAnswer,
    IncidentTypeItem,
    LocationAnswer,
    LocationItem,
    incident_type_prompt,
    location_prompt,
    location_prompt_version,
)
from scripts.normalize.rules import (
    CanonicalLocation,
    PlaceNormalization,
    apply_rules,
    rules_prompt_version,
)

MAX_ATTEMPTS = 3


@dataclass(frozen=True)
class Group:
    """Raw values that count as one value. One of them is sent; all of them are filled."""

    raws: tuple[str, ...]

    @property
    def sent(self) -> str:
        return self.raws[0]


@dataclass(frozen=True)
class Plan:
    groups: list[Group]
    # Rows written during planning, by copying a sibling or by a rule.
    settled: int


@dataclass(frozen=True)
class Request:
    prompt: str
    schema: dict[str, Any]
    sent: list[str]


class Field(Protocol):
    name: str

    def can_call(self) -> bool: ...

    def version(self) -> str: ...

    def plan(self, session: Session, redo: bool) -> Plan: ...

    def request(self, groups: Sequence[Group]) -> Request: ...

    def check(self, answer: Any, sent: Sequence[str]) -> Checked[Any]: ...

    def store(
        self,
        session: Session,
        group: Group,
        accepted: Accepted[Any],
        ai_call_id: str | None,
    ) -> int: ...

    def fail(self, session: Session, group: Group) -> int: ...

    def waiting(self, session: Session) -> int: ...

    def entries(self, session: Session, raws: Sequence[str]) -> int:
        """How many log entries carry any of these raw values."""
        ...


# --- incident types ---


def _folded(name: str) -> str:
    return " ".join(name.lower().split())


class IncidentTypes:
    name = "incident_type"

    def __init__(self) -> None:
        self._names_in_use: list[str] = []

    def can_call(self) -> bool:
        return True

    def version(self) -> str:
        return INCIDENT_TYPE_PROMPT_VERSION

    def plan(self, session: Session, redo: bool) -> Plan:
        raws = _distinct(session, LogEntry.incident_type)
        rows = {
            row.raw_incident_type: row
            for row in session.scalars(select(IncidentTypeCategory))
        }
        redoing = {raw for raw in raws if redo and self._is_redo(rows.get(raw))}
        valued = {
            _folded(raw): row
            for raw, row in rows.items()
            if row.normalized_type is not None and raw not in redoing
        }
        self._names_in_use = sorted(
            {r.normalized_type for r in rows.values() if r.normalized_type}
        )

        settled = 0
        to_send: dict[str, list[str]] = defaultdict(list)
        for raw in raws:
            row = rows.get(raw)
            if raw in redoing:
                to_send[_folded(raw)].append(raw)
            elif _needs_value(row, row.normalized_type if row else None):
                sibling = valued.get(_folded(raw))
                if sibling is None:
                    to_send[_folded(raw)].append(raw)
                else:
                    self._copy(session, raw, sibling)
                    settled += 1
        return Plan(_groups(to_send), settled)

    def _is_redo(self, row: IncidentTypeCategory | None) -> bool:
        return (
            row is not None
            and row.normalized_type is not None
            and row.source == "ai"
            and row.prompt_version != self.version()
        )

    def _copy(self, session: Session, raw: str, sibling: IncidentTypeCategory) -> None:
        self._write(
            session,
            raw,
            normalized_type=sibling.normalized_type,
            source=sibling.source,
            prompt_version=sibling.prompt_version,
            ai_call_id=sibling.ai_call_id,
            needs_review=sibling.needs_review,
        )

    def request(self, groups: Sequence[Group]) -> Request:
        sent = [group.sent for group in groups]
        return Request(
            incident_type_prompt(sent, self._names_in_use),
            IncidentTypeAnswer.model_json_schema(),
            sent,
        )

    def check(self, answer: Any, sent: Sequence[str]) -> Checked[IncidentTypeItem]:
        return check_incident_types(answer, sent, self._names_in_use)

    def store(
        self,
        session: Session,
        group: Group,
        accepted: Accepted[Any],
        ai_call_id: str | None,
    ) -> int:
        item: IncidentTypeItem = accepted.item
        for raw in group.raws:
            self._write(
                session,
                raw,
                normalized_type=item.normalized_type,
                source="ai",
                prompt_version=self.version(),
                ai_call_id=ai_call_id,
                needs_review=accepted.needs_review,
                failed_attempts=0,
            )
        return len(group.raws)

    def fail(self, session: Session, group: Group) -> int:
        for raw in group.raws:
            _charge_attempt(
                session,
                IncidentTypeCategory,
                "raw_incident_type",
                "normalized_type",
                raw,
            )
        return len(group.raws)

    def entries(self, session: Session, raws: Sequence[str]) -> int:
        return _entries_with(session, LogEntry.incident_type, raws)

    def waiting(self, session: Session) -> int:
        rows = {
            row.raw_incident_type: row
            for row in session.scalars(select(IncidentTypeCategory))
        }
        return sum(
            _needs_value(
                rows.get(raw), rows[raw].normalized_type if raw in rows else None
            )
            for raw in _distinct(session, LogEntry.incident_type)
        )

    def _write(self, session: Session, raw: str, **values: Any) -> None:
        _upsert(session, IncidentTypeCategory, "raw_incident_type", raw, values)


# --- locations ---


class Locations:
    name = "location"

    def __init__(self, streets: Sequence[str]) -> None:
        self._streets = list(streets)
        self._crossings: dict[str, str] | None = None
        # Code-placed raw values this run reopened.
        self._reopened: set[str] = set()
        # The session the run was planned with. The job commits after every batch, so
        # each request reads the names the earlier batches stored.
        self._session: Session | None = None

    def can_call(self) -> bool:
        return bool(self._streets)

    def version(self) -> str:
        return location_prompt_version(self._streets)

    def plan(self, session: Session, redo: bool) -> Plan:
        place_codes = _place_codes(session)
        rows = _spellings(session)
        raws = sorted(place_codes)
        redoing = {raw for raw in raws if redo and _is_redo_location(rows.get(raw))}
        self._reopened = {
            raw for raw in raws if _lost_its_code(rows.get(raw), place_codes[raw])
        }
        # A code-placed row is not copied: a new spelling needs its own code.
        valued = {
            canonical_address(raw): row
            for raw, row in rows.items()
            if row.location_id is not None
            and raw not in redoing
            and not _is_code_placed(row)
        }

        settled = 0
        by_key: dict[str, list[str]] = defaultdict(list)
        for raw in raws:
            row = rows.get(raw)
            key = canonical_address(raw)
            if raw in redoing:
                by_key[key].append(raw)
            elif _waits_for_location(row, place_codes[raw]):
                sibling = valued.get(key)
                if sibling is None:
                    by_key[key].append(raw)
                else:
                    self._copy(session, raw, sibling, row)
                    settled += 1

        groups = _groups(by_key)
        result = apply_rules(
            [
                CanonicalLocation(
                    canonical_address(g.sent), _group_place_code(g, place_codes)
                )
                for g in groups
            ],
            self._streets,
            _known_places(
                {raw: row for raw, row in rows.items() if raw not in redoing},
                place_codes,
            ),
        )
        by_canonical = {canonical_address(g.sent): g for g in groups}
        for rule in result.settled:
            group = by_canonical[rule.canonical]
            for raw in group.raws:
                if self._already_current(
                    rows.get(raw), rules_prompt_version(), redoing, raw
                ):
                    continue
                self._write(
                    session,
                    raw,
                    set_by="rule",
                    name=rule.normalized_address,
                    kind=rule.kind,
                    geocode_query=rule.geocode_query,
                    street=rule.street,
                    # A house number on a listed street, or two listed streets, names
                    # no one.
                    names_person=False,
                    name_names_person=False,
                    source="rule",
                    prompt_version=rules_prompt_version(),
                    ai_call_id=None,
                    needs_review=False,
                )
                settled += 1

        to_send: list[Group] = []
        for leftover in result.leftovers:
            group = by_canonical[leftover.canonical]
            raws_to_send = tuple(
                raw
                for raw in group.raws
                if not self._already_current(
                    rows.get(raw), self.version(), redoing, raw
                )
            )
            if raws_to_send:
                to_send.append(Group(raws_to_send))
        self._session = session
        return Plan(to_send, settled)

    @staticmethod
    def _already_current(
        row: LocationSpelling | None, version: str, redoing: set[str], raw: str
    ) -> bool:
        """A redo skips a row that is already on the version it would get."""
        return raw in redoing and row is not None and row.prompt_version == version

    def _copy(
        self,
        session: Session,
        raw: str,
        sibling: LocationSpelling,
        row: LocationSpelling | None,
    ) -> None:
        _upsert(
            session,
            LocationSpelling,
            "raw_address",
            raw,
            {
                "location_id": sibling.location_id,
                # The same canonical text, so what it says about a person holds too.
                "names_person": sibling.names_person
                or (row is not None and row.names_person),
                "source": sibling.source,
                "prompt_version": sibling.prompt_version,
                "ai_call_id": sibling.ai_call_id,
                "needs_review": sibling.needs_review,
            },
        )

    def request(self, groups: Sequence[Group]) -> Request:
        sent = [group.sent for group in groups]
        known = (
            names_in_use(self._session, sent, self._streets)
            if self._session is not None
            else []
        )
        return Request(
            location_prompt(sent, self._streets, known),
            LocationAnswer.model_json_schema(),
            sent,
        )

    def check(self, answer: Any, sent: Sequence[str]) -> Checked[LocationItem]:
        return check_locations(answer, sent, self._streets)

    def store(
        self,
        session: Session,
        group: Group,
        accepted: Accepted[Any],
        ai_call_id: str | None,
    ) -> int:
        item: LocationItem = accepted.item
        street = canonical_address(item.street) if item.street.strip() else None
        for raw in group.raws:
            pinned = _spelling_on_a_kept_pin(session, raw, _stored_name(item))
            if pinned is not None:
                self._keep_named_pin(pinned, item, accepted, ai_call_id)
                continue
            self._write(
                session,
                raw,
                set_by="ai",
                name=item.normalized_address,
                kind=item.kind,
                geocode_query=item.geocode_query or None,
                street=street,
                # A name that names someone came from a text that does.
                names_person=item.names_person or item.name_names_person,
                name_names_person=item.name_names_person,
                source="ai",
                prompt_version=self.version(),
                ai_call_id=ai_call_id,
                needs_review=accepted.needs_review,
                failed_attempts=0,
            )
        return len(group.raws)

    def _keep_named_pin(
        self,
        spelling: LocationSpelling,
        item: LocationItem,
        accepted: Accepted[Any],
        ai_call_id: str | None,
    ) -> None:
        """A hand-placed or researched pin keeps its spellings. The spelling's flag and the
        version still follow the answer, and the different name marks it for a person. The
        answer's other name is not the place's, so it cannot flag the place."""
        assert spelling.location is not None
        spelling.names_person = (
            spelling.names_person or item.names_person or item.name_names_person
        )
        spelling.prompt_version = self.version()
        spelling.ai_call_id = ai_call_id
        spelling.needs_review = True
        spelling.updated_at = utc_now()

    def fail(self, session: Session, group: Group) -> int:
        for raw in group.raws:
            if raw in self._reopened:
                # Off the place its code gave it, so the attempt limit applies.
                _clear_location(session, raw)
            _charge_attempt(
                session, LocationSpelling, "raw_address", "location_id", raw
            )
        return len(group.raws)

    def entries(self, session: Session, raws: Sequence[str]) -> int:
        return _entries_with(session, LogEntry.location, raws)

    def waiting(self, session: Session) -> int:
        rows = _spellings(session)
        return sum(
            _waits_for_location(rows.get(raw), code)
            for raw, code in _place_codes(session).items()
        )

    def _write(
        self,
        session: Session,
        raw: str,
        *,
        set_by: str,
        name: str,
        kind: str,
        geocode_query: str | None,
        street: str | None,
        names_person: bool,
        name_names_person: bool,
        source: str,
        prompt_version: str,
        ai_call_id: str | None,
        needs_review: bool,
        failed_attempts: int | None = None,
    ) -> None:
        """Put the spelling on the location its name joins, unless a human owns it.

        `names_person` is about the raw text and hides its entries. `name_names_person` is
        about the clean name and hides the place. Neither is cleared here. A spelling that
        names a person is marked for review."""
        existing = session.execute(
            select(LocationSpelling.source, LocationSpelling.names_person).where(
                LocationSpelling.raw_address == raw
            )
        ).first()
        if existing is not None:
            if existing.source == "human":
                return
            names_person = names_person or existing.names_person
        if kind == "intersection":
            # Only an intersection is a crossing: "Wright and Sons, Main St" is a place.
            name = self._crossing_text(session, name)
            geocode_query = f"{name}, Lebanon, NH"
        location = join_location(
            session,
            name,
            set_by=set_by,
            names_person=name_names_person,
            kind=kind,
            street=street,
            geocode_query=geocode_query,
        )
        attempts = (
            {} if failed_attempts is None else {"failed_attempts": failed_attempts}
        )
        _upsert(
            session,
            LocationSpelling,
            "raw_address",
            raw,
            {
                "location_id": location.id,
                "source": source,
                "prompt_version": prompt_version,
                "ai_call_id": ai_call_id,
                "names_person": names_person,
                "needs_review": (
                    needs_review or names_person or disagrees(location, kind, street)
                ),
                **attempts,
            },
        )

    def _crossing_text(self, session: Session, normalized: str) -> str:
        """The text a crossing is stored as: its legs in order, in the spelling the
        crossing already has. A person's spelling comes first, then the lowest id, so a new
        spelling lands on the location the rest already share."""
        if self._crossings is None:
            self._crossings = {}
            names = session.scalars(
                select(Location.name)
                .where(Location.kind == "intersection")
                .order_by((Location.names_person_set_by == PERSON).desc(), Location.id)
            )
            for stored in names:
                key = crossing_key(stored)
                if key is not None:
                    self._crossings.setdefault(key, stored)
        ordered = canonical_crossing(normalized)
        key = crossing_key(ordered)
        if key is None:
            return ordered
        return self._crossings.setdefault(key, ordered)


# --- shared helpers ---


def _entries_with(session: Session, column: Any, raws: Sequence[str]) -> int:
    return (
        session.scalar(
            select(func.count()).select_from(LogEntry).where(column.in_(raws))
        )
        or 0
    )


def _distinct(session: Session, column: Any) -> list[str]:
    return sorted(session.scalars(select(column).where(column.is_not(None)).distinct()))


def _spellings(session: Session) -> dict[str, LocationSpelling]:
    rows = session.scalars(
        select(LocationSpelling).execution_options(populate_existing=True)
    )
    return {row.raw_address: row for row in rows}


def _place_codes(session: Session) -> dict[str, str | None]:
    """Every raw location, with the place code all of its entries print, if they do.

    A spelling is stored by its text alone, so a code that only some entries print must not
    decide where the rest of them are."""
    rows = session.execute(
        select(
            LogEntry.location,
            func.count(),
            func.count(LogEntry.place_code),
            func.count(LogEntry.place_code.distinct()),
            func.min(LogEntry.place_code),
        )
        .where(LogEntry.location.is_not(None))
        .group_by(LogEntry.location)
    ).all()
    return {
        location: code if coded == total and codes == 1 else None
        for location, total, coded, codes, code in rows
        if location is not None
    }


def _group_place_code(
    group: Group, place_codes: Mapping[str, str | None]
) -> str | None:
    """The place code every raw value of the group agrees on."""
    codes = {place_codes[raw] for raw in group.raws}
    return codes.pop() if len(codes) == 1 else None


def _known_places(
    rows: Mapping[str, LocationSpelling], place_codes: Mapping[str, str | None]
) -> dict[str, PlaceNormalization]:
    """Place codes whose spelling is on a place, with no review mark."""
    places: dict[str, PlaceNormalization] = {}
    for raw, row in rows.items():
        code = place_codes.get(raw)
        if (
            code
            and row.location is not None
            and row.location.kind == "place"
            and not row.needs_review
        ):
            places[code] = PlaceNormalization(row.location.name, "place")
    return places


# How many place names one location prompt carries.
KNOWN_PLACE_LIMIT = 100
# A pin a person placed or a researcher found. The name it sits on is kept with it.
_PERSON_PLACED = ("manual", "research")


def _stored_name(item: LocationItem) -> str:
    """The name as it would be stored: a crossing has its legs in order."""
    name = item.normalized_address
    return canonical_crossing(name) if item.kind == "intersection" else name


def _spelling_on_a_kept_pin(
    session: Session, raw: str, name: str
) -> LocationSpelling | None:
    """The spelling, when it sits on a person's or a researched pin and the answer names
    another location. Moving it would leave the pin behind."""
    spelling = session.scalar(
        select(LocationSpelling)
        .where(LocationSpelling.raw_address == raw)
        .execution_options(populate_existing=True)
    )
    if spelling is None or spelling.source == "human" or spelling.location is None:
        return None
    location = spelling.location
    if location.geocoded_via not in _PERSON_PLACED:
        return None
    return spelling if location_key(name) != location.key else None


def names_in_use(
    session: Session, raws: Sequence[str], streets: Sequence[str]
) -> list[str]:
    """Place names the AI may reuse for these raw values, most shared first.

    A name is offered when its street appears in a raw value, or its first word is a word
    of one, since many parts of a place are written with no street. Only names the AI
    would give again are offered: the current location version, or a rule row, and never a row marked for review. A person's
    text and a human row's text are never offered."""
    canonical = [canonical_address(raw) for raw in raws]
    padded = [f" {text} " for text in canonical]
    mentioned = {
        street for street in streets if any(f" {street} " in p for p in padded)
    }
    words = {
        w for text in canonical for w in text.split() if len(w) >= 4 and w.isalpha()
    }
    rows = session.execute(
        select(Location.name, Location.street, func.count())
        .join(LocationSpelling, LocationSpelling.location_id == Location.id)
        .where(
            Location.kind == "place",
            Location.names_person.is_(False),
            Location.names_person_set_by != PERSON,
            LocationSpelling.names_person.is_(False),
            LocationSpelling.needs_review.is_(False),
            LocationSpelling.source != "human",
            or_(
                LocationSpelling.prompt_version.like(f"{LOCATION_PROMPT_VERSION}%"),
                (LocationSpelling.source == "rule")
                & (LocationSpelling.prompt_version == rules_prompt_version()),
            ),
        )
        .group_by(Location.name, Location.street)
    ).all()
    shared: dict[str, int] = defaultdict(int)
    for name, street, count in rows:
        first_word = next(iter(canonical_address(name).split()), "")
        if street in mentioned or first_word in words:
            shared[name] += count
    ranked = sorted(shared, key=lambda name: (-shared[name], name))
    return ranked[:KNOWN_PLACE_LIMIT]


def _is_redo_location(row: LocationSpelling | None) -> bool:
    return (
        row is not None and row.location_id is not None and row.source in ("ai", "rule")
    )


def _is_code_placed(row: LocationSpelling) -> bool:
    """On a place because of a place code, the only way a rule puts a text on one. A row
    an AI answer left on a kept pin has the AI's version, so it no longer counts."""
    return (
        row.source == "rule"
        and (row.prompt_version or "").startswith("rules-")
        and row.location is not None
        and row.location.kind == "place"
    )


def _lost_its_code(row: LocationSpelling | None, place_code: str | None) -> bool:
    """Placed by a code that its entries no longer all print."""
    return row is not None and place_code is None and _is_code_placed(row)


def _waits_for_location(row: LocationSpelling | None, place_code: str | None) -> bool:
    if _lost_its_code(row, place_code):
        return True
    return _needs_value(row, row.location_id if row else None)


def _clear_location(session: Session, raw: str) -> None:
    session.execute(
        update(LocationSpelling)
        .where(
            LocationSpelling.raw_address == raw,
            LocationSpelling.source != "human",
        )
        .values(location_id=None, updated_at=utc_now())
    )


def _needs_value(row: Any, value: object | None) -> bool:
    """Waiting: no row yet, or a row with no value that has attempts left."""
    if row is None:
        return True
    return (
        value is None and row.failed_attempts < MAX_ATTEMPTS and row.source != "human"
    )


def _groups(by_key: Mapping[str, Sequence[str]]) -> list[Group]:
    return [Group(tuple(sorted(raws))) for _, raws in sorted(by_key.items())]


def _upsert(
    session: Session, model: Any, key_column: str, raw: str, values: dict[str, Any]
) -> None:
    """Insert, or update unless a human owns the row."""
    now = utc_now()
    statement = insert(model).values(
        **{key_column: raw}, created_at=now, updated_at=now, **values
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=[key_column],
            set_={**values, "updated_at": now},
            where=model.source.is_distinct_from("human"),
        )
    )


def _charge_attempt(
    session: Session, model: Any, key_column: str, value_column: str, raw: str
) -> None:
    """Count a failed attempt, and mark the value for review at the limit.

    A row that already has a value is left alone: a missed redo must not mark a good
    value for review."""
    now = utc_now()
    statement = insert(model).values(
        **{key_column: raw},
        created_at=now,
        updated_at=now,
        failed_attempts=1,
        needs_review=MAX_ATTEMPTS <= 1,
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=[key_column],
            set_={
                "failed_attempts": model.failed_attempts + 1,
                "needs_review": or_(
                    model.needs_review, model.failed_attempts + 1 >= MAX_ATTEMPTS
                ),
                "updated_at": now,
            },
            where=model.source.is_distinct_from("human")
            & getattr(model, value_column).is_(None),
        )
    )
