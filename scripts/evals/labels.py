"""Build the normalization eval cases without labeling by hand.

    uv run ai-eval-cases export     # writes tmp/eval-cases/<suite>/*.json
    uv run ai-eval-cases check      # checks scripts/evals/cases/normalize/; CI runs it too

Labels come from two places, and never from an AI answer:

- Decisions a person already made: `human` spellings and incident types, location flags
  set by a person, and researched or hand-placed pins. Their text is rebuilt by rule from
  an allowlist, and a row whose label might not survive the rebuild is left out.
- Templates: raw values built from placeholder parts, so the label holds by construction.

`export` refuses to write a case that still holds a token it swapped out of a source
row, and `check` refuses a committed case with a token that is not on the allowlist or
a placeholder. The operator copies the files from tmp/ into `scripts/evals/cases/` and
commits them; the diff is the only look a person takes.
"""

import sys
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from locations.osm import Candidate

from scripts.normalize.prompts import LocationKind

CASES_DIR = Path(__file__).parent / "cases" / "normalize"
# Public names a case may hold as they are: the street list, and places a person
# decided are not a person. Written by `export`, committed, read by `check`.
ALLOWLIST_FILE = CASES_DIR / "allowlist.json"
EXPORT_DIR = Path("tmp") / "eval-cases"

# Words that never name anyone: kinds of place, parts of a place, relations, ages and
# sexes as the log writes them, and the joining words. Reviewed like code.
GENERIC_WORDS: frozenset[str] = frozenset(
    {
        "and",
        "at",
        "of",
        "the",
        "residence",
        "house",
        "home",
        "apartment",
        "apt",
        "unit",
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
        "yo",
        "child",
        "f",
        "m",
        "mother",
        "father",
        "son",
        "daughter",
        "parking",
        "bus",
        "stop",
        "building",
    }
)
PLACEHOLDER_SURNAMES = ("Doe", "Roe", "Moe", "Poe", "Loe")
PLACEHOLDER_INITIALS = ("A", "B", "C", "J", "K")
PLACEHOLDER_STREETS = ("Example St", "Sample Ave", "Placeholder Rd", "Test Ln")
PLACEHOLDER_PLACES = ("Example Market", "Sample Clinic", "Placeholder School")
# Every house number in a case is one of these, so a real one cannot pass `check`.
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
    streets: frozenset[str]
    places: frozenset[str]


@dataclass(frozen=True)
class LocationRow:
    """A location decision a person made, as read from the database. Never committed."""

    raw: str
    kind: LocationKind
    normalized: str
    street: str
    names_person: bool
    name_names_person: bool


@dataclass(frozen=True)
class Scrubbed:
    # A label item in the case file's shape: raw, kind, accept, and the two flags.
    item: dict[str, Any]
    # The source tokens swapped out, for the leak check. Never written anywhere.
    replaced: frozenset[str]


def scrub_location(row: LocationRow, allowlist: Allowlist) -> Scrubbed | None:
    """Rebuild a row's raw value and accepted address from allowed parts, by rule.

    House numbers become placeholder numbers. In a row labeled as naming a person, the
    street phrase is kept and every other token that is not a generic word becomes a
    placeholder initial or surname. A row labeled as not naming anyone is kept only
    when every token is a generic word, a number, or part of an allowlisted street or
    place; otherwise it returns None, since a swapped token could change what the
    label means. Swaps are consistent within one case, so a name and its address agree.
    """
    raise NotImplementedError


def location_template_items() -> list[dict[str, Any]]:
    """Label items built from placeholder parts, with labels that hold by construction.

    One family per rule in the location prompt: a house number on a street, an
    intersection, a part of a place, a name or a relation beside a street, a residence
    named for a person, and a business or institution named after a person.
    """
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


def place_match_template_cases() -> list[dict[str, Any]]:
    """Cases from placeholder features: the place among its parking lot and bus stop,
    a part of a site that is not the site, and a list with no right candidate."""
    raise NotImplementedError


def leaks(case_text: str, replaced: Collection[str]) -> list[str]:
    """The swapped-out source tokens that still appear in a case file, folded for case."""
    raise NotImplementedError


def unknown_tokens(case_text: str, allowlist: Allowlist) -> list[str]:
    """Tokens in a case's raw values and labels that are not generic words, placeholders,
    or allowlisted streets and places. Any number not in PLACEHOLDER_NUMBERS counts."""
    raise NotImplementedError


def gate_shortfalls(suite_name: str, cases_dir: Path = CASES_DIR) -> list[str]:
    """What a suite's committed cases lack against GATE_MINIMUMS, such as
    "names_person: 4 of 10". Empty when the suite may be gated."""
    raise NotImplementedError


def check_cases(cases_dir: Path = CASES_DIR) -> list[str]:
    """Every problem with the committed location and place-match cases, one line each:
    an unknown token, by file and field, never by its text. Empty when all are clean.

    Incident type cases are not token-checked: their raw values are the log's category
    codes, and `export` takes only codes used on at least 5 entries, never free text.
    """
    raise NotImplementedError


def main(argv: Sequence[str] | None = None) -> int:
    """`export` reads the database (read-only) and writes to EXPORT_DIR only when the
    leak check and `check_cases` pass. `check` exits 1 on any problem. Neither prints
    a location's text, only counts and file names."""
    raise NotImplementedError


if __name__ == "__main__":
    sys.exit(main())
