from decimal import Decimal

from sqlalchemy import Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from postgres.base import Base


class TaxRate(Base):
    """Lebanon's property tax rate for one tax year, in dollars per $1,000 of assessed value."""

    __tablename__ = "tax_rates"

    # The tax year, which runs April 1 to March 31 and is named for the year it starts in.
    year: Mapped[int] = mapped_column(primary_key=True)
    municipal: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    county: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    local_school: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    state_school: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    # The city's equalization ratio in percent. The city prints none until the year is set.
    ratio: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
