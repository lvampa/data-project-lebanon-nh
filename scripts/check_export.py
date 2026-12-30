"""Checks on an export folder before it is uploaded.

Every check fails closed. A failure prints a count and what to look at, never the text
that matched, because the text is the thing that must not go out.
"""

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from bootstrap import bootstrap
from postgres import open_session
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
OFFICIAL_HOW = ("elected", "write-in")
PRICE_SERIES = ("lebanon_area", "nh", "vt", "me", "us")
EXPECTED_FILES = (
    "stats.json",
    "addresses.json",
    "activity.json",
    "staff.json",
    "properties/index.json",
    "properties/summary.json",
    "properties/owners.json",
    "properties/zones.json",
    "elections.json",
    "meetings.json",
)
EXPECTED_FOLDERS = ("places", "properties")
OWNER_KINDS = ("government", "company", "institution")
# A parcel's mailing block holds whether the mail goes to Lebanon and the state, as two capitals.
STATE_CODE = re.compile(r"[A-Z]{2}")
# Less than this and the map is mostly empty, which means an upstream job did not finish.
COVERAGE_FLOOR = 0.85
# A shorter string, such as a street name, would match half the export.
MIN_PERSON_TEXT = 8
# Parcel, staff and election records are not police data, and a parcel's address may be the same
# text as a flagged location, so these files, and every file under properties/, are not scanned.
NOT_POLICE_FOLDERS = ("properties",)
NOT_POLICE_DATA = (
    "staff.json",
    "elections.json",
    "meetings.json",
)
# The data fields the site uses as a link target, and the only hosts they may point at: the
# city's police log and sample ballots, the VGSI parcel records, and the Govinity portal.
# `url` is a ballot question's source, and a board mention's. `record_url` is a parcel's page
# on the assessor's site.
LINK_FIELDS = (
    "source_url",
    "detail_url",
    "url",
    "record_url",
    "ordinance_url",
    "state_record_url",
)
LINK_HOSTS = (
    "www.lebanonnh.gov",
    "lebanonnh.gov",
    "gis.vgsi.com",
    "public.govinity.com",
)


def check_files(export: Path) -> list[str]:
    """Every expected file is there, and every pin on the map has its place card."""
    problems = [
        f"{name} is missing" for name in EXPECTED_FILES if not (export / name).is_file()
    ]
    expected_top_level = {name for name in EXPECTED_FILES if "/" not in name}
    problems += [
        f"{path.name} is not an expected file"
        for path in sorted(export.glob("*"))
        if path.is_file() and path.name not in expected_top_level
    ]
    problems += [
        f"{path.name} is not an expected folder"
        for path in sorted(export.glob("*"))
        if path.is_dir()
        and path.name not in EXPECTED_FOLDERS
        # `aws s3 sync` uploads no empty folder.
        and any(child.is_file() for child in path.rglob("*"))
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
    no_wording = sum(1 for q in questions if q.get("ai_summary") and not q.get("text"))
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
        return []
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
        1 for o in officials if not o.get("holder") and o.get("how") == "elected"
    )
    if nameless:
        problems.append(f"{nameless} elected officials have no name")
    return problems


# A key in meetings.json named like one of these could carry a resident's words.
MEETING_PRIVATE_KEYS = ("text", "pages", "file_name", "transcript", "applicant")
# A yes or no about a meeting, which carries no words.
MEETING_FLAG_KEYS = ("has_transcript",)


def _is_mailing(mailing: object) -> bool:
    if not isinstance(mailing, dict) or set(mailing) != {"in_town", "state"}:
        return False
    state = mailing["state"]
    return isinstance(mailing["in_town"], bool) and (
        state is None
        or (isinstance(state, str) and STATE_CODE.fullmatch(state) is not None)
    )


def check_owners(export: Path) -> list[str]:
    """Only owners with a kind are listed, so no private person is. Only counts are
    reported."""
    path = export / "properties" / "owners.json"
    if not path.is_file():
        return []
    owners = json.loads(path.read_text())
    if not isinstance(owners, list):
        return ["properties/owners.json is not a list"]
    unkinded = sum(
        1
        for owner in owners
        if not isinstance(owner, dict) or owner.get("kind") not in OWNER_KINDS
    )
    if unkinded:
        return [f"{unkinded} owners in properties/owners.json have no kind"]
    return []


def check_properties(export: Path) -> list[str]:
    """The index lists parcels, each has its file, and no parcel carries more of a mailing
    address than whether it is in town and its state. Only counts are reported."""
    problems = check_owners(export)
    index_path = export / "properties" / "index.json"
    if not index_path.is_file():
        return problems
    index = json.loads(index_path.read_text())
    if not index:
        return [*problems, "properties/index.json has no parcels"]
    missing = bad_mailing = 0
    for row in index:
        parcel_path = export / "properties" / f"{row['mblu'].replace('/', '-')}.json"
        if not parcel_path.is_file():
            missing += 1
            continue
        mailing = json.loads(parcel_path.read_text()).get("mailing")
        if mailing is not None and not _is_mailing(mailing):
            bad_mailing += 1
    if missing:
        problems.append(f"{missing} parcels in the index have no file")
    if bad_mailing:
        problems.append(
            f"{bad_mailing} parcels have more than an in-town flag and state mailing"
        )
    return problems


