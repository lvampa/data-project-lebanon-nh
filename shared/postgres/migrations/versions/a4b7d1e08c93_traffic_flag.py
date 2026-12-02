"""add call_is_traffic, and stop the public view exposing the log's own call type

A crash or a parking problem in a lot counts toward the place, and also shows as traffic.
`call_is_traffic` is true for the traffic category and for any type that starts `MVA` or
`Parking`. The category stays single, so category counts still add up.

`public_log_entries` works the flag out from the log's own type and then stops exposing that
type, so no export query can read the text. The tables keep it.

Revision ID: a4b7d1e08c93
Revises: m3n4o5p6q7r8
Create Date: 2026-12-01 12:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "a4b7d1e08c93"
down_revision: str | Sequence[str] | None = "m3n4o5p6q7r8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FUNCTION = """
CREATE FUNCTION call_is_traffic(incident_type text, call_source text) RETURNS boolean
LANGUAGE sql IMMUTABLE AS $$
    SELECT call_category(incident_type, call_source) = 'traffic'
        OR COALESCE(incident_type ILIKE ANY (ARRAY['MVA%', 'Parking%']), false)
$$
"""

_VIEW_TAIL = """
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

_HEAD = """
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

_NEW_VIEW = (
    _HEAD
    + "    call_is_traffic(le.incident_type, le.call_source) AS is_traffic,"
    + _VIEW_TAIL
)
_OLD_VIEW = _HEAD + "    le.incident_type AS raw_incident_type," + _VIEW_TAIL


def upgrade() -> None:
    op.execute(_FUNCTION)
    op.execute("DROP VIEW public_log_entries")
    op.execute(_NEW_VIEW)


def downgrade() -> None:
    op.execute("DROP VIEW public_log_entries")
    op.execute(_OLD_VIEW)
    op.execute("DROP FUNCTION call_is_traffic(text, text)")
