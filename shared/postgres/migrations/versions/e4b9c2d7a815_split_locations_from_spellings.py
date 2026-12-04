"""split locations from the spellings of them

`address_normalizations` held one row per raw text, though most of its columns described a
place, so the spellings of one place could disagree about its pin and whether it names a
person. `locations` has one row per place and `location_spellings` one per raw text. The
new tables start empty: normalize, geocode and `privacy-holds mark` fill them again. The
downgrade recreates the old table empty. See docs/specs/location-split/design.md.

Revision ID: e4b9c2d7a815
Revises: d3f8a6b1c940
Create Date: 2026-12-03

"""

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "e4b9c2d7a815"
down_revision = "d3f8a6b1c940"
branch_labels = None
depends_on = None

_HELD = "(l.privacy_hold AND l.privacy_released_at IS NULL)"

# One row per location. A flagged one, whose own name names a person, publishes only the
# name of its street's location, the one keyed as the street, and has no name when there is
# none to use. Only a location with a spelling that names no one is published or used to
# name a street.
_PUBLIC_LOCATIONS = f"""
CREATE VIEW public_locations AS
SELECT
    l.id AS location_id,
    CASE
        WHEN {_HELD} THEN NULL
        WHEN flag.flagged THEN street_location.name
        ELSE l.name
    END AS normalized_address,
    CASE
        WHEN {_HELD} THEN NULL
        WHEN flag.flagged THEN 'road'
        ELSE l.kind
    END AS kind,
    CASE WHEN {_HELD} THEN NULL ELSE l.street END AS street,
    flag.flagged AND NOT {_HELD} AS names_person,
    CASE WHEN flag.flagged OR {_HELD} THEN NULL ELSE l.lat END AS lat,
    CASE WHEN flag.flagged OR {_HELD} THEN NULL ELSE l.lng END AS lng,
    CASE
        WHEN flag.flagged OR {_HELD} THEN 'approximate'
        ELSE l.coordinate_precision
    END AS coordinate_precision
FROM locations l
CROSS JOIN LATERAL (SELECT l.names_person AS flagged) flag
LEFT JOIN locations street_location
    ON flag.flagged
   AND NOT {_HELD}
   AND street_location.key = l.street
   AND street_location.kind NOT IN ('intersection', 'highway')
   AND strpos(street_location.name, ', ') = 0
   AND street_location.name !~ '^\\d'
   AND NOT street_location.names_person
   AND NOT (street_location.privacy_hold AND street_location.privacy_released_at IS NULL)
   AND EXISTS (
       SELECT 1 FROM location_spellings used
       WHERE used.location_id = street_location.id AND NOT used.names_person
   )
WHERE EXISTS (
    SELECT 1 FROM location_spellings s
    WHERE s.location_id = l.id AND NOT s.names_person
)
"""

# A raw text with no location, or one that names a person, joins nothing, so its entries
# publish no name and no pin.
_PUBLIC_LOG_ENTRIES = """
CREATE VIEW public_log_entries AS
SELECT
    le.id,
    le.case_number,
    le.source_url,
    le.log_date,
    le.reported_at,
    le.call_source,
    call_category(le.incident_type, le.call_source) AS category,
    COALESCE(itc.normalized_type, 'Other') AS incident_type,
    call_is_traffic(le.incident_type, le.call_source) AS is_traffic,
    le.disposition,
    le.officer,
    le.reference_number,
    le.dispatched_at,
    le.arrived_at,
    le.cleared_at,
    le.parse_error,
    pl.location_id,
    pl.normalized_address AS location
FROM log_entries le
LEFT JOIN incident_type_categories itc
    ON itc.raw_incident_type = le.incident_type
LEFT JOIN location_spellings spelling
    ON spelling.raw_address = le.location AND NOT spelling.names_person
LEFT JOIN public_locations pl
    ON pl.location_id = spelling.location_id
"""

# The views before this revision, for the downgrade.
_OLD_HELD = "(an.privacy_hold AND an.privacy_handled_at IS NULL)"

_OLD_PUBLIC_LOCATIONS = f"""
CREATE VIEW public_locations AS
SELECT
    an.raw_address,
    CASE
        WHEN {_OLD_HELD} THEN NULL
        WHEN flag.flagged THEN street_pin.normalized_address
        ELSE an.normalized_address
    END AS normalized_address,
    CASE
        WHEN {_OLD_HELD} THEN NULL
        WHEN flag.flagged THEN 'road'
        ELSE an.kind
    END AS kind,
    CASE WHEN {_OLD_HELD} THEN NULL ELSE an.street END AS street,
    flag.flagged AND NOT {_OLD_HELD} AS names_person,
    CASE WHEN flag.flagged OR {_OLD_HELD} THEN NULL ELSE an.lat END AS lat,
    CASE WHEN flag.flagged OR {_OLD_HELD} THEN NULL ELSE an.lng END AS lng,
    CASE
        WHEN flag.flagged OR {_OLD_HELD} THEN 'approximate'
        ELSE an.coordinate_precision
    END AS coordinate_precision
FROM address_normalizations an
CROSS JOIN LATERAL (
    SELECT an.names_person OR an.normalized_address IS NULL AS flagged
) flag
LEFT JOIN LATERAL (
    SELECT bare.normalized_address
    FROM address_normalizations bare
    WHERE flag.flagged
      AND NOT {_OLD_HELD}
      AND an.street IS NOT NULL
      AND bare.street = an.street
      AND bare.normalized_address IS NOT NULL
      AND bare.kind NOT IN ('intersection', 'highway')
      AND strpos(bare.normalized_address, ', ') = 0
      AND bare.normalized_address !~ '^\\d'
      AND NOT bare.names_person
      AND NOT (bare.privacy_hold AND bare.privacy_handled_at IS NULL)
    ORDER BY (
        SELECT COUNT(*)
        FROM log_entries calls
        JOIN address_normalizations spelling ON spelling.raw_address = calls.location
        WHERE spelling.normalized_address = bare.normalized_address
          AND calls.parse_error = false
    ) DESC, bare.normalized_address
    LIMIT 1
) street_pin ON true
"""

