"""The council page's roster, for the officials check.

    uv run python -m scripts.scrape.council_roster

The city's council page lists each councilor with a role, a seat and the month the term
expires. The job keeps the page in the raw archive and replaces the `council_roster` rows.
`check-export` compares them with the officials block of `elections.json`.
"""

import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
import logfire
from bootstrap import bootstrap
from bs4 import BeautifulSoup
from mongo.archive import ArchivedResponse, RawArchive, archive_collection
from mongo.client import get_db
from postgres import open_session, utc_now
from postgres.models.ballot import CouncilRosterMember
from sqlalchemy import delete

PAGE_URL = "https://www.lebanonnh.gov/337/City-Council"
ARCHIVE_SOURCE = "council_roster"
TIMEOUT_SECONDS = 60
# "Mayor, Ward 1 (Term Expires: 3/27)" or "Councilor, At-Large (Term Expires: 3/28)".
_LINE = re.compile(
    r"^(?P<role>[A-Za-z ]+?),\s*(?P<seat>Ward \d|At-Large)\s*"
    r"\(Term Expires:\s*(?P<month>\d{1,2})/(?P<year>\d{2})\)$",
    re.IGNORECASE,
)


class RosterParseError(ValueError):
    """The page no longer has the councilor list this parser reads."""


@dataclass(frozen=True)
class RosterEntry:
    name: str
    role: str
    seat: str
    term_ends: str


def parse_roster(page_html: str) -> list[RosterEntry]:
    """Each list item under the "City Councilors" heading: a name, then the role line."""
    soup = BeautifulSoup(page_html, "html.parser")
    heading = soup.find(
        lambda tag: (
            tag.name in ("h2", "h3") and tag.get_text(strip=True) == "City Councilors"
        )
    )
    items = heading.find_next("ul") if heading else None
    entries: list[RosterEntry] = []
    for item in items.find_all("li") if items else []:
        name = item.find(["a", "strong"])
        line = " ".join(item.get_text(" ").split())
        if name is None:
            continue
        label = " ".join(name.get_text().split())
        match = _LINE.match(line.removeprefix(label).strip())
        if not match:
            raise RosterParseError(f"cannot read a roster line: {line!r}")
        seat = match["seat"].title().replace("At-Large", "At-large")
        entries.append(
            RosterEntry(
                name=label,
                role=match["role"].strip(),
                seat=seat,
                term_ends=f"20{match['year']}-{int(match['month']):02d}",
            )
        )
    if not entries:
        raise RosterParseError("the council page lists no councilors")
    return entries


def run(client: httpx.Client | None = None, archive: RawArchive | None = None) -> int:
    archive = archive or RawArchive(archive_collection(get_db()))
    try:
        with client or httpx.Client(
            timeout=TIMEOUT_SECONDS, follow_redirects=True
        ) as http:
            response = http.get(PAGE_URL)
            response.raise_for_status()
        archive.add(
            ARCHIVE_SOURCE,
            PAGE_URL,
            ArchivedResponse(
                url=str(response.url),
                status=response.status_code,
                content_type=response.headers.get("Content-Type"),
                body=response.content,
                fetched_at=datetime.now(UTC),
                spider="council_roster",
            ),
        )
        entries = parse_roster(response.text)
    finally:
        archive.flush()
    now = utc_now()
    with open_session() as session:
        session.execute(delete(CouncilRosterMember))
        session.add_all(
            CouncilRosterMember(
                name=e.name,
                role=e.role,
                seat=e.seat,
                term_ends=e.term_ends,
                scraped_at=now,
            )
            for e in entries
        )
        session.commit()
    logfire.info("council roster: {count} councilors", count=len(entries))
    return len(entries)


def main() -> int:
    bootstrap("council-roster")
    try:
        run()
    except (httpx.HTTPError, RosterParseError) as exc:
        print(f"council_roster: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