def check_price_index(export: Path) -> list[str]:
    """The properties summary has every price index series and the last sale's date."""
    path = export / "properties" / "summary.json"
    if not path.is_file():
        return []
    summary = json.loads(path.read_text())
    problems: list[str] = []
    found = {s.get("id") for s in summary.get("price_index", []) if s.get("years")}
    if missing := [name for name in PRICE_SERIES if name not in found]:
        problems.append(f"the price index has no {', '.join(missing)} series")
    if not summary.get("sales_through"):
        problems.append("properties/summary.json does not say how far the sales go")
    return problems


def check_meetings(export: Path) -> list[str]:
    """No key in meetings.json is named like text, pages, a file name, a transcript or an
    applicant. Only the key is reported, never its value."""
    path = export / "meetings.json"
    if not path.is_file():
        return []
    private: set[str] = set()

    def walk(value: object) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                lowered = key.lower()
                if lowered not in MEETING_FLAG_KEYS and any(
                    word in lowered for word in MEETING_PRIVATE_KEYS
                ):
                    private.add(key)
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(json.loads(path.read_text()))
    return [f"meetings.json has a key named {key}" for key in sorted(private)]


def check_officials_capacity(export: Path) -> list[str]:
    """Warnings, not failures: a seat that lists more holders than the office has.

    The sheets do not always say whose seat a later race refilled, so the export shows every
    winner and notes the newer ones. The sizes come from the export's own office table.
    """
    block = json.loads((export / "elections.json").read_text()).get("officials")
    if not block:
        return []
    sizes = {(s["body"], s["seat"]): s["size"] for s in block.get("seat_sizes", [])}
    counts: dict[tuple[str, str], int] = {}
    for official in block.get("officials", []):
        key = (official["body"], official["seat"])
        counts[key] = counts.get(key, 0) + 1
    return [
        f"{body}, {seat}: {counts[body, seat]} holders listed for {size} seats"
        for (body, seat), size in sizes.items()
        if counts.get((body, seat), 0) > size
    ]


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
        folder = path.relative_to(export).parts[0]
        if path.name not in NOT_POLICE_DATA and folder not in NOT_POLICE_FOLDERS:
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
    entry is on no place card and on no pin in activity.json.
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
    problems = []
    if located:
        problems.append(f"{located} entries that name a person have a public location")
    if shown := len(cases & on_cards):
        problems.append(f"{shown} entries that name a person are shown at a location")
    pinned, unmatched = _check_activity_entries(export, session)
    if pinned:
        problems.append(f"{pinned} entries that name a person are on a pin")
    if unmatched:
        problems.append(f"{unmatched} pin entries match no log entry")
    return problems


def _check_activity_entries(export: Path, session: Session) -> tuple[int, int]:
    """The entries of activity.json that name a person, and those that match no log entry.

    The file has no case numbers, so entries are matched on what it does hold. Entries that
    look the same cannot be told apart, so one names a person only when it is past the number
    of unflagged ones. An entry that matches nothing means the matching itself has drifted.
    """
    activity = json.loads((export / "activity.json").read_text())
    columns, lookups = activity["columns"], activity["lookups"]
    since = date.fromisoformat(activity["since"])
    start = datetime.combine(since, time())
    fields = ("category", "type", "disposition", "source", "officer")
    published: Counter[tuple[object, ...]] = Counter(
        (minute, *(lookups[field][columns[field][row]] for field in fields))
        for row, minute in enumerate(columns["minute"])
    )

    def entry_keys(names_person: bool) -> Counter[tuple[object, ...]]:
        rows = session.execute(
            text(
                "SELECT p.reported_at, p.log_date, p.category, p.incident_type,"
                " p.disposition, p.call_source, p.officer"
                " FROM public_log_entries p"
                " JOIN log_entries le ON le.id = p.id"
                " JOIN location_spellings s ON s.raw_address = le.location"
                " WHERE s.names_person = :names_person AND NOT p.parse_error"
                # An unflagged entry with no location is on no pin, so it explains none.
                " AND (s.names_person OR (p.location_id IS NOT NULL"
                " AND COALESCE(p.reported_at, p.log_date::timestamp)::date >= :since))"
            ),
            {"names_person": names_person, "since": since},
        )
        found: Counter[tuple[object, ...]] = Counter()
        for reported_at, log_date, *values in rows:
            logged_at = reported_at or datetime.combine(log_date, time())
            minute = int((logged_at - start).total_seconds() // 60)
            found[(minute, *values)] += 1
        return found

    flagged, unflagged = entry_keys(True), entry_keys(False)
    pinned = sum(
        min(count, max(published[key] - unflagged[key], 0))
        for key, count in flagged.items()
    )
    unmatched = (published - flagged - unflagged).total()
    return pinned, unmatched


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
        problems += check_meetings(args.export)
        problems += check_properties(args.export)
        problems += check_price_index(args.export)
        with open_session() as session:
            problems += check_prompt_versions(session)
            problems += check_person_text(args.export, session)
            problems += check_flagged_entries(args.export, session)
    if not problems:
        for warning in check_officials_capacity(args.export):
            print(f"check-export: warning: {warning}", file=sys.stderr)
    for problem in problems:
        print(f"check-export: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"✓ {args.export} passed every check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
