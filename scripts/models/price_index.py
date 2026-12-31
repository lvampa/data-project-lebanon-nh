from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class PriceIndexRecord(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    series_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    year: int
    index_value: float = Field(gt=0)
    source_url: str = Field(min_length=1)
    released_on: date
    scraped_at: datetime
