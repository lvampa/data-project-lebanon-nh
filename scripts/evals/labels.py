"""Build the normalization eval cases without labeling by hand.

    uv run ai-eval-cases export     # writes tmp/eval-cases/<suite>/*.json
    uv run ai-eval-cases check      # checks scripts/evals/cases/normalize/; CI runs it too

No AI answer ever becomes a label, and no case is labeled by hand:

- Incident types: `human` rows, for codes on at least 5 log entries.
- Locations: templates only, built from placeholder parts, so each label holds by
  construction. No real location text is used in this version.
- Place matches: templates, and researched or hand-placed pins on locations that name
  no one, whose log name is a public map name.

`check` refuses a committed location or place-match case with any word that is not a
generic word, a placeholder, or inside a whole public name on the allowlist, and an
incident type with a digit or a person word. The operator
copies the files from tmp/ into `scripts/evals/cases/` and commits them; the diff is the
only look a person takes.
"""

import argparse
import json
import re
import sys
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass
from itertools import batched, combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, get_args

from bootstrap import bootstrap
from locations.canonical import canonical_address
from locations.osm import Candidate, Snapshot, meters_between, place_candidates
from postgres import open_session
from postgres.models.incident_type_category import IncidentTypeCategory
from postgres.models.location import Location, LocationSpelling
from postgres.models.log_entry import LogEntry
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from scripts.normalize.job import BATCH_SIZE
from scripts.normalize.osm_snapshot import DEFAULT_DIR as SNAPSHOT_DIR
from scripts.normalize.prompts import LocationKind

CASES_DIR = Path(__file__).parent / "cases" / "normalize"
# Whole public names a case may hold: OpenStreetMap feature names and streets from the
# snapshot the place-match cases were built from. Written by `export`, committed, read by
# `check`. Public map data, never text from the police log.
ALLOWLIST_FILE = CASES_DIR / "allowlist.json"
EXPORT_DIR = Path("tmp") / "eval-cases"

# Parts and sides of a place. A pin's log name may hold these beside a public name.
PLACE_PART_WORDS: frozenset[str] = frozenset(
    {
        "lot",
        "aisle",
        "level",
        "floor",
        "room",
        "rear",
        "front",
        "behind",
        "entrance",
        "lobby",
        "parking",
        "bus",
        "stop",
        "building",
        "unit",
    }
)
# Words the log uses about a person. Templates use them; a pin's log name never may.
PERSON_WORDS: frozenset[str] = frozenset(
    {
        "residence",
        "house",
        "home",
        "apartment",
        "apt",
        "yo",
        "child",
        "f",
        "m",
        "mother",
        "father",
        "son",
        "daughter",
        "male",
        "female",
        "man",
        "woman",
        "boy",
        "girl",
        "juvenile",
        "juv",
        "teen",
        "elderly",
    }
)
STREET_SUFFIXES: frozenset[str] = frozenset(
    {"st", "ave", "rd", "ln", "dr", "hwy", "route", "way", "ct", "pl", "ter", "cir"}
)
JOINING_WORDS: frozenset[str] = frozenset({"and", "at", "of", "the", "near"})
GENERIC_WORDS = PLACE_PART_WORDS | PERSON_WORDS | STREET_SUFFIXES | JOINING_WORDS

