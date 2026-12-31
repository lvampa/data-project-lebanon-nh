"""Which parcel outlines are matched to which parcel, and which may be published."""

from datetime import UTC, datetime

import pytest
from postgres.models.crawl_run import CrawlRun
from postgres.models.parcel_shape import ParcelShape
from postgres.models.property import Property
from sqlalchemy import text


@pytest.fixture
def crawl_run(db_session):
    run = CrawlRun(source="vgsi_property", started_at=datetime(2026, 11, 1))
    db_session.add(run)
    db_session.flush()
    return run


def add_property(session, run, mblu: str, owner: str | None) -> None:
    session.add(
        Property(
            mblu=mblu,
            vgsi_pid=mblu,
            owner=owner,
            crawl_run_id=run.id,
            fetched_at=datetime(2026, 11, 2),
        )
    )
    session.flush()


def add_shape(session, mblu: str) -> None:
    session.add(
        ParcelShape(
            mblu=mblu,
            shape=[mblu],
            features=1,
            fetched_at=datetime(2026, 12, 30, tzinfo=UTC),
        )
    )
    session.flush()


def match(session, mblu: str) -> tuple[str, str | None]:
    row = session.execute(
        text("SELECT match, shape_mblu FROM parcel_shape_matches WHERE mblu = :mblu"),
        {"mblu": mblu},
    ).one()
    return row.match, row.shape_mblu


def published(session) -> dict[str, str]:
    rows = session.execute(text("SELECT mblu, shape_mblu FROM public_parcel_shapes"))
    return {row.mblu: row.shape_mblu for row in rows}


def test_a_parcels_own_shape_wins_over_its_parent(db_session, crawl_run):
    add_property(db_session, crawl_run, "1/2/3//", "EXAMPLE LLC")
    add_shape(db_session, "1/2/3//")
    add_shape(db_session, "1/2///")

    assert match(db_session, "1/2/3//") == ("own", "1/2/3//")
    assert published(db_session) == {"1/2/3//": "1/2/3//"}


def test_a_letter_sub_falls_back_to_a_parent_that_is_no_parcel(db_session, crawl_run):
    add_property(db_session, crawl_run, "106/46/A//", "EXAMPLE LLC")
    add_shape(db_session, "106/46///")

    assert match(db_session, "106/46/A//") == ("parent", "106/46///")
    assert published(db_session) == {"106/46/A//": "106/46///"}


@pytest.mark.parametrize(
    "lot_owner", ["SOMEONE ELSE", None], ids=["another owner", "no owner"]
)
def test_another_owners_lot_is_not_published_for_a_unit(
    db_session, crawl_run, lot_owner
):
    add_property(db_session, crawl_run, "1/2/3//", "EXAMPLE LLC")
    add_property(db_session, crawl_run, "1/2///", lot_owner)
    add_shape(db_session, "1/2///")

    assert match(db_session, "1/2/3//") == ("other_owner", "1/2///")
    assert published(db_session) == {"1/2///": "1/2///"}


def test_a_lot_of_the_same_owner_draws_its_unit_whatever_the_spacing(
    db_session, crawl_run
):
    add_property(db_session, crawl_run, "1/2/3//", "  Example   LLC ")
    add_property(db_session, crawl_run, "1/2///", "EXAMPLE LLC")
    add_shape(db_session, "1/2///")

    assert match(db_session, "1/2/3//") == ("parent", "1/2///")
    assert published(db_session) == {"1/2/3//": "1/2///", "1/2///": "1/2///"}


@pytest.mark.parametrize("owner", [None, "  \t "], ids=["null", "blank"])
def test_a_unit_with_no_owner_name_is_not_drawn_by_its_parent(
    db_session, crawl_run, owner
):
    add_property(db_session, crawl_run, "1/2/3//", owner)
    add_shape(db_session, "1/2///")

    assert match(db_session, "1/2/3//") == ("other_owner", "1/2///")
    assert published(db_session) == {}


def test_leading_and_trailing_whitespace_does_not_change_the_owner(
    db_session, crawl_run
):
    add_property(db_session, crawl_run, "1/2/3//", "\tExample LLC\n")
    add_property(db_session, crawl_run, "1/2///", "EXAMPLE LLC")
    add_shape(db_session, "1/2///")

    assert match(db_session, "1/2/3//") == ("parent", "1/2///")


def test_a_parcel_with_no_shape_and_no_parent_shape_has_none(db_session, crawl_run):
    add_property(db_session, crawl_run, "1/2///", "EXAMPLE LLC")
    add_shape(db_session, "1/3///")

    assert match(db_session, "1/2///") == ("none", None)
    assert published(db_session) == {}
