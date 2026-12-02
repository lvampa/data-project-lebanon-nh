"""Settings for jobs in this package that need a secret of their own."""

from functools import cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings


class CensusSettings(BaseSettings):
    # The alias carries the full variable name so a missing key is reported as
    # CENSUS_API_KEY. The key has no default on purpose.
    api_key: SecretStr = Field(validation_alias="CENSUS_API_KEY")

    @field_validator("api_key")
    @classmethod
    def not_blank(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("CENSUS_API_KEY is empty")
        return value


@cache
def get_census_settings() -> CensusSettings:
    return CensusSettings()
