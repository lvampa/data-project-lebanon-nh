"""The city's sample ballots, 2020 to 2026, for the wording of ballot questions.

    uv run python -m scripts.scrape.sample_ballots

Each year's results page on lebanonnh.gov links a city and a school sample ballot in the
document center. The job finds the links, downloads each PDF, keeps the original in the raw
archive, and saves the text of each page. A document that fails is logged and the rest go on,
and the exit code is 1.
"""

import hashlib
import io
import re
import struct
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx
import logfire
from bootstrap import bootstrap
from bs4 import BeautifulSoup
from mongo.archive import ArchivedResponse, RawArchive, archive_collection
from mongo.client import get_db
from postgres import get_engine, open_session, utc_now
from postgres.lock import ELECTIONS, advisory_lock
from postgres.models.ballot import BallotDocument
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from scripts.scrape.clerk_results import SITE, YEAR_PAGE_IDS

ARCHIVE_SOURCE = "sample_ballot"
TIMEOUT_SECONDS = 60
# The November 2018 state ballot is an image on the city's site, not linked from a year page.
# It is archived with no text.
STATE_BALLOT_IMAGES = ((2018, 8033, "November 2018 state ballot"),)
# A page of a ballot has about 2,000 characters or more. A scan with no text layer has none.
MIN_PAGE_CHARACTERS = 200
# pypdf raises more than its own errors on a damaged file.
PARSE_ERRORS = (
    PyPdfError,
    ValueError,
    KeyError,
    IndexError,
    TypeError,
    struct.error,
)
_DOCUMENT = re.compile(r"/DocumentCenter/View/(\d+)")
_YEAR = re.compile(r"(\d{4}) Election Results")


@dataclass(frozen=True)
class BallotLink:
    election_year: int
    body: str
    url: str
    label: str


@dataclass
class RunCounts:
    saved: int = 0
    unchanged: int = 0
    failed: list[str] = field(default_factory=list)


def document_url(document_id: str | int) -> str:
    """The same address from every page: the city's pages mix the bare and www hosts."""
    return f"{SITE}/DocumentCenter/View/{document_id}"


def ballot_body(label: str) -> str | None:
    """ "school", "city" or "state" from a link's text, or None when it says none of them."""
    # "City of Lebanon" names the city on every ballot, so it says nothing about the kind.
    lowered = label.lower().replace("city of lebanon", "")
    if "school" in lowered:
        return "school"
    if "city" in lowered or "municipal" in lowered:
        return "city"
    if "state" in lowered:
        return "state"
    return None


def ballot_links(page_html: str) -> tuple[list[BallotLink], list[str]]:
    """The ballots a year page links, and the links to a ballot of an unknown kind.

    A ballot link is one to the document center that says "ballot". A kind that is not
    school, city or state is returned apart, never filed as a city ballot.
    """
    soup = BeautifulSoup(page_html, "html.parser")
    title = soup.title.get_text() if soup.title else ""
    year = _YEAR.search(title)
    if not year:
        return [], []
    links: dict[str, BallotLink] = {}
    unknown: list[str] = []
    for anchor in soup.find_all("a", href=True):
        label = " ".join(anchor.get_text().split())
        document = _DOCUMENT.search(str(anchor["href"]))
        if not document or "ballot" not in label.lower():
            continue
        url = document_url(document[1])
        body = ballot_body(label)
        if body is None:
            unknown.append(url)
        else:
            links[url] = BallotLink(int(year[1]), body, url, label)
    return list(links.values()), unknown


class NotAPdfError(ValueError):
    """A response that should have been a PDF, such as a maintenance page served with a 200."""


def _is_image_link(link: BallotLink) -> bool:
    return any(link.url == document_url(i) for _, i, _ in STATE_BALLOT_IMAGES)


def read_pages(link: BallotLink, body: bytes) -> list[str]:
    """The text of each page of a PDF, or no pages for the image ballot that has no text.

    A response that is not a PDF, from a link that is not the image, is an error, so a page the
    city's site served in place of the ballot cannot replace the saved text.
    """
    if _is_image_link(link):
        return []
    if not body.startswith(b"%PDF"):
        raise NotAPdfError(f"{link.url} did not give a PDF")
    return page_texts(body)


def page_texts(pdf: bytes) -> list[str]:
    reader = PdfReader(io.BytesIO(pdf))
    return [page.extract_text() or "" for page in reader.pages]


