from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from postgres.base import Base


class BuildingPermit(Base):
    """One place and period of the Census Building Permits Survey.

    A month of 0 is an annual file. The `rep_` columns count only what the place reported,
    and the plain columns add the Census's estimate for what it did not.
    """

    __tablename__ = "building_permits"
    __table_args__ = (
        UniqueConstraint(
            "year", "month", "state_code", "place_id", name="uq_building_permits_place"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    state_code: Mapped[str] = mapped_column(Text, nullable=False)
    # The survey's 6-digit permit-office ID, unique within a state and period.
    place_id: Mapped[str] = mapped_column(Text, nullable=False)
    county_code: Mapped[str | None] = mapped_column(Text)
    census_place_code: Mapped[str | None] = mapped_column(Text)
    fips_place_code: Mapped[str | None] = mapped_column(Text)
    fips_mcd_code: Mapped[str | None] = mapped_column(Text)
    place_name: Mapped[str] = mapped_column(Text, nullable=False)
    population: Mapped[int | None] = mapped_column(Integer)
    csa_code: Mapped[str | None] = mapped_column(Text)
    cbsa_code: Mapped[str | None] = mapped_column(Text)
    footnote_code: Mapped[str | None] = mapped_column(Text)
    central_city: Mapped[str | None] = mapped_column(Text)
    zip_code: Mapped[str | None] = mapped_column(Text)
    region_code: Mapped[str | None] = mapped_column(Text)
    division_code: Mapped[str | None] = mapped_column(Text)
    months_reported: Mapped[int | None] = mapped_column(Integer)
    source_code: Mapped[int | None] = mapped_column(Integer)
    bldgs_1: Mapped[int | None] = mapped_column(Integer)
    units_1: Mapped[int | None] = mapped_column(Integer)
    value_1: Mapped[int | None] = mapped_column(BigInteger)
    bldgs_2: Mapped[int | None] = mapped_column(Integer)
    units_2: Mapped[int | None] = mapped_column(Integer)
    value_2: Mapped[int | None] = mapped_column(BigInteger)
    bldgs_3_4: Mapped[int | None] = mapped_column(Integer)
    units_3_4: Mapped[int | None] = mapped_column(Integer)
    value_3_4: Mapped[int | None] = mapped_column(BigInteger)
    bldgs_5_plus: Mapped[int | None] = mapped_column(Integer)
    units_5_plus: Mapped[int | None] = mapped_column(Integer)
    value_5_plus: Mapped[int | None] = mapped_column(BigInteger)
    rep_bldgs_1: Mapped[int | None] = mapped_column(Integer)
    rep_units_1: Mapped[int | None] = mapped_column(Integer)
    rep_value_1: Mapped[int | None] = mapped_column(BigInteger)
    rep_bldgs_2: Mapped[int | None] = mapped_column(Integer)
    rep_units_2: Mapped[int | None] = mapped_column(Integer)
    rep_value_2: Mapped[int | None] = mapped_column(BigInteger)
    rep_bldgs_3_4: Mapped[int | None] = mapped_column(Integer)
    rep_units_3_4: Mapped[int | None] = mapped_column(Integer)
    rep_value_3_4: Mapped[int | None] = mapped_column(BigInteger)
    rep_bldgs_5_plus: Mapped[int | None] = mapped_column(Integer)
    rep_units_5_plus: Mapped[int | None] = mapped_column(Integer)
    rep_value_5_plus: Mapped[int | None] = mapped_column(BigInteger)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
