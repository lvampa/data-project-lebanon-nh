from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from postgres.base import Base


class HousePriceIndex(Base):
    """One year of an FHFA annual House Price Index series.

    FHFA revises the whole series with each release, so a fetch replaces every row.
    """

    __tablename__ = "house_price_indexes"
    __table_args__ = (
        UniqueConstraint("series_id", "year", name="uq_house_price_series_year"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # "us", "nh", "vt", "me" or "lebanon_area".
    series_id: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    # Only the ratio of two years means anything.
    index_value: Mapped[float] = mapped_column(Float, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    # The "Last updated" date the file states.
    released_on: Mapped[date] = mapped_column(Date, nullable=False)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
