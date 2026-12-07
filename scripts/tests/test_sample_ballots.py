from contextlib import contextmanager
from unittest.mock import MagicMock

import httpx
from postgres.models.ballot import BallotDocument
from sqlalchemy import select

from scripts.scrape import sample_ballots
from scripts.scrape.sample_ballots import (
    SITE,
    ballot_links,
    pages_without_text,
    run,
)

YEAR_PAGE = """<html><head><title>2025 Election Results | Lebanon, NH</title></head><body>
<a href="/DocumentCenter/View/23053">City Ballot</a>
<a href="https://lebanonnh.gov/DocumentCenter/View/23054/Sample-School-Ballot?bidId=">School Ballot</a>
<a href="/DocumentCenter/View/999">Results summary</a>
<a href="/DocumentCenter/View/23053">City Ballot</a>
</body></html>"""
OTHER_PAGE = "<html><head><title>Something else</title></head></html>"


def pdf(*pages: str) -> bytes:
    """A small PDF with one line of Helvetica text on each page."""
    page_ids = [3 + 2 * n for n in range(len(pages))]
    font_id = 3 + 2 * len(pages)
    kids = " ".join(f"{i} 0 R" for i in page_ids)
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>",
    ]
    for n, text in enumerate(pages):
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {4 + 2 * n} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>"
        )
        stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = "%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF"
    )
    return out.encode()


class FakeSite:
    def __init__(self, documents: dict[str, bytes]) -> None:
        self.documents = documents

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in self.documents:
            return httpx.Response(
                200,
                content=self.documents[url],
                headers={"Content-Type": "application/pdf"},
            )
        if url.startswith(f"{SITE}/DocumentCenter"):
            return httpx.Response(404)
        if url.endswith("/1925"):
            return httpx.Response(200, text=YEAR_PAGE)
        return httpx.Response(200, text=OTHER_PAGE)


def test_a_year_page_gives_each_ballot_once_with_its_body():
    links, unknown = ballot_links(YEAR_PAGE)

    assert unknown == []

    assert [(link.election_year, link.body, link.url) for link in links] == [
        (2025, "city", f"{SITE}/DocumentCenter/View/23053"),
        (2025, "school", f"{SITE}/DocumentCenter/View/23054"),
    ]


def test_a_page_that_is_not_a_year_page_gives_no_ballots():
    assert ballot_links(OTHER_PAGE) == ([], [])


def test_pages_with_no_text_layer_are_numbered_from_one():
    assert pages_without_text(["x" * 300, "", "y" * 300, "a"]) == [2, 4]


def test_a_run_saves_the_text_of_each_page_and_archives_the_pdf(db_session):
    city = pdf("Question one text", "Question two text")
    site = FakeSite({f"{SITE}/DocumentCenter/View/23053": city})
    archive = MagicMock()

    counts = run(site.client(), archive)

    assert counts.saved == 1
    # The school ballot and the 2018 image are not served.
    assert len(counts.failed) == 2
    document = db_session.scalars(select(BallotDocument)).one()
    assert (document.election_year, document.body) == (2025, "city")
    assert [p.strip() for p in document.pages] == [
        "Question one text",
        "Question two text",
    ]
    assert archive.add.call_args.args[0] == "sample_ballot"
    archive.flush.assert_called_once()


def test_an_unchanged_ballot_is_not_saved_again(db_session):
    site = FakeSite({f"{SITE}/DocumentCenter/View/23053": pdf("Same")})
    run(site.client(), MagicMock())

    counts = run(site.client(), MagicMock())

    assert counts.unchanged == 1
    assert counts.saved == 0


def test_main_exits_1_when_a_source_failed(monkeypatch):
    @contextmanager
    def acquired(engine, name):
        yield True

    monkeypatch.setattr(
        sample_ballots, "run", lambda: sample_ballots.RunCounts(failed=["x"])
    )
    monkeypatch.setattr(sample_ballots, "bootstrap", lambda name: None)
    monkeypatch.setattr(sample_ballots, "get_engine", lambda: None)
    monkeypatch.setattr(sample_ballots, "advisory_lock", acquired)

    assert sample_ballots.main() == 1


def test_a_ballot_of_an_unknown_kind_is_set_aside_not_filed_as_city():
    page = (
        "<html><head><title>2025 Election Results | Lebanon, NH</title></head><body>"
        '<a href="/DocumentCenter/View/1">Absentee Ballot</a>'
        '<a href="/DocumentCenter/View/2">State Ballot</a>'
        '<a href="/DocumentCenter/View/3">Municipal Ballot</a></body></html>'
    )

    links, unknown = ballot_links(page)

    assert [(link.body, link.url.rsplit("/", 1)[1]) for link in links] == [
        ("state", "2"),
        ("city", "3"),
    ]
    assert unknown == [f"{SITE}/DocumentCenter/View/1"]


def test_an_unknown_ballot_fails_the_run(db_session):
    page = YEAR_PAGE.replace("School Ballot", "Absentee Ballot")
    site = FakeSite({f"{SITE}/DocumentCenter/View/23053": pdf("Same")})
    original = site._handle

    def handle(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/1925"):
            return httpx.Response(200, text=page)
        return original(request)

    site._handle = handle  # type: ignore[method-assign]

    counts = run(site.client(), MagicMock())

    assert f"{SITE}/DocumentCenter/View/23054" in counts.failed


def test_city_of_lebanon_in_a_label_does_not_make_a_state_ballot_a_city_one():
    assert sample_ballots.ballot_body("City of Lebanon State Ballot") == "state"
    assert sample_ballots.ballot_body("City of Lebanon Ballot") is None
    assert sample_ballots.ballot_body("City Ballot") == "city"


def test_an_html_page_in_place_of_the_pdf_keeps_the_saved_text_and_is_a_failure(
    db_session,
):
    url = f"{SITE}/DocumentCenter/View/23053"
    run(FakeSite({url: pdf("Good ballot text")}).client(), MagicMock())
    archive = MagicMock()
    maintenance = FakeSite({url: b"<html>Down for maintenance</html>"})

    counts = run(maintenance.client(), archive)

    assert url in counts.failed
    document = db_session.scalars(select(BallotDocument)).one()
    assert [p.strip() for p in document.pages] == ["Good ballot text"]
    # What arrived is archived all the same.
    assert archive.add.call_args_list[0].args[1] == url


def test_a_pdf_that_will_not_parse_is_archived_and_the_run_goes_on(
    db_session, monkeypatch
):
    bad = f"{SITE}/DocumentCenter/View/23053"
    good = f"{SITE}/DocumentCenter/View/23054"
    site = FakeSite({bad: pdf("Broken"), good: pdf("Fine")})
    real = sample_ballots.page_texts

    def parse(body: bytes) -> list[str]:
        if b"Broken" in body:
            raise IndexError("list index out of range")
        return real(body)

    monkeypatch.setattr(sample_ballots, "page_texts", parse)
    archive = MagicMock()

    counts = run(site.client(), archive)

    assert bad in counts.failed
    assert counts.saved == 1
    archived = [call.args[1] for call in archive.add.call_args_list]
    assert bad in archived
    assert good in archived
