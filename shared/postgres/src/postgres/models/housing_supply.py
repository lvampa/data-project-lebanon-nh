from datetime import datetime

from sqlalchemy import DateTime, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from postgres.base import Base


class HousingSupply(Base):
    """One figure from the NH OPD housing supply file, for one town, year and structure type."""

    __tablename__ = "housing_supply"
    __table_args__ = (
        UniqueConstraint(
            "cousub", "year", "measure", "structure", name="uq_housing_supply_figure"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # The 5-digit county subdivision code, unique in the state.
    cousub: Mapped[str] = mapped_column(Text, nullable=False)
    town: Mapped[str] = mapped_column(Text, nullable=False)
    county: Mapped[str] = mapped_column(Text, nullable=False)
    region: Mapped[str] = mapped_column(Text, nullable=False)
    region_name: Mapped[str] = mapped_column(Text, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    # units, permits, units_permit_method or units_acs.
    measure: Mapped[str] = mapped_column(Text, nullable=False)
    structure: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[int] = mapped_column(Integer, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