PLACEHOLDER_SURNAMES = ("Doe", "Roe", "Moe", "Poe", "Loe")
PLACEHOLDER_INITIALS = ("A", "B", "C", "J", "K")
PLACEHOLDER_STREETS = ("Example St", "Sample Ave", "Placeholder Rd", "Test Ln")
PLACEHOLDER_PLACES = ("Example Market", "Sample Clinic", "Placeholder School")
# Businesses and institutions named after a person: places, not people.
PLACEHOLDER_NAMED_PLACES = (
    "Doe Memorial Library",
    "Roe Community Building",
    "Moe Elementary School",
    "Poe Ford",
    "Loe Hardware",
    "Doe Family Clinic",
)
# A placeholder place as a log may shorten or misspell it, by the place it means.
PLACEHOLDER_VARIANTS = {
    "Example Market": "Exmple Mkt",
    "Sample Clinic": "Sample Clnc",
    "Placeholder School": "Placeholder Schl",
}
# Whole phrases a case may hold with an empty allowlist.
_PLACEHOLDER_PHRASES = (
    *PLACEHOLDER_STREETS,
    *PLACEHOLDER_PLACES,
    *PLACEHOLDER_NAMED_PLACES,
    *PLACEHOLDER_VARIANTS.values(),
)
_PLACEHOLDER_WORDS = frozenset(
    word.casefold() for word in (*PLACEHOLDER_SURNAMES, *PLACEHOLDER_INITIALS)
)
# Every number in a case's text is one of these, except a candidate's OSM housenumber.
PLACEHOLDER_NUMBERS = ("1", "2", "3", "10", "12", "99", "100")

# How many labeled items a suite needs before it may be gated.
GATE_MINIMUMS: dict[str, dict[str, int]] = {
    "normalize-incident-type": {"items": 30, "from_people": 30},
    "normalize-location": {
        "items": 40,
        "names_person": 10,
        "name_names_person": 5,
        "place_named_after_person": 5,
    },
    "normalize-place-match": {"items": 20, "no_match": 5},
}


# The suites' folders under the cases directory.
_SUITE_FOLDERS = {
    "normalize-incident-type": "incident_type",
    "normalize-location": "location",
    "normalize-place-match": "place_match",
}
_WORD_CHECKED_FOLDERS = ("location", "place_match")
_CASE_FIELDS = frozenset(
    {
        "name",
        "streets",
        "known_places",
        "items",
        "raw",
        "kind",
        "accept",
        "address",
        "names_person",
        "name_names_person",
        "log_name",
        "street",
        "candidates",
        "ref",
        "housenumber",
        "building",
        "lat",
        "lng",
        "meters_from_street",
        "score",
        "expected_ref",
    }
)
_PIN_SOURCES = ("research", "manual")
# The location kinds the geocode job asks the AI to match, as in `osm_locate`.
_MATCHED_KINDS = ("address", "place")
_MIN_ENTRIES_PER_CODE = 5
# A pin points at a candidate this close, and at none when all are farther than the second.
_PIN_ON_M = 50
_PIN_OFF_M = 150


@dataclass(frozen=True)
class Allowlist:
    # Whole names, matched only as a whole phrase at word boundaries, folded for case.
    names: frozenset[str]


def location_template_items() -> list[dict[str, Any]]:
    """Label items built from placeholder parts, with labels that hold by construction.

    One family per rule in the location prompt: a house number on a street, an
    intersection, a part of a place, a name or a relation beside a street (names a
    person in the raw text only), a residence named for a person (the clean name names
    a person too), and a business or institution named after a person (a place).
    """
    return [
        *_address_items(),
        *_intersection_items(),
        *_part_of_a_place_items(),
        *_person_beside_a_street_items(),
        *_residence_items(),
        *_named_place_items(),
    ]


def _accepted(
    address: str, kind: LocationKind, *, name_names_person: bool = False
) -> dict[str, Any]:
    return {
        "address": address,
        "kind": kind,
        "name_names_person": name_names_person,
    }


def _item(
    raw: str, accept: list[dict[str, Any]], *, names_person: bool = False
) -> dict[str, Any]:
    return {"raw": raw.upper(), "accept": accept, "names_person": names_person}


def _address_items() -> list[dict[str, Any]]:
    addresses = [
        f"{number} {street}"
        for number, street in zip(
            (*PLACEHOLDER_NUMBERS, "12"), PLACEHOLDER_STREETS * 2, strict=True
        )
    ]
    return [_item(a, [_accepted(a, "address")]) for a in addresses]


def _intersection_items() -> list[dict[str, Any]]:
    items = []
    for number, (a, b) in enumerate(combinations(PLACEHOLDER_STREETS, 2)):
        joiner = "/" if number % 2 else " and "
        accept = [
            _accepted(f"{a} and {b}", "intersection"),
            _accepted(f"{b} and {a}", "intersection"),
        ]
        items.append(_item(f"{a}{joiner}{b}", accept))
    return items


