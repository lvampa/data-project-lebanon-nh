"""public views for the properties export

`public_properties` gains what the Properties pages show: the MBLU key, co-owner, zone,
neighborhood, bedrooms, bathrooms and a features list. `owner_address` is replaced by
`mailing_in_town` and `mailing_state`, read from the state and ZIP at the end of the address,
so no view carries a street or a town. `parcel_id` is dropped, since
the pages key on the MBLU.
`public_property_values` is each parcel's assessed total per year, and `public_property_sales`
is each sale without its owner, certificate or instrument.

Plain schema change. A view holds no rows, so there is nothing to backfill.

Revision ID: c8d4f2a61b37
Revises: b7e3c1d9a024
Create Date: 2026-12-26 12:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c8d4f2a61b37"
down_revision: str | Sequence[str] | None = "b7e3c1d9a024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The end of a mailing address: two capital letters, then the ZIP.
_ADDRESS_END = r"\m([A-Z]{2})\s+(\d{5})(-\d{4})?\s*$"
# Lebanon, West Lebanon, and Lebanon's ZIP for Dartmouth-Hitchcock Medical Center.
_TOWN_ZIPS = "'03766', '03784', '03756'"

_PUBLIC_PROPERTIES = f"""
CREATE VIEW public_properties AS
SELECT
    p.mblu, p.location, p.owner, p.co_owner,
    CASE
        WHEN a.address_end IS NULL THEN NULL
        ELSE (a.address_end)[2] IN ({_TOWN_ZIPS})
    END AS mailing_in_town,
    (a.address_end)[1] AS mailing_state,
    p.land_use, p.zone, p.neighborhood, p.lot_size_acres, p.year_built, p.building_sqft,
    (regexp_match(b.first_building ->> 'Bedrooms', '\\d+'))[1]::int AS bedrooms,
    CASE
        WHEN b.full_baths IS NULL AND b.three_quarter_baths IS NULL AND b.half_baths IS NULL
        THEN NULL
        ELSE coalesce(b.full_baths, 0)
           + 0.75 * coalesce(b.three_quarter_baths, 0)
           + 0.5 * coalesce(b.half_baths, 0)
    END AS bathrooms,
    ARRAY(
        SELECT DISTINCT initcap(concat_ws(' - ', nullif(f ->> 'Description', ''), nullif(f ->> 'Sub Description', '')))
        FROM jsonb_array_elements(
            coalesce(p.outbuildings, '[]'::jsonb) || coalesce(p.extra_features, '[]'::jsonb)
        ) AS f
        WHERE nullif(f ->> 'Description', '') IS NOT NULL
        ORDER BY 1
    ) AS features,
    p.assessed_land, p.assessed_building, p.assessed_total, p.assessment_year,
    p.detail_url, p.fetched_at
FROM properties p
CROSS JOIN LATERAL (
    SELECT regexp_match(p.owner_address, '{_ADDRESS_END}') AS address_end
) a
CROSS JOIN LATERAL (
    SELECT
        first_building,
        nullif(regexp_replace(first_building ->> 'Full Bath(s)', '\\D', '', 'g'), '')::numeric AS full_baths,
        nullif(regexp_replace(first_building ->> '3/4 Bath(s)', '\\D', '', 'g'), '')::numeric AS three_quarter_baths,
        nullif(regexp_replace(first_building ->> 'Half Bath(s)', '\\D', '', 'g'), '')::numeric AS half_baths
    FROM (
        SELECT coalesce(p.buildings -> 0 -> 'attributes', '{{}}'::jsonb) AS first_building
    ) one
) b
"""

_PUBLIC_PROPERTY_VALUES = """
CREATE VIEW public_property_values AS
SELECT
    p.mblu,
    nullif(regexp_replace(h ->> 'Valuation Year', '\\D', '', 'g'), '')::int AS year,
    nullif(regexp_replace(h ->> 'Total', '\\D', '', 'g'), '')::bigint AS total
FROM properties p
CROSS JOIN LATERAL jsonb_array_elements(
    CASE WHEN jsonb_typeof(p.value_history -> 'assessment') = 'array'
         THEN p.value_history -> 'assessment' ELSE '[]'::jsonb END
) AS h
"""

_PUBLIC_PROPERTY_SALES = """
CREATE VIEW public_property_sales AS
SELECT p.mblu, s.sale_date, s.sale_price, s.book_page
FROM property_sales s
JOIN properties p ON p.id = s.property_id
"""

# What the export read before this migration.
_OLD_PUBLIC_PROPERTIES = """
CREATE VIEW public_properties AS
SELECT
    vgsi_pid AS parcel_id, location, owner, owner_address, land_use,
    lot_size_acres, year_built, building_sqft,
    assessed_land, assessed_building, assessed_total, assessment_year,
    detail_url
FROM properties
"""


def upgrade() -> None:
    op.execute("DROP VIEW public_properties")
    op.execute(_PUBLIC_PROPERTIES)
    op.execute(_PUBLIC_PROPERTY_VALUES)
    op.execute(_PUBLIC_PROPERTY_SALES)


def downgrade() -> None:
    op.execute("DROP VIEW public_property_sales")
    op.execute("DROP VIEW public_property_values")
    op.execute("DROP VIEW public_properties")
    op.execute(_OLD_PUBLIC_PROPERTIES)
