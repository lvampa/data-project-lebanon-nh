from datetime import date, datetime

import pytest
from postgres.models.crawl_run import CrawlRun
from postgres.models.property import Property
from postgres.models.property_sale import PropertySale
from postgres.models.tax_rate import TaxRate
from sqlalchemy import text

PUBLISHED = [
    "mblu",
    "location",
    "owner",
    "co_owner",
    "mailing_in_town",
    "mailing_state",
    "land_use",
    "zone",
    "neighborhood",
    "lot_size_acres",
    "year_built",
    "building_sqft",
    "bedrooms",
    "bathrooms",
    "features",
    "assessed_land",
    "assessed_building",
    "assessed_total",
    "assessment_year",
    "detail_url",
    "fetched_at",
]


@pytest.fixture
def crawl_run(db_session):
    run = CrawlRun(source="vgsi_property", started_at=datetime(2026, 11, 1))
    db_session.add(run)
    db_session.flush()
    return run


def add_property(session, run, mblu="00/00/000//", **columns) -> Property:
    row = Property(
        mblu=mblu,
        vgsi_pid=columns.pop("vgsi_pid", mblu),
        crawl_run_id=run.id,
        fetched_at=datetime(2026, 11, 2),
        **columns,
    )
    session.add(row)
    session.flush()
    return row


def only_row(session):
    return session.execute(text("SELECT * FROM public_properties")).one()


def test_the_view_lists_the_published_columns_and_no_street_or_town(
    db_session, crawl_run
):
    add_property(db_session, crawl_run, owner_address="1 EXAMPLE ST, LEBANON, NH 03766")

    result = db_session.execute(text("SELECT * FROM public_properties"))

    assert list(result.keys()) == PUBLISHED


@pytest.mark.parametrize(
    ("address", "in_town", "state"),
    [
        ("PO BOX 1325 LEBANON, NH 03766", True, "NH"),
        ("12 EXAMPLE ST WEST LEBANON, NH 03784-1234", True, "NH"),
        ("45 SAMPLE RD APT 3 WHITE RIVER JUNCTION, VT 05001", False, "VT"),
        ("ONE EXAMPLE PLAZA BOSTON, MA 02101", False, "MA"),
        ("12 EXAMPLE ST ST JOHNSBURY, VT 05819", False, "VT"),
        ("1 EXAMPLE DR LEBANON, NH 03756", True, "NH"),
        # An address this cannot place says nothing, not "elsewhere".
        ("PO BOX 12345", None, None),
        ("Example Road, Sampletown 0AB1", None, None),
        # A ZIP must be five digits, so a longer number is not one.
        ("EXAMPLE LEBANON, NH 037661", None, None),
        (None, None, None),
    ],
)
def test_the_mailing_address_is_cut_to_in_town_and_state(
    db_session, crawl_run, address, in_town, state
):
    add_property(db_session, crawl_run, owner_address=address)

    row = only_row(db_session)

    assert (row.mailing_in_town, row.mailing_state) == (in_town, state)


def test_bedrooms_bathrooms_and_features_come_from_the_page(db_session, crawl_run):
    add_property(
        db_session,
        crawl_run,
        buildings=[
            {
                "attributes": {
                    "Bedrooms": "3 BDRM",
                    "Full Bath(s)": "2",
                    "3/4 Bath(s)": "",
                    "Half Bath(s)": "1",
                }
            }
        ],
        outbuildings=[
            {"Description": "GARAGE", "Sub Description": "", "Value": "$7,200"}
        ],
        extra_features=[{"Description": "FIREPLACE", "Sub Description": "MASONRY"}],
    )

    row = only_row(db_session)

    assert row.bedrooms == 3
    assert float(row.bathrooms) == 2.5
    assert row.features == ["Fireplace - Masonry", "Garage"]


def test_a_parcel_with_no_building_has_no_bedrooms_or_bathrooms(db_session, crawl_run):
    add_property(db_session, crawl_run)

    row = only_row(db_session)

    assert (row.bedrooms, row.bathrooms, row.features) == (None, None, [])


def test_values_are_the_assessment_totals_by_year_and_not_the_appraisal(
    db_session, crawl_run
):
    add_property(
        db_session,
        crawl_run,
        value_history={
            "assessment": [
                {"Valuation Year": "2025", "Total": "$469,700"},
                {"Valuation Year": "2024", "Total": "$341,800"},
            ],
            "appraisal": [{"Valuation Year": "2025", "Total": "$999,999"}],
        },
    )

    rows = db_session.execute(
        text("SELECT mblu, year, total FROM public_property_values ORDER BY year")
    ).all()

    assert [tuple(r) for r in rows] == [
        ("00/00/000//", 2024, 341800),
        ("00/00/000//", 2025, 469700),
    ]


def test_sales_publish_without_the_owner_certificate_or_instrument(
    db_session, crawl_run
):
    parcel = add_property(db_session, crawl_run)
    db_session.add(
        PropertySale(
            property_id=parcel.id,
            sale_date=date(2021, 6, 14),
            sale_price=455000,
            owner="NOT PUBLISHED",
            certificate="NOT PUBLISHED",
            instrument="NOT PUBLISHED",
            book_page="Book 0000, Page 000",
            crawl_run_id=crawl_run.id,
            fetched_at=datetime(2026, 11, 2),
        )
    )
    db_session.flush()

    result = db_session.execute(text("SELECT * FROM public_property_sales"))

    assert list(result.keys()) == ["mblu", "sale_date", "sale_price", "book_page"]
    assert tuple(result.one()) == (
        "00/00/000//",
        date(2021, 6, 14),
        455000,
        "Book 0000, Page 000",
    )


def test_the_tax_rate_view_lists_the_rate_columns_and_not_the_source(db_session):
    db_session.add(
        TaxRate(
            year=2030,
            municipal=5,
            county=1,
            local_school=3,
            state_school=1,
            total=10,
            ratio=None,
            source_url="https://example.org/rates",
        )
    )
    db_session.flush()

    result = db_session.execute(text("SELECT * FROM public_tax_rates"))

    assert list(result.keys()) == [
        "year",
        "municipal",
        "county",
        "local_school",
        "state_school",
        "total",
        "ratio",
    ]


def test_blank_bathroom_cells_are_not_a_count(db_session, crawl_run):
    add_property(
        db_session,
        crawl_run,
        buildings=[
            {"attributes": {"Full Bath(s)": "", "3/4 Bath(s)": "", "Half Bath(s)": ""}}
        ],
    )

    assert only_row(db_session).bathrooms is None


def test_bedrooms_are_the_first_number_in_the_cell(db_session, crawl_run):
    add_property(
        db_session,
        crawl_run,
        buildings=[{"attributes": {"Bedrooms": "3 BDRM 2 UP"}}],
    )

    assert only_row(db_session).bedrooms == 3