def _part_of_a_place_items() -> list[dict[str, Any]]:
    parts = (
        "Aisle 3",
        "Rear Lot",
        "Lobby",
        "Front Entrance",
        "Level 2",
        "Parking Lot",
        "Room 10",
        "Behind Building",
    )
    return [
        _item(f"{place}, {part}", [_accepted(place, "place")])
        for part, place in zip(parts, PLACEHOLDER_PLACES * 3, strict=False)
    ]


def _person_beside_a_street_items() -> list[dict[str, Any]]:
    people = (
        ("J Doe - ", "12 Example St"),
        ("A Roe, ", "10 Sample Ave"),
        ("B Moe at ", "3 Placeholder Rd"),
        ("C Poe - ", "99 Test Ln"),
        ("K Loe, ", "100 Example St"),
        ("F and 2 Yo Child, ", "1 Sample Ave"),
        ("M and Son J Doe, ", "2 Placeholder Rd"),
        ("Mother of A Roe, ", "12 Test Ln"),
        ("Father of B Moe - ", "10 Example St"),
        ("Daughter of C Poe, ", "3 Sample Ave"),
        ("99 Yo M K Loe, ", "1 Placeholder Rd"),
        ("J Roe and Child - ", "100 Test Ln"),
    )
    return [
        _item(
            f"{person}{address}",
            [_accepted(address, "address")],
            names_person=True,
        )
        for person, address in people
    ]


def _residence_items() -> list[dict[str, Any]]:
    homes = (
        ("J Doe Residence", "Placeholder Rd"),
        ("A Roe Residence", "Example St"),
        ("B Moe House", "Sample Ave"),
        ("C Poe Home", "Test Ln"),
        ("K Loe Apartment", "Example St"),
        ("J Roe Residence", "Sample Ave"),
    )
    # The clean name may keep the residence or be cut to the street. Both are right.
    return [
        _item(
            f"{home}, {street}",
            [
                _accepted(home, "place", name_names_person=True),
                _accepted(f"{home}, {street}", "place", name_names_person=True),
                _accepted(street, "address"),
            ],
            names_person=True,
        )
        for home, street in homes
    ]


def _named_place_items() -> list[dict[str, Any]]:
    return [
        _item(place, [_accepted(place, "place")]) for place in PLACEHOLDER_NAMED_PLACES
    ]


def place_match_template_cases() -> list[dict[str, Any]]:
    """Cases from placeholder features: the place among its parking lot and bus stop,
    a part of a site that is not the site, and a list with no right candidate."""
    cases: list[dict[str, Any]] = []
    for place, variant in PLACEHOLDER_VARIANTS.items():
        itself = (place, "amenity=yes", True)
        parking = (f"{place} Parking", "amenity=parking", False)
        bus_stop = (f"{place} Bus Stop", "highway=bus_stop", False)
        first = (f"{place} Building 1", "building=yes", True)
        second = (f"{place} Building 2", "building=yes", True)
        # (log name, features, the position of the right one or None)
        for log_name, features, right in (
            (place, [parking, itself, bus_stop], 1),
            (place, [parking, bus_stop], None),
            (f"{place} Building 2", [first, second], 1),
            (f"{place} Building 3", [first, second], None),
            (variant, [itself, parking], 0),
        ):
            cases.append(_template_case(len(cases) + 1, log_name, features, right))
    return cases


def _template_case(
    number: int,
    log_name: str,
    features: list[tuple[str, str, bool]],
    right: int | None,
) -> dict[str, Any]:
    candidates = [
        {
            "ref": f"node/{position}",
            "name": name,
            "housenumber": None,
            "street": "Sample Ave",
            "kind": kind,
            "building": building,
            "lat": 43.0,
            "lng": -72.0,
            "meters_from_street": 10 * position,
            "score": 1.0,
        }
        for position, (name, kind, building) in enumerate(features, start=1)
    ]
    return {
        "name": f"template-{number}",
        "log_name": log_name,
        "street": "Sample Ave",
        "candidates": candidates,
        "expected_ref": None if right is None else candidates[right]["ref"],
    }


