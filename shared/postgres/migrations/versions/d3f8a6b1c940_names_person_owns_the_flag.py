"""publish a hand-fixed location by its own flag, not by who fixed it

The view treated every `human` row as naming a person, because no hand edit stated whether
it did, so every hand-fixed location lost its own pin. The admin API now has to state it,
and the view reads only `names_person`. Rows a person already owns are flagged first, so
nothing that was hidden becomes public by this migration. A held row can no longer name a
street either.

Revision ID: d3f8a6b1c940
Revises: c1a7d9e3f254
Create Date: 2026-12-03

"""

from alembic import op

revision = "d3f8a6b1c940"
down_revision = "c1a7d9e3f254"
branch_labels = None
depends_on = None

_HELD = "(an.privacy_hold AND an.privacy_handled_at IS NULL)"

_PUBLIC_LOCATIONS = f"""
CREATE OR REPLACE VIEW public_locations AS
SELECT
    an.raw_address,
    CASE
        WHEN {_HELD} THEN NULL
        WHEN flag.flagged THEN street_pin.normalized_address
        ELSE an.normalized_address
    END AS normalized_address,
    CASE
        WHEN {_HELD} THEN NULL
        WHEN flag.flagged THEN 'road'
        ELSE an.kind
    END AS kind,
    CASE WHEN {_HELD} THEN NULL ELSE an.street END AS street,
    flag.flagged AND NOT {_HELD} AS names_person,
    CASE WHEN flag.flagged OR {_HELD} THEN NULL ELSE an.lat END AS lat,
    CASE WHEN flag.flagged OR {_HELD} THEN NULL ELSE an.lng END AS lng,
    CASE
        WHEN flag.flagged OR {_HELD} THEN 'approximate'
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
      AND NOT {_HELD}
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

# The definition before this revision, for the downgrade.
_OLD_PUBLIC_LOCATIONS = f"""
CREATE OR REPLACE VIEW public_locations AS
SELECT
    an.raw_address,
    CASE
        WHEN {_HELD} THEN NULL
        WHEN flag.flagged THEN street_pin.normalized_address
        ELSE an.normalized_address
    END AS normalized_address,
    CASE
        WHEN {_HELD} THEN NULL
        WHEN flag.flagged THEN 'road'
        ELSE an.kind
    END AS kind,
    CASE WHEN {_HELD} THEN NULL ELSE an.street END AS street,
    flag.flagged AND NOT {_HELD} AS names_person,
    CASE WHEN flag.flagged OR {_HELD} THEN NULL ELSE an.lat END AS lat,
    CASE WHEN flag.flagged OR {_HELD} THEN NULL ELSE an.lng END AS lng,
    CASE
        WHEN flag.flagged OR {_HELD} THEN 'approximate'
        ELSE an.coordinate_precision
    END AS coordinate_precision
FROM address_normalizations an
CROSS JOIN LATERAL (
    SELECT an.names_person
        OR an.source IS NOT DISTINCT FROM 'human'
        OR an.normalized_address IS NULL AS flagged
) flag
LEFT JOIN LATERAL (
    SELECT bare.normalized_address
    FROM address_normalizations bare
    WHERE flag.flagged
      AND NOT {_HELD}
      AND an.street IS NOT NULL
      AND bare.street = an.street
      AND bare.normalized_address IS NOT NULL
      AND bare.kind NOT IN ('intersection', 'highway')
      AND strpos(bare.normalized_address, ', ') = 0
      AND bare.normalized_address !~ '^\\d'
      AND NOT bare.names_person
      AND bare.source IS DISTINCT FROM 'human'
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


def upgrade() -> None:
    op.execute(
        "UPDATE address_normalizations SET names_person = true WHERE source = 'human'"
    )
    op.execute(_PUBLIC_LOCATIONS)


def downgrade() -> None:
    op.execute(_OLD_PUBLIC_LOCATIONS)
