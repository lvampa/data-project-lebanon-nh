from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class HousingSupplyRecord(BaseModel):
    """One figure from the NH OPD housing supply file."""

    model_config = ConfigDict(str_strip_whitespace=True)

    cousub: str = Field(min_length=1)
    town: str = Field(min_length=1)
    county: str = Field(min_length=1)
    region: str = Field(min_length=1)
    region_name: str = Field(min_length=1)
    year: int
    measure: str = Field(min_length=1)
    structure: str = Field(min_length=1)
    value: int
    source_url: str = Field(min_length=1)
    scraped_at: datetime


class BuildingPermitRecord(BaseModel):
    """One place and period from a Census Building Permits Survey file.

    A month of 0 is an annual file. The `rep_` fields count only what the place reported,
    and the plain fields add the Census's estimate for what it did not.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    year: int
    month: int = Field(ge=0, le=12)
    state_code: str = Field(min_length=1)
    place_id: str = Field(min_length=1)
    county_code: str | None
    census_place_code: str | None
    fips_place_code: str | None
    fips_mcd_code: str | None
    place_name: str = Field(min_length=1)
    population: int | None
    csa_code: str | None
    cbsa_code: str | None
    footnote_code: str | None
    central_city: str | None
    zip_code: str | None
    region_code: str | None
    division_code: str | None
    months_reported: int | None = None
    source_code: int | None = None
    bldgs_1: int | None = None
    units_1: int | None = None
    value_1: int | None = None
    bldgs_2: int | None = None
    units_2: int | None = None
    value_2: int | None = None
    bldgs_3_4: int | None = None
    units_3_4: int | None = None
    value_3_4: int | None = None
    bldgs_5_plus: int | None = None
    units_5_plus: int | None = None
    value_5_plus: int | None = None
    rep_bldgs_1: int | None = None
    rep_units_1: int | None = None
    rep_value_1: int | None = None
    rep_bldgs_2: int | None = None
    rep_units_2: int | None = None
    rep_value_2: int | None = None
    rep_bldgs_3_4: int | None = None
    rep_units_3_4: int | None = None
    rep_value_3_4: int | None = None
    rep_bldgs_5_plus: int | None = None
    rep_units_5_plus: int | None = None
    rep_value_5_plus: int | None = None
    source_url: str = Field(min_length=1)
    scraped_at: datetime