def place_match_label(
    pin: tuple[float, float], candidates: Sequence[Candidate]
) -> str | None:
    """The `ref` of the candidate a hand-placed pin points at, or None for no match.

    The right candidate is the only one within 50 m of the pin. When none is within
    150 m the label is no match. Anything else is ambiguous and raises ValueError, and
    the export leaves that location out.
    """
    distances = {
        c.feature.ref: meters_between(*pin, c.feature.lat, c.feature.lng)
        for c in candidates
    }
    on_the_pin = [ref for ref, meters in distances.items() if meters <= _PIN_ON_M]
    if len(on_the_pin) == 1:
        return on_the_pin[0]
    if all(meters > _PIN_OFF_M for meters in distances.values()):
        return None
    raise ValueError("the pin does not clearly point at one candidate, or at none")


# --- the word check ---


def is_public_log_name(name: str, allowlist: Allowlist) -> bool:
    """A pin's log name may go in a case only when it is one whole allowlisted name,
    plus place-part and joining words, with no digits and no person words."""
    return _public_name_in(name, allowlist) is not None


def _public_name_in(log_name: str, allowlist: Allowlist) -> str | None:
    """The allowlisted name a public log name is built on, or None."""
    words = _words(log_name)
    if any(map(_may_describe_a_person, words)):
        return None
    extra = PLACE_PART_WORDS | JOINING_WORDS
    for name in sorted(allowlist.names):
        for span in _occurrences(_words(name), words):
            if all(word in extra for i, word in enumerate(words) if i not in span):
                return name
    return None


def _may_describe_a_person(word: str) -> bool:
    """A digit can be an age or a house number."""
    return word in PERSON_WORDS or _has_digit(word)


def incident_type_problems(raw: str) -> list[int]:
    """The positions of the words that keep a raw incident type out of a case.

    A call type can be typed by hand and say who it is about, so one with a digit or a
    person word is refused. The codes are not on any list of public words, so the rest
    of the word check does not fit them.
    """
    return [
        position
        for position, word in enumerate(_words(raw), start=1)
        if _may_describe_a_person(word)
    ]


def _words(text: str) -> list[str]:
    """Runs of letters or digits, folded for case."""
    return re.findall(r"[^\W_]+", text.casefold())


def _has_digit(word: str) -> bool:
    return any(character.isdigit() for character in word)


def _occurrences(phrase: list[str], words: list[str]) -> list[range]:
    """Where the whole phrase sits in the words."""
    if not phrase:
        return []
    return [
        range(start, start + len(phrase))
        for start in range(len(words) - len(phrase) + 1)
        if words[start : start + len(phrase)] == phrase
    ]


def unknown_words(case: dict[str, Any], allowlist: Allowlist) -> list[str]:
    """Where a location or place-match case holds a word that is not allowed, as
    "<field path>: word <n>", never the word itself.

    Every string in the case is checked, except these fixed or map-made fields:
    a candidate's `ref` and `kind` (OSM ids and tags) and the case's `expected_ref`. An
    accepted name's `kind` must be a `LocationKind`. Any other word is allowed when it is a
    generic word or a placeholder, or falls inside a whole allowlisted name. Digits must
    be a placeholder number, except in a candidate's `housenumber`, which is public map
    data. JSON numbers (coordinates, distances, scores) are not text and are not
    checked. The case `name` must be `template-<n>` or `pin-<n>`. A field the case
    shapes do not have is refused, since its name could hold anything.
    """
    phrases = [_words(name) for name in (*_PLACEHOLDER_PHRASES, *allowlist.names)]
    return list(_problems(case, (), phrases))


def _problems(
    value: object, path: tuple[str | int, ...], phrases: list[list[str]]
) -> Iterator[str]:
    if isinstance(value, dict):
        for key, child in value.items():
            if key in _CASE_FIELDS:
                yield from _problems(child, (*path, key), phrases)
            else:
                yield f"{_field_path(path) or 'case'}: unknown field"
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _problems(child, (*path, index), phrases)
    elif isinstance(value, str):
        yield from _string_problems(value, path, phrases)