def pages_without_text(pages: list[str]) -> list[int]:
    """The 1-based numbers of pages too short to hold a ballot's text."""
    return [
        n for n, text in enumerate(pages, start=1) if len(text) < MIN_PAGE_CHARACTERS
    ]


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
            logfire.info("sample ballots found: {count}", count=len(links))
            with open_session() as session:
                for link in links:
                    try:
                        with logfire.span("sample ballot", url=link.url):
                            saved = _fetch_and_save(session, http, archive, link)
                    except (
                        httpx.HTTPError,
                        SQLAlchemyError,
                        *PARSE_ERRORS,
                    ) as exc:
                        session.rollback()
                        counts.failed.append(link.url)
                        logfire.warning(
                            "sample ballot failed: {error}",
                            error=str(exc),
                            url=link.url,
                        )
                        continue
                    if saved:
                        counts.saved += 1
                    else:
                        counts.unchanged += 1
    finally:
        archive.flush()
    logfire.info(
        "sample ballots: {saved} saved, {unchanged} unchanged, {failed} failed",
        saved=counts.saved,
        unchanged=counts.unchanged,
        failed=len(counts.failed),
    )
    return counts


def _fetch_and_save(
    session, client: httpx.Client, archive: RawArchive, link: BallotLink
) -> bool:
    """Download one ballot, archive it as it arrived, then parse and save it.

    The archive comes first, so a PDF pypdf cannot read is still kept.
    """
    response = client.get(link.url)
    response.raise_for_status()
    try:
        with logfire.span("read ballot pdf", url=link.url):
            pages = read_pages(link, response.content)
        parse_error = None
    except PARSE_ERRORS as exc:
        pages, parse_error = None, exc
    _archive(archive, link, response, pages)
    if parse_error is not None:
        raise parse_error
    with logfire.span("save ballot", url=link.url):
        saved = _save(session, link, response.content, pages or [])
        session.commit()
    return saved


def _discover(client: httpx.Client, counts: RunCounts) -> list[BallotLink]:
    links: list[BallotLink] = []
    for page_id in YEAR_PAGE_IDS:
        page_url = f"{SITE}/{page_id}"
        try:
            response = client.get(page_url)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            counts.failed.append(page_url)
            logfire.warning("year page failed: {error}", error=str(exc), url=page_url)
            continue
        found, unknown = ballot_links(response.text)
        links += found
        for url in unknown:
            counts.failed.append(url)
            logfire.warning("ballot of an unknown kind", url=url, page=page_url)
    links += [
        BallotLink(year, "state", document_url(document_id), label)
        for year, document_id, label in STATE_BALLOT_IMAGES
    ]
    return list({link.url: link for link in links}.values())


def _archive(
    archive: RawArchive,
    link: BallotLink,
    response: httpx.Response,
    pages: list[str] | None,
) -> None:
    archive.add(
        ARCHIVE_SOURCE,
        link.url,
        ArchivedResponse(
            url=str(response.url),
            status=response.status_code,
            content_type=response.headers.get("Content-Type"),
            body=response.content,
            fetched_at=datetime.now(UTC),
            spider="sample_ballots",
            text="\n".join(pages) if pages else None,
        ),
    )


def _save(session, link: BallotLink, body: bytes, pages: list[str]) -> bool:
    """Whether the document was new or changed."""
    content_hash = hashlib.sha256(body).hexdigest()
    existing = session.scalar(
        select(BallotDocument).where(BallotDocument.source_url == link.url)
    )
    if existing and existing.content_hash == content_hash:
        return False
    if empty := pages_without_text(pages):
        logfire.warning(
            "sample ballot has pages with no text layer",
            url=link.url,
            pages=empty,
        )
    document = existing or BallotDocument(source_url=link.url)
    document.election_year = link.election_year
    document.body = link.body
    document.label = link.label
    document.pages = pages
    document.content_hash = content_hash
    document.scraped_at = utc_now()
    session.add(document)
    return True


def main() -> int:
    bootstrap("sample-ballots")
    with advisory_lock(get_engine(), ELECTIONS) as acquired:
        if not acquired:
            print("Another elections job is in progress.", file=sys.stderr)
            return 1
        counts = run()
    if counts.failed:
        print(f"sample_ballots: {len(counts.failed)} sources failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
