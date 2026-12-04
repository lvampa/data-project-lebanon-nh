"""Hold locations that name a person out of the public data until someone has handled them.

`mark` holds every flagged location that is not clearly safe. The public views then treat
a held location as unmapped: its entries stay in the log and the counts, with no location
and no pin. `list` shows what is held, and `handled` releases a location, which then
publishes as any flagged location does, as its street only. A hold and a release belong to
the location, so they cover every spelling of it, and `mark` never undoes either.

Only `list` prints a location's text, to the terminal of the person running it. Everything
else prints counts.
"""

import argparse
import re
import sys
from collections.abc import Collection, Sequence
from datetime import UTC, datetime

from bootstrap import bootstrap
from postgres import open_session
from postgres.models.location import Location, LocationSpelling
from sqlalchemy import select
from sqlalchemy.orm import Session

from scripts.normalize.streets import load_street_list


def street_set(session: Session) -> set[str]:
    """The street list the AI was given, in lowercase."""
    return {street.casefold() for street in load_street_list(session)}


def is_plain_address(text: str, streets: Collection[str]) -> bool:
    """A street, or a house number and a street, from the street list. Lowercase."""
    match = re.match(r"\d+[a-z]?(-\d+)? (.+)$", text)
    return text in streets or bool(match and match.group(2) in streets)


def is_clearly_safe(name: str, streets: Collection[str]) -> bool:
    """Whether a flagged location can be published as the view would publish it.

    The view never publishes a flagged location's raw text, and publishes only its street.
    So the text that could name someone is its name, and that is safe only when it is a
    plain address or street from the street list.
    """
    return is_plain_address(name.casefold(), streets)


def mark(session: Session) -> tuple[int, int]:
    """Hold what is not clearly safe. Returns (newly held, flagged locations clearly safe)."""
    streets = street_set(session)
    held = safe = 0
    flagged = session.scalars(select(Location).where(Location.names_person.is_(True)))
    for location in flagged:
        if is_clearly_safe(location.name, streets):
            safe += 1
        elif not location.privacy_hold:
            location.privacy_hold = True
            held += 1
    session.commit()
    return held, safe


def waiting(session: Session) -> list[Location]:
    return list(
        session.scalars(
            select(Location)
            .where(
                Location.privacy_hold.is_(True),
                Location.privacy_released_at.is_(None),
            )
            .order_by(Location.id)
        )
    )


def raw_texts(session: Session, location_id: int) -> list[str]:
    return list(
        session.scalars(
            select(LocationSpelling.raw_address)
            .where(LocationSpelling.location_id == location_id)
            .order_by(LocationSpelling.raw_address)
        )
    )


def handle(session: Session, ids: Sequence[int]) -> int:
    """Release the held locations with these ids. Returns how many were released."""
    released = 0
    now = datetime.now(UTC)
    for location in session.scalars(select(Location).where(Location.id.in_(ids))):
        if location.privacy_hold and location.privacy_released_at is None:
            location.privacy_released_at = now
            released += 1
    session.commit()
    return released


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="privacy-holds", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("mark", help="hold flagged locations that are not clearly safe")
    commands.add_parser("list", help="print the held locations, for the operator only")
    handled = commands.add_parser("handled", help="release held locations by id")
    handled.add_argument("ids", nargs="+", type=int)
    args = parser.parse_args(argv)
    bootstrap("privacy_holds")

    with open_session() as session:
        if args.command == "mark":
            held, safe = mark(session)
            print(f"privacy-holds: {held} newly held, {safe} clearly safe")
        elif args.command == "list":
            rows = waiting(session)
            for row in rows:
                print(f"{row.id}\t{row.kind}\t{' | '.join(raw_texts(session, row.id))}")
            print(f"privacy-holds: {len(rows)} held", file=sys.stderr)
        else:
            released = handle(session, args.ids)
            print(f"privacy-holds: {released} released")
    return 0


if __name__ == "__main__":
    sys.exit(main())
