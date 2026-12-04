from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from postgres.base import Base
from postgres.models.provenance import ProvenanceMixin, source_check

# A location with no point after this many geocode attempts is unplaced, and the geocode
# job stops looking it up.
MAX_GEOCODE_ATTEMPTS = 3


class Location(Base):
    """One place, however the log spells it. See `postgres.location_store` for how a name
    joins one."""

    __tablename__ = "locations"
    __table_args__ = (
        CheckConstraint(
            "geocoded_via IN ('manual', 'nominatim', 'place_code', 'osm', 'research')",
            name="ck_locations_geocoded_via",
        ),
        CheckConstraint(
            "kind IN ('address', 'intersection', 'place', 'highway')",
            name="ck_locations_kind",
        ),
        CheckConstraint(
            "coordinate_precision IN ('exact', 'approximate')",
            name="ck_locations_coordinate_precision",
        ),
        CheckConstraint(
            "names_person_set_by IN ('rule', 'ai', 'person')",
            name="ck_locations_names_person_set_by",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # The canonical form of the name.
    key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    # The first writer's spelling, or the last one a person typed.
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str | None] = mapped_column(Text)
    # The street from the street list, in canonical form.
    street: Mapped[str | None] = mapped_column(Text)
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    # `exact` for a matched address, place or intersection; `approximate` for a street
    # or highway matched without a point on it.
    coordinate_precision: Mapped[str | None] = mapped_column(Text)
    # How the coordinates were found.
    geocoded_via: Mapped[str | None] = mapped_column(Text)
    # The OpenStreetMap feature the pin came from, such as "way/123456", when found there.
    osm_ref: Mapped[str | None] = mapped_column(Text)
    # The page a `research` pin was found on.
    geocode_source_url: Mapped[str | None] = mapped_column(Text)
    geocode_query: Mapped[str | None] = mapped_column(Text)
    geocode_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # What a geocode retry last looked this location up with, whether it placed it or not.
    # The retries skip a location whose mark is what they would write now.
    snapshot_checked: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    # True when the place's own name names a person or describes one, which hides the place
    # everywhere. Rules and AI answers can only set it. A person can also clear it.
    names_person: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # Who the location's privacy answer belongs to. Once `person`, it stays.
    names_person_set_by: Mapped[str] = mapped_column(Text, nullable=False)
    # A location that names a person and is not clearly safe is held out of the public data
    # until a person releases it.
    privacy_hold: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    privacy_released_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class LocationSpelling(ProvenanceMixin, Base):
    """One raw location text from the log, and the place it is."""

    __tablename__ = "location_spellings"
    __table_args__ = (
        source_check("location_spellings"),
        Index("idx_location_spellings_location_id", "location_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    raw_address: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    # Null while the raw text waits for an answer.
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    # True when this text names a person or describes one. Its entries publish no location
    # and no pin, while the place stays public for its other spellings. Rules and AI
    # answers can only set it. A person can also clear it.
    names_person: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    location: Mapped[Location | None] = relationship(lazy="joined")