def _string_problems(
    value: str, path: tuple[str | int, ...], phrases: list[list[str]]
) -> Iterator[str]:
    where = _field_path(path)
    match path:
        case ("expected_ref",) | ("candidates", _, "ref" | "kind"):
            return
        case ("name",):
            if not re.fullmatch(r"(template|pin)-\d+", value):
                yield f"{where}: not template-<n> or pin-<n>"
            return
        case ("items", _, "accept", _, "kind"):
            if value not in get_args(LocationKind):
                yield f"{where}: not a location kind"
            return
    is_house_number = path[-1] == "housenumber" and path[0] == "candidates"
    words = _words(value)
    named = {
        i for phrase in phrases for span in _occurrences(phrase, words) for i in span
    }
    for index, word in enumerate(words):
        if _has_digit(word):
            allowed = is_house_number or word in PLACEHOLDER_NUMBERS
        else:
            allowed = (
                index in named or word in GENERIC_WORDS or word in _PLACEHOLDER_WORDS
            )
        if not allowed:
            yield f"{where}: word {index + 1}"


def _field_path(path: tuple[str | int, ...]) -> str:
    dotted = "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in path)
    return dotted.removeprefix(".")


def gate_shortfalls(suite_name: str, cases_dir: Path = CASES_DIR) -> list[str]:
    """What a suite's committed cases lack against GATE_MINIMUMS, such as
    "names_person: 4 of 10". Empty when the suite may be gated, and for a suite with
    no minimums."""
    if suite_name not in GATE_MINIMUMS:
        return []
    folder = cases_dir / _SUITE_FOLDERS[suite_name]
    cases = [json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))]
    counts = _gate_counts(suite_name, cases)
    return [
        f"{measure}: {counts[measure]} of {minimum}"
        for measure, minimum in GATE_MINIMUMS[suite_name].items()
        if counts[measure] < minimum
    ]


def _gate_counts(suite_name: str, cases: list[dict[str, Any]]) -> dict[str, int]:
    if suite_name == "normalize-place-match":
        return {
            "items": len(cases),
            "no_match": sum(case["expected_ref"] is None for case in cases),
        }
    items = [item for case in cases for item in case["items"]]
    if suite_name == "normalize-incident-type":
        # `export` names the cases it takes from a person's decisions `human-<n>`.
        decided = [c for c in cases if c["name"].startswith("human-")]
        return {
            "items": len(items),
            "from_people": sum(len(case["items"]) for case in decided),
        }
    return {
        "items": len(items),
        "names_person": sum(item["names_person"] for item in items),
        "name_names_person": sum(
            any(name["name_names_person"] for name in item["accept"]) for item in items
        ),
        "place_named_after_person": sum(map(_is_place_named_after_a_person, items)),
    }


def _is_place_named_after_a_person(item: dict[str, Any]) -> bool:
    surnames = {surname.casefold() for surname in PLACEHOLDER_SURNAMES}
    return (
        not item["names_person"]
        and any(name["kind"] == "place" for name in item["accept"])
        and bool(surnames & set(_words(item["raw"])))
    )


def check_cases(cases_dir: Path = CASES_DIR) -> list[str]:
    """Every problem with the committed cases, one line each, by file and field path.
    Empty when all are clean.

    Location and place-match cases get the word check, with `allowlist.json` when it
    exists and an empty allowlist otherwise. Incident type raw values get
    `incident_type_problems`.
    """
    allowlist_file = cases_dir / ALLOWLIST_FILE.name
    names = json.loads(allowlist_file.read_text()) if allowlist_file.exists() else []
    allowlist = Allowlist(names=frozenset(names))
    problems = [
        f"{folder}/{path.name}: {problem}"
        for folder in _WORD_CHECKED_FOLDERS
        for path in sorted((cases_dir / folder).glob("*.json"))
        for problem in unknown_words(json.loads(path.read_text()), allowlist)
    ]
    for path in sorted((cases_dir / "incident_type").glob("*.json")):
        items = json.loads(path.read_text())["items"]
        problems += [
            f"incident_type/{path.name}: items[{index}].raw: word {position}"
            for index, item in enumerate(items)
            for position in incident_type_problems(item["raw"])
        ]
    return problems


