from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from scripts.scrape.parcel_geometry import MultiPolygon


class ParcelShapeRecord(BaseModel):
    """One parcel's outline from the NH Parcel Mosaic, keyed by its MBLU."""

    model_config = ConfigDict(allow_inf_nan=False)

    mblu: str = Field(min_length=1)
    shape: MultiPolygon
    features: int = Field(ge=1)
    fetched_at: datetime
