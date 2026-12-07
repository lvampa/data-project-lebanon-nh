"""Checks on an export folder before it is uploaded.

Every check fails closed. A failure prints a count and what to look at, never the text
that matched, because the text is the thing that must not go out.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from bootstrap import bootstrap
from postgres import open_session
from postgres.models.ballot import CouncilRosterMember
from postgres.models.location import Location, LocationSpelling
from postgres.models.log_entry import LogEntry
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from scripts.normalize.prompts import (
    MIN_PRIVACY_LOCATION_PROMPT,
    location_prompt_number,
)
from scripts.privacy_holds import is_plain_address, street_set

DEFAULT_DIR = Path("data/export")
THRESHOLD_SOURCES = ("ballot", "sheet")
QUESTION_BODIES = ("city", "school", "state")
OFFICIAL_BODIES = (
    "City Council",
    "School Board",
    "Library Board of Trustees",
    "Ward officers",
)
OFFICIAL_HOW = ("elected", "appointed", "write-in", "vacant")
EXPECTED_FILES = (
    "stats.json",
    "incidents.json",
    "addresses.json",
    "activity.json",
    "staff.json",
    "properties.json",
    "elections.json",
)
# Less than this and the map is mostly empty, which means an upstream job did not finish.
COVERAGE_FLOOR = 0.85
# A shorter string, such as a street name, would match half the export.
MIN_PERSON_TEXT = 8
# Parcel, staff and election records are not police data, and a parcel's address may be the same
# text as a flagged location, so these two files are not scanned.
NOT_POLICE_DATA = ("properties.json", "staff.json", "elections.json")
# The data fields the site uses as a link target, and the only hosts they may point at: the
# city's police log and sample ballots, and the VGSI parcel records.
# `url` is a ballot question's source.
LINK_FIELDS = ("source_url", "detail_url", "url")
LINK_HOSTS = ("www.lebanonnh.gov", "lebanonnh.gov", "gis.vgsi.com")


def check_files(export: Path) -> list[str]:
    """Every expected file is there, and every pin on the map has its place card."""
    problems = [
        f"{name} is missing" for name in EXPECTED_FILES if not (export / name).is_file()
    ]
    if problems:
        return problems
    addresses = json.loads((export / "addresses.json").read_text())
    missing = [
        a["id"]
        for a in addresses
        if not (export / "places" / f"{a['id']}.json").is_file()
    ]
    if missing:
        problems.append(f"{len(missing)} places have no card file")
    return problems


def check_elections(export: Path) -> list[str]:
    """elections.json has the three ward outlines, a population series that lines up, and
    for every election either three ward counts or the reason it has none."""
    data = json.loads((export / "elections.json").read_text())
    problems: list[str] = []
    elections = data.get("elections", [])
    if not elections:
        problems.append("elections.json has no elections")
    bad = sum(1 for election in elections if not _has_counts_or_reason(election))
    if bad:
        problems.append(f"{bad} elections have neither three ward counts nor a reason")
    outlines = data.get("wards", {})
    if sorted(outlines) != ["1", "2", "3"] or any(
        len(ring) < 4 for ring in outlines.values()
    ):
        problems.append("elections.json does not have an outline for each of 3 wards")
    population = data.get("population", {})
    years = population.get("years", [])
    places = population.get("places", [])
    if not years or not places:
        problems.append("elections.json has no population series")
    elif any(len(place["values"]) != len(years) for place in places):
        problems.append("a population series does not match the years")
    problems += _check_questions(elections)
    problems += _check_officials(data.get("officials"))
    return problems


def _check_questions(elections: list[dict[str, Any]]) -> list[str]:
    """AI wording only beside the ballot's own, and a threshold or wording only with a source."""
    questions = [q for e in elections for q in e.get("questions", [])]
    problems: list[str] = []
    no_wording = sum(
        1
        for q in questions
        if (q.get("ai_title") or q.get("ai_summary")) and not q.get("text")
    )
    if no_wording:
        problems.append(f"{no_wording} questions have AI wording but no ballot wording")
    no_source = sum(1 for q in questions if q.get("text") and not q.get("source"))
    if no_source:
        problems.append(f"{no_source} questions have wording but no ballot link")
    unsourced = sum(
        1
        for q in questions
        if q.get("threshold") is not None
        and q.get("threshold_source") not in THRESHOLD_SOURCES
    )
    if unsourced:
        problems.append(f"{unsourced} questions have a threshold with no source")
    bad_body = sum(
        1 for q in questions if q.get("body") not in (None, *QUESTION_BODIES)
    )
    if bad_body:
        problems.append(f"{bad_body} questions have an unknown body")
    return problems


