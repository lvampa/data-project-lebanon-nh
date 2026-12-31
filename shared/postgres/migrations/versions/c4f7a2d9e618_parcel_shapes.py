"""parcel outlines from the NH Parcel Mosaic, and the views that match them to parcels

`parcel_shape_matches` says how each property matches a shape, and is the one place the
parent rule lives: a unit is drawn by its map/lot's shape only when that lot is no parcel
or has the same owner, and the unit has an owner name. `public_parcel_shapes` leaves out
the rest, so another owner's lot is never published as this owner's land. Owners compare as report-gen's `owner_key` does.

Plain schema change. The table starts empty and the `parcel-shapes` job fills it.

Revision ID: c4f7a2d9e618
Revises: b6c1e9f4a2d7
Create Date: 2026-12-30
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c4f7a2d9e618"
down_revision = "b6c1e9f4a2d7"
branch_labels = None
depends_on = None

_MATCHES = r"""
CREATE VIEW parcel_shape_matches AS
WITH keyed AS (
    SELECT mblu,
           nullif(upper(btrim(regexp_replace(owner, '\s+', ' ', 'g'))), '') AS owner_key,
           split_part(mblu, '/', 1) || '/' || split_part(mblu, '/', 2) || '///' AS parent_mblu
    FROM properties
)
SELECT k.mblu,
       CASE
           WHEN own.mblu IS NOT NULL THEN 'own'
           WHEN parent.mblu IS NULL THEN 'none'
           WHEN k.owner_key IS NOT NULL
                AND (lot.mblu IS NULL OR lot.owner_key = k.owner_key) THEN 'parent'
           ELSE 'other_owner'
       END AS match,
       COALESCE(own.mblu, parent.mblu) AS shape_mblu
FROM keyed k
LEFT JOIN parcel_shapes own ON own.mblu = k.mblu
LEFT JOIN parcel_shapes parent ON own.mblu IS NULL AND parent.mblu = k.parent_mblu
LEFT JOIN keyed lot ON lot.mblu = k.parent_mblu AND lot.mblu <> k.mblu
"""

_PUBLIC_SHAPES = """
CREATE VIEW public_parcel_shapes AS
SELECT m.mblu, m.shape_mblu, s.shape, s.fetched_at
FROM parcel_shape_matches m
JOIN parcel_shapes s ON s.mblu = m.shape_mblu
WHERE m.match IN ('own', 'parent')
"""


def upgrade() -> None:
    op.create_table(
        "parcel_shapes",
        sa.Column("mblu", sa.Text(), nullable=False),
        sa.Column("shape", postgresql.JSONB(), nullable=False),
        sa.Column("features", sa.Integer(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("mblu"),
    )
    op.execute(_MATCHES)
    op.execute(_PUBLIC_SHAPES)


def downgrade() -> None:
    op.execute("DROP VIEW public_parcel_shapes")
    op.execute("DROP VIEW parcel_shape_matches")
    op.drop_table("parcel_shapes")
