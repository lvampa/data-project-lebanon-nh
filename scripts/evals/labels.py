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
generic word, a placeholder, or inside a whole public name on the allowlist. The operator
copies the files from tmp/ into `scripts/evals/cases/` and commits them; the diff is the
only look a person takes.
"""

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bootstrap import bootstrap
from locations.osm import Candidate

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
    raise NotImplementedError


def place_match_template_cases() -> list[dict[str, Any]]:
    """Cases from placeholder features: the place among its parking lot and bus stop,
    a part of a site that is not the site, and a list with no right candidate."""
    raise NotImplementedError


def place_match_label(
    pin: tuple[float, float], candidates: Sequence[Candidate]
) -> str | None:
    """The `ref` of the candidate a hand-placed pin points at, or None for no match.

    The right candidate is the only one within 50 m of the pin. When none is within
    150 m the label is no match. Anything else is ambiguous and raises ValueError, and
    the export leaves that location out.
    """
    raise NotImplementedError


def is_public_log_name(name: str, allowlist: Allowlist) -> bool:
    """A pin's log name may go in a case only when it is one whole allowlisted name,
    plus place-part and joining words, with no digits and no person words."""
    raise NotImplementedError


def unknown_words(case: dict[str, Any], allowlist: Allowlist) -> list[str]:
    """Where a location or place-match case holds a word that is not allowed, as
    "<field path>: word <n>", never the word itself.

    Every string in the case is checked, except these fixed or map-made fields:
    a candidate's `ref` and `kind` (OSM ids and tags) and the case's `expected_ref`. An
    item's `kind` must be a `LocationKind`. Any other word is allowed when it is a
    generic word or a placeholder, or falls inside a whole allowlisted name. Digits must
    be a placeholder number, except in a candidate's `housenumber`, which is public map
    data. JSON numbers (coordinates, distances, scores) are not text and are not
    checked. The case `name` must be `template-<n>` or `pin-<n>`.
    """
    raise NotImplementedError


def gate_shortfalls(suite_name: str, cases_dir: Path = CASES_DIR) -> list[str]:
    """What a suite's committed cases lack against GATE_MINIMUMS, such as
    "names_person: 4 of 10". Empty when the suite may be gated, and for a suite with
    no minimums."""
    raise NotImplementedError


def check_cases(cases_dir: Path = CASES_DIR) -> list[str]:
    """Every problem with the committed location and place-match cases, one line each,
    by file and field path. Empty when all are clean.

    Reads `allowlist.json` when it exists, and an empty allowlist otherwise. Incident
    type cases are not word-checked: their raw values are the log's category codes, and
    `export` takes only codes on at least 5 entries, never free text.
    """
    raise NotImplementedError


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
    # The case builder lands in the implementation PR; see docs/specs/ai-evals/tasks.md.
    print("ai-eval-cases is not implemented yet.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