# --- export ---


def incident_type_cases(session: Session) -> tuple[list[dict[str, Any]], int]:
    """The names a person decided, for codes on enough entries to be no one's own text,
    and the number left out because the code may describe a person."""
    common_codes = (
        select(LogEntry.incident_type)
        .group_by(LogEntry.incident_type)
        .having(func.count() >= _MIN_ENTRIES_PER_CODE)
    )
    decided = session.execute(
        select(
            IncidentTypeCategory.raw_incident_type,
            IncidentTypeCategory.normalized_type,
        )
        .where(
            IncidentTypeCategory.source == "human",
            IncidentTypeCategory.normalized_type.is_not(None),
            IncidentTypeCategory.raw_incident_type.in_(common_codes),
        )
        .order_by(IncidentTypeCategory.raw_incident_type)
    ).all()
    kept = [(raw, name) for raw, name in decided if not incident_type_problems(raw)]
    # Only the kept rows' names: a left out code's name could say what the code said.
    names_in_use = sorted({name for _, name in kept if name})
    items = [{"raw": raw, "accept": [name]} for raw, name in kept]
    cases = [
        {"name": f"human-{number}", "names_in_use": names_in_use, "items": list(batch)}
        for number, batch in enumerate(batched(items, BATCH_SIZE), start=1)
    ]
    return cases, len(decided) - len(kept)


@dataclass(frozen=True)
class PinCases:
    cases: list[dict[str, Any]]
    # The public map names the cases hold.
    names: frozenset[str]
    left_out: int


def pin_cases(session: Session, snapshot: Snapshot) -> PinCases:
    """A case per researched or hand-placed pin on a location that names no one."""
    named_by_a_spelling = select(LocationSpelling.location_id).where(
        LocationSpelling.names_person.is_(True),
        LocationSpelling.location_id.is_not(None),
    )
    pins = session.scalars(
        select(Location)
        .where(
            Location.geocoded_via.in_(_PIN_SOURCES),
            Location.names_person.is_(False),
            Location.privacy_hold.is_(False),
            Location.id.not_in(named_by_a_spelling),
            Location.kind.in_(_MATCHED_KINDS),
            Location.street.is_not(None),
            Location.lat.is_not(None),
            Location.lng.is_not(None),
        )
        .order_by(Location.id)
    ).all()
    map_names = Allowlist(frozenset(f.name for f in snapshot.features if f.name))
    cases: list[dict[str, Any]] = []
    names: set[str] = set()
    for location in pins:
        built = _pin_case(location, snapshot, map_names, len(cases) + 1)
        if built is not None:
            case, used = built
            cases.append(case)
            names |= used
    return PinCases(cases, frozenset(names), left_out=len(pins) - len(cases))


def _pin_case(
    location: Location, snapshot: Snapshot, map_names: Allowlist, number: int
) -> tuple[dict[str, Any], set[str]] | None:
    """The case and the map names it holds, or None when the pin cannot be used."""
    assert location.street and location.lat is not None and location.lng is not None
    # "Example Market, 10 Sample Ave" is matched by "Example Market", as in `osm_locate`.
    log_name = location.name.rpartition(", ")[0]
    public_name = _public_name_in(log_name, map_names)
    # The street is written as the map spells it, so no database text is copied for it.
    street = next(
        (
            canonical_address(road.name)
            for road in snapshot.roads_named(location.street)
            if canonical_address(road.name) == canonical_address(location.street)
        ),
        None,
    )
    if public_name is None or street is None:
        return None
    candidates = place_candidates(snapshot, log_name, street)
    if not candidates:
        return None
    try:
        expected_ref = place_match_label((location.lat, location.lng), candidates)
    except ValueError:
        return None
    case = {
        "name": f"pin-{number}",
        "log_name": log_name,
        "street": street,
        "candidates": [
            asdict(c.feature)
            | {"meters_from_street": c.meters_from_street, "score": c.score}
            for c in candidates
        ],
        "expected_ref": expected_ref,
    }
    features = [c.feature for c in candidates]
    used = {public_name, street}
    used |= {f.name for f in features if f.name}
    used |= {f.street for f in features if f.street}
    if unknown_words(case, Allowlist(frozenset(used))):
        return None
    return case, used


