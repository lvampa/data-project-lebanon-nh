from datetime import datetime

from sqlalchemy import DateTime, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from postgres.base import Base


class PopulationEstimate(Base):
    """A Census estimate for July 1 of one year, from one vintage."""

    __tablename__ = "population_estimates"
    __table_args__ = (
        UniqueConstraint("geoid", "year", "vintage", name="uq_population_geoid_year"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # State and county or place code, such as "3341300" for Lebanon city.
    geoid: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    population: Mapped[int] = mapped_column(Integer, nullable=False)
    # The year the Census published the estimate, and the census it is counted from.
    # A series that crosses a change of base shows growth that did not happen.
    vintage: Mapped[int] = mapped_column(Integer, nullable=False)
    estimates_base: Mapped[int] = mapped_column(Integer, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
