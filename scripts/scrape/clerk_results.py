"""The City Clerk's election results, 2015 to now.

    uv run python -m scripts.scrape.clerk_results

Each year's page on lebanonnh.gov links the results as published Google Sheets. The job
finds every link, fetches each sheet as CSV, keeps the original in the raw archive, parses
it and saves it. A sheet that fails is logged and the rest go on, and the exit code is 1.
"""

import hashlib
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit, urlunsplit

import httpx
import logfire
from bootstrap import bootstrap
from bs4 import BeautifulSoup
from mongo.archive import ArchivedResponse, RawArchive, archive_collection
from mongo.client import get_db
from postgres import get_engine, open_session, utc_now
from postgres.lock import ELECTIONS, advisory_lock
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from scripts.ingest.clerk_sheet import PARSER_VERSION, parse_sheet
from scripts.ingest.election_store import save_sheet
from scripts.models.election import SheetParseError, SheetRecord

SITE = "https://www.lebanonnh.gov"
# Each page is one year's results. The clerk adds one a year, and the oldest is 2015.
YEAR_PAGE_IDS = (
    594,
    593,
    1011,
    1176,
    1284,
    1344,
    1482,
    1601,
    1672,
    1739,
    1849,
    1925,
)
ARCHIVE_SOURCE = "election_sheet"
TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class SheetLink:
    page_url: str
    csv_url: str
    label: str


@dataclass
class RunCounts:
    saved: int = 0
    unchanged: int = 0
    failed: list[str] = field(default_factory=list)


def csv_url(published_url: str) -> str:
    """The CSV of a published sheet: `pubhtml` becomes `pub`, with `output=csv` added.

    The 2015 sheets are older links, `spreadsheet/ccc?key=<id>`, which export from the
    sheet's own address.
    """
    parts = urlsplit(published_url)
    key = parse_qs(parts.query).get("key")
    if parts.path == "/spreadsheet/ccc" and key:
        return f"https://docs.google.com/spreadsheets/d/{key[0]}/export?format=csv"
    query = f"{parts.query}&output=csv" if parts.query else "output=csv"
    path = parts.path.removesuffix("/pubhtml") + "/pub"
    return urlunsplit((parts.scheme, parts.netloc, path, query, ""))


def _is_sheet_link(href: str) -> bool:
    parts = urlsplit(href)
    if parts.hostname != "docs.google.com":
        return False
    return parts.path.endswith("/pubhtml") or parts.path == "/spreadsheet/ccc"


def sheet_links(page_html: str, page_url: str) -> list[SheetLink]:
    soup = BeautifulSoup(page_html, "html.parser")
    links: dict[str, SheetLink] = {}
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"])
        if not _is_sheet_link(href):
            continue
        url = csv_url(href)
        label = " ".join(anchor.get_text().split())
        # The city's page repeats some links, one of them with no text.
        if url not in links or (label and not links[url].label):
            links[url] = SheetLink(page_url, url, label)
    return list(links.values())


def run(
    client: httpx.Client | None = None, archive: RawArchive | None = None
) -> RunCounts:
    counts = RunCounts()
    archive = archive or RawArchive(archive_collection(get_db()))
    try:
        with client or httpx.Client(
            timeout=TIMEOUT_SECONDS, follow_redirects=True
        ) as http:
            links = _discover(http, counts)
            logfire.info("sheets found: {count}", count=len(links))
            with open_session() as session:
                for link in links:
                    try:
                        body = _fetch(http, link, archive)
                        record = _record(link, body)
                        with logfire.span("save sheet", url=link.csv_url):
                            saved = save_sheet(session, record)
                        session.commit()
                    except (
                        httpx.HTTPError,
                        SheetParseError,
                        ValidationError,
                        SQLAlchemyError,
                        IndexError,
                        UnicodeDecodeError,
                    ) as exc:
                        session.rollback()
                        counts.failed.append(link.csv_url)
                        logfire.warning(
                            "sheet failed: {error}", error=str(exc), url=link.csv_url
                        )
                        continue
                    if saved:
                        counts.saved += 1
                    else:
                        counts.unchanged += 1
    finally:
        archive.flush()

    logfire.info(
        "election sheets: {saved} saved, {unchanged} unchanged, {failed} failed",
        saved=counts.saved,
        unchanged=counts.unchanged,
        failed=len(counts.failed),
    )
    return counts


def _discover(client: httpx.Client, counts: RunCounts) -> list[SheetLink]:
    links: list[SheetLink] = []
    for page_id in YEAR_PAGE_IDS:
        page_url = f"{SITE}/{page_id}"
        try:
            response = client.get(page_url)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            counts.failed.append(page_url)
            logfire.warning("year page failed: {error}", error=str(exc), url=page_url)
            continue
        found = sheet_links(response.text, page_url)
        if not found:
            # A page that lists no sheets means the layout changed, not that nothing was held.
            counts.failed.append(page_url)
            logfire.warning("year page has no sheet links", url=page_url)
        links += found
    # The same sheet can be linked from two pages.
    return list({link.csv_url: link for link in links}.values())


def _fetch(client: httpx.Client, link: SheetLink, archive: RawArchive) -> bytes:
    response = client.get(link.csv_url)
    response.raise_for_status()
    archive.add(
        ARCHIVE_SOURCE,
        link.csv_url,
        ArchivedResponse(
            url=str(response.url),
            status=response.status_code,
            content_type=response.headers.get("Content-Type"),
            body=response.content,
            fetched_at=datetime.now(UTC),
            spider="clerk_results",
        ),
    )
    return response.content


def _record(link: SheetLink, body: bytes) -> SheetRecord:
    return SheetRecord(
        source_url=link.csv_url,
        page_url=link.page_url,
        label=link.label,
        content_hash=hashlib.sha256(PARSER_VERSION.encode() + body).hexdigest(),
        scraped_at=utc_now(),
        parsed=parse_sheet(body.decode("utf-8-sig")),
    )


def main() -> int:
    bootstrap("clerk-results")
    with advisory_lock(get_engine(), ELECTIONS) as acquired:
        if not acquired:
            print("Another clerk_results run is in progress.", file=sys.stderr)
            return 1
        counts = run()
    if counts.failed:
        print(f"clerk_results: {len(counts.failed)} sources failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