def _check_officials(block: dict[str, Any] | None) -> list[str]:
    if block is None:
        return ["elections.json has no officials block"]
    officials = block.get("officials", [])
    problems: list[str] = []
    if not officials:
        problems.append("the officials block lists nobody")
    unknown = sum(
        1
        for o in officials
        if o.get("body") not in OFFICIAL_BODIES or o.get("how") not in OFFICIAL_HOW
    )
    if unknown:
        problems.append(
            f"{unknown} officials have an unknown body or way of getting the seat"
        )
    nameless = sum(
        1
        for o in officials
        if not o.get("holder") and o.get("how") in ("elected", "appointed")
    )
    if nameless:
        problems.append(f"{nameless} elected or appointed officials have no name")
    return problems


def same_person(a: str, b: str) -> bool:
    """The first letter of the first name and the last name agree: "Doug" and "Douglas"."""

    def key(name: str) -> tuple[str, str] | None:
        words = ["".join(c for c in w if c.isalpha()).lower() for w in name.split()]
        words = [w for w in words if w]
        return (words[0][0], words[-1]) if words else None

    return key(a) is not None and key(a) == key(b)


def check_council_roster(export: Path, session: Session) -> list[str]:
    """The council in the export is the council on the city's page: holder, role, seat and
    term-end month. A difference is fixed in the overrides file, or the page is wrong."""
    block = json.loads((export / "elections.json").read_text()).get("officials")
    if block is None:
        return []
    roster = session.scalars(select(CouncilRosterMember)).all()
    if not roster:
        return ["the council roster is empty: run scripts.scrape.council_roster"]
    council = [
        o for o in block["officials"] if o["body"] == "City Council" and o.get("holder")
    ]
    problems: list[str] = []
    for member in roster:
        official = next(
            (o for o in council if same_person(o["holder"], member.name)), None
        )
        if official is None:
            problems.append(
                f"the council page lists {member.name}, who is not in the officials"
            )
            continue
        role = official.get("role") or "Councilor"
        found = (role.lower(), official["seat"], official.get("term_ends"))
        if found != (member.role.lower(), member.seat, member.term_ends):
            problems.append(
                f"{member.name}: the page says {member.role}, {member.seat}, "
                f"{member.term_ends}; the export says {role}, {official['seat']}, "
                f"{official.get('term_ends')}"
            )
    for official in council:
        if not any(same_person(official["holder"], m.name) for m in roster):
            problems.append(
                f"{official['holder']} is in the officials but not on the council page"
            )
    return problems


def _has_counts_or_reason(election: dict[str, object]) -> bool:
    wards = election.get("wards")
    counted = (
        isinstance(wards, list)
        and len(wards) == 3
        and all(
            isinstance(w, dict) and w.get("checklist", 0) > 0 and "ballots" in w
            for w in wards
        )
    )
    reason = isinstance(election.get("missing"), str) and bool(election["missing"])
    return counted != reason


def check_coverage(export: Path) -> list[str]:
    """The share of in-range entries that sit on a pin is at or above the floor."""
    stats = json.loads((export / "stats.json").read_text())
    total, mapped = stats["total"], stats["mapped_total"]
    if total <= 0:
        return ["stats.json counts no entries"]
    if mapped / total < COVERAGE_FLOOR:
        return [f"coverage is {mapped / total:.1%}, below {COVERAGE_FLOOR:.0%}"]
    return []


def exported_strings(export: Path) -> str:
    """Every string value in the police-data files, lowercase, one per line.

    Parsed, not raw text, so a name written with a JSON escape is still found.
    """
    found: list[str] = []

    def collect(value: object) -> None:
        if isinstance(value, str):
            found.append(value)
        elif isinstance(value, list):
            for item in value:
                collect(item)
        elif isinstance(value, dict):
            for item in value.values():
                collect(item)

    for path in export.rglob("*.json"):
        if path.name not in NOT_POLICE_DATA:
            collect(json.loads(path.read_text()))
    return "\n".join(found).casefold()


