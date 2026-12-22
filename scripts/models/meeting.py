from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class BoardRecord(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    govinity_board_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    scraped_at: datetime


class MeetingRecord(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    govinity_meeting_id: str = Field(min_length=1)
    portal_url: str = Field(min_length=1)
    source: dict[str, Any]
    scraped_at: datetime
    board_ids: list[str] = Field(default_factory=list)
    title: str | None = None
    starts_at: datetime | None = None
    location: str | None = None
    status: str | None = None
    has_recording: bool = False
    has_transcript: bool = False
    documents_updated_at: datetime | None = None


class MeetingDocumentRecord(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    govinity_document_id: str = Field(min_length=1)
    source: dict[str, Any]
    scraped_at: datetime
    kind: str | None = None
    file_name: str | None = None
    content_type: str | None = None
    govinity_updated_at: datetime | None = None
    pages: list[dict[str, Any]] | None = None
    page_count: int | None = None
    pages_without_text: int | None = None
    sha256: str | None = None
    size_bytes: int | None = None
    archived: bool = False
