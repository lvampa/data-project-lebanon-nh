from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PopulationRecord(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    geoid: str = Field(min_length=1)
    name: str = Field(min_length=1)
    year: int
    population: int = Field(gt=0)
    vintage: int
    estimates_base: int
    source_url: str = Field(min_length=1)
    scraped_at: datetime