def check_person_text(export: Path, session: Session) -> list[str]:
    """No flagged text appears in the export.

    The raw text of a spelling that names a person, or of any spelling of a flagged place,
    must not appear at all. A flagged place's name may appear only when it is a plain
    address or street, or when a person has released its hold.

    A text under 8 characters is not scanned, since a short street name would match half the
    export. That makes this check not fail-closed for short texts.
    """
    streets = street_set(session)
    rows = session.execute(
        select(
            LocationSpelling.raw_address,
            Location.name,
            Location.street,
            Location.privacy_hold,
            Location.privacy_released_at,
            Location.names_person,
        )
        .join(Location, Location.id == LocationSpelling.location_id)
        .where(or_(Location.names_person, LocationSpelling.names_person))
    ).all()

    def scannable(text: str, street: str | None) -> str | None:
        if len(text) >= MIN_PERSON_TEXT and text != street:
            return text.casefold()
        return None

    texts: set[str | None] = set()
    for raw, name, street, hold, released_at, place_flagged in rows:
        texts.add(scannable(raw, street))
        released = hold and released_at is not None
        if (
            place_flagged
            and not released
            and not is_plain_address(name.casefold(), streets)
        ):
            texts.add(scannable(name, street))
    exported = exported_strings(export)
    found = sum(1 for text in texts if text and text in exported)
    return [f"{found} flagged person locations appear in the export"] if found else []


def check_flagged_entries(export: Path, session: Session) -> list[str]:
    """No entry whose location text names a person has a public location.

    Asked of the database, through the view the export reads, and of the files: such an
    entry is on no place card, and has no location in the incidents list.
    """
    flagged = (
        select(LogEntry.case_number)
        .join(LocationSpelling, LocationSpelling.raw_address == LogEntry.location)
        .where(LocationSpelling.names_person)
    )
    located = session.scalar(
        text(
            "SELECT count(*) FROM public_log_entries p"
            " JOIN log_entries le ON le.id = p.id"
            " JOIN location_spellings s ON s.raw_address = le.location"
            " WHERE s.names_person"
            " AND (p.location IS NOT NULL OR p.location_id IS NOT NULL)"
        )
    )
    cases = set(session.scalars(flagged))
    on_cards = {
        call["case_number"]
        for path in (export / "places").glob("*.json")
        for call in json.loads(path.read_text()).get("calls", [])
    }
    incidents = json.loads((export / "incidents.json").read_text())
    in_list = {row["case_number"] for row in incidents if row.get("location")}
    problems = []
    if located:
        problems.append(f"{located} entries that name a person have a public location")
    if shown := len(cases & (on_cards | in_list)):
        problems.append(f"{shown} entries that name a person are shown at a location")
    return problems


def check_links(export: Path) -> list[str]:
    """Every link target in the data is https on a host the site expects."""
    bad = 0

    def walk(value: object, key: str | None = None) -> None:
        nonlocal bad
        if isinstance(value, dict):
            for name, item in value.items():
                walk(item, name)
        elif isinstance(value, list):
            for item in value:
                walk(item, key)
        elif key in LINK_FIELDS and value is not None:
            url = urlparse(value) if isinstance(value, str) else None
            if not url or url.scheme != "https" or url.hostname not in LINK_HOSTS:
                bad += 1

    for path in export.rglob("*.json"):
        walk(json.loads(path.read_text()))
    return [f"{bad} links are not https on an expected host"] if bad else []


def check_prompt_versions(session: Session) -> list[str]:
    """No AI location is on a prompt older than the first one that flags a person.

    Rule spellings store their own version, so only AI ones are counted. A version that cannot be
    read counts as old.
    """
    versions = session.scalars(
        select(LocationSpelling.prompt_version).where(
            LocationSpelling.source == "ai",
            LocationSpelling.location_id.is_not(None),
        )
    ).all()
    numbers = [location_prompt_number(version) for version in versions]
    stale = sum(1 for n in numbers if n is None or n < MIN_PRIVACY_LOCATION_PROMPT)
    return (
        [f"{stale} AI locations are on a prompt without the person flag"]
        if stale
        else []
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check-export", description=__doc__)
    parser.add_argument("export", nargs="?", type=Path, default=DEFAULT_DIR)
    args = parser.parse_args(argv)
    bootstrap("check_export")

    problems = check_files(args.export)
    if not problems:
        problems += check_coverage(args.export)
        problems += check_elections(args.export)
        problems += check_links(args.export)
        with open_session() as session:
            problems += check_council_roster(args.export, session)
            problems += check_prompt_versions(session)
            problems += check_person_text(args.export, session)
            problems += check_flagged_entries(args.export, session)
    for problem in problems:
        print(f"check-export: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"✓ {args.export} passed every check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
