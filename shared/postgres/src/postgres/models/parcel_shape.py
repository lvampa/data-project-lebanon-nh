from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from postgres.base import Base


class ParcelShape(Base):
    """One parcel outline from the NH Parcel Mosaic. Each run replaces the table."""

    __tablename__ = "parcel_shapes"

    mblu: Mapped[str] = mapped_column(Text, primary_key=True)
    # MultiPolygon coordinates in (lng, lat), simplified to about 1 m.
    shape: Mapped[list[Any]] = mapped_column(JSONB, nullable=False)
    # Mosaic features merged into this row.
    features: Mapped[int] = mapped_column(Integer, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