_OLD_TAIL = """
    le.disposition,
    le.officer,
    le.reference_number,
    le.dispatched_at,
    le.arrived_at,
    le.cleared_at,
    le.parse_error,
    le.location AS raw_location,
    pl.normalized_address AS location
FROM log_entries le
LEFT JOIN incident_type_categories itc
    ON itc.raw_incident_type = le.incident_type
LEFT JOIN public_locations pl
    ON pl.raw_address = le.location
"""

_OLD_HEAD = """
CREATE VIEW public_log_entries AS
SELECT
    le.id,
    le.case_number,
    le.source_url,
    le.log_date,
    le.reported_at,
    le.call_source,
    call_category(le.incident_type, le.call_source) AS category,
    COALESCE(itc.normalized_type, 'Other') AS incident_type,
"""

_OLD_LOG_ENTRIES = (
    _OLD_HEAD
    + "    call_is_traffic(le.incident_type, le.call_source) AS is_traffic,"
    + _OLD_TAIL
)


def _timestamps() -> list[sa.Column[Any]]:
    return [
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    ]


def _flag(name: str) -> sa.Column[Any]:
    return sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.false())


def _count(name: str) -> sa.Column[Any]:
    return sa.Column(name, sa.Integer(), nullable=False, server_default="0")


def _pin_checks(table: str) -> list[sa.CheckConstraint]:
    return [
        sa.CheckConstraint(
            "geocoded_via IN ('manual', 'nominatim', 'place_code', 'osm', 'research')",
            name=f"ck_{table}_geocoded_via",
        ),
        sa.CheckConstraint(
            "kind IN ('address', 'intersection', 'place', 'highway')",
            name=f"ck_{table}_kind",
        ),
        sa.CheckConstraint(
            "coordinate_precision IN ('exact', 'approximate')",
            name=f"ck_{table}_coordinate_precision",
        ),
    ]


def _text(*names: str) -> list[sa.Column[Any]]:
    return [sa.Column(name, sa.Text()) for name in names]


def _pin() -> list[sa.Column[Any]]:
    return [
        sa.Column("lat", sa.Float()),
        sa.Column("lng", sa.Float()),
        *_text(
            "kind",
            "street",
            "coordinate_precision",
            "geocoded_via",
            "osm_ref",
            "geocode_source_url",
            "geocode_query",
            "snapshot_checked",
            "notes",
        ),
        _count("geocode_attempts"),
    ]


def _provenance() -> list[sa.Column[Any]]:
    return [
        *_text("source", "prompt_version", "ai_call_id"),
        _flag("needs_review"),
        _count("failed_attempts"),
    ]


def upgrade() -> None:
    op.execute("DROP VIEW public_log_entries")
    op.execute("DROP VIEW public_locations")
    op.drop_table("address_normalizations")
    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.Text(), nullable=False, unique=True),
        sa.Column("name", sa.Text(), nullable=False),
        *_pin(),
        _flag("names_person"),
        sa.Column("names_person_set_by", sa.Text(), nullable=False),
        _flag("privacy_hold"),
        sa.Column("privacy_released_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        *_pin_checks("locations"),
        sa.CheckConstraint(
            "names_person_set_by IN ('rule', 'ai', 'person')",
            name="ck_locations_names_person_set_by",
        ),
    )
    op.create_table(
        "location_spellings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("raw_address", sa.Text(), nullable=False, unique=True),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id")),
        _flag("names_person"),
        *_provenance(),
        *_timestamps(),
        sa.CheckConstraint(
            "source IN ('rule', 'ai', 'human')", name="ck_location_spellings_source"
        ),
    )
    op.create_index(
        "idx_location_spellings_location_id", "location_spellings", ["location_id"]
    )
    op.execute(_PUBLIC_LOCATIONS)
    op.execute(_PUBLIC_LOG_ENTRIES)


def downgrade() -> None:
    op.execute("DROP VIEW public_log_entries")
    op.execute("DROP VIEW public_locations")
    op.drop_index("idx_location_spellings_location_id", table_name="location_spellings")
    op.drop_table("location_spellings")
    op.drop_table("locations")
    op.create_table(
        "address_normalizations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("raw_address", sa.Text(), nullable=False, unique=True),
        *_text("normalized_address", "place_code", "privacy_handled_text"),
        *_pin(),
        *_provenance(),
        _flag("names_person"),
        _flag("privacy_hold"),
        sa.Column("privacy_handled_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        *_pin_checks("address_normalizations"),
        sa.CheckConstraint(
            "source IN ('rule', 'ai', 'human')",
            name="ck_address_normalizations_source",
        ),
    )
    op.create_index(
        "idx_address_normalizations_place_code",
        "address_normalizations",
        ["place_code"],
    )
    op.execute(_OLD_PUBLIC_LOCATIONS)
    op.execute(_OLD_LOG_ENTRIES)