def _location_cases() -> list[dict[str, Any]]:
    return [
        {
            "name": f"template-{number}",
            "streets": list(PLACEHOLDER_STREETS),
            "known_places": list(PLACEHOLDER_PLACES),
            "items": list(batch),
        }
        for number, batch in enumerate(
            batched(location_template_items(), BATCH_SIZE), start=1
        )
    ]


def _write_cases(
    directory: Path, cases: dict[str, list[dict[str, Any]]], names: frozenset[str]
) -> None:
    for folder, folder_cases in cases.items():
        (directory / folder).mkdir(parents=True, exist_ok=True)
        # A file from an earlier export would otherwise be copied into the repo again.
        for old in (directory / folder).glob("*.json"):
            old.unlink()
        for case in folder_cases:
            path = directory / folder / f"{case['name']}.json"
            path.write_text(json.dumps(case, indent=2) + "\n")
    allowlist = json.dumps(sorted(names), indent=2) + "\n"
    (directory / ALLOWLIST_FILE.name).write_text(allowlist)


def _export() -> int:
    try:
        snapshot = Snapshot.load_newest(SNAPSHOT_DIR)
    except FileNotFoundError as exc:
        print(f"Cannot export: {exc}", file=sys.stderr)
        return 1
    with open_session() as session:
        incident_types, codes_left_out = incident_type_cases(session)
        pins = pin_cases(session, snapshot)
    cases = {
        "incident_type": incident_types,
        "location": _location_cases(),
        "place_match": [*place_match_template_cases(), *pins.cases],
    }
    with TemporaryDirectory() as staging:
        _write_cases(Path(staging), cases, pins.names)
        problems = check_cases(Path(staging))
    if problems:
        print("\n".join(problems), file=sys.stderr)
        print("Nothing written: the cases fail the word check.", file=sys.stderr)
        return 1
    _write_cases(EXPORT_DIR, cases, pins.names)
    for folder, folder_cases in cases.items():
        print(f"{EXPORT_DIR / folder}: {len(folder_cases)} cases")
    print(f"{len(pins.cases)} pins used, {pins.left_out} left out.")
    print(f"{codes_left_out} incident types left out.")
    print(
        f"Copy the files over {CASES_DIR.relative_to(Path(__file__).parents[2])}, "
        "delete each placeholder.json, and read the diff before you commit."
    )
    return 0


def _check() -> int:
    problems = check_cases(CASES_DIR)
    if problems:
        print("\n".join(problems))
        return 1
    print("The committed cases pass the word check.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """`export` reads the database read-only, in one session:

    - `human` incident type rows whose raw value is on at least 5 entries, with the
      human names as `names_in_use`;
    - `research` and `manual` pins whose location has `names_person` false and every
      spelling of it `names_person` false. The log name is the part production sends,
      taken as `osm_locate` does (the text before the last ", "), and must pass
      `is_public_log_name`; the candidates are the snapshot's for that name and street;
    - the templates.

    It writes cases named by index and the allowlist to EXPORT_DIR only when
    `check_cases` passes on what it wrote, and leaves out a row that fails rather than
    stopping. `check` exits 1 on any problem. Neither prints a location's text, only
    counts and file names.
    """
    bootstrap("ai-eval-cases")
    parser = argparse.ArgumentParser(
        prog="ai-eval-cases",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("command", choices=("export", "check"))
    commands = {"export": _export, "check": _check}
    return commands[parser.parse_args(argv).command]()


if __name__ == "__main__":
    sys.exit(main())
