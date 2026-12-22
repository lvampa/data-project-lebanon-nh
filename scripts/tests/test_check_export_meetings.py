"""The export checks on meetings.json."""

import json
from pathlib import Path

import pytest

from scripts.check_export import check_links, check_meetings

URL = "https://public.govinity.com/portal/lebanonnh/meetings/meeting-1"


def meetings_file(**meeting_changes: object) -> dict[str, object]:
    meeting: dict[str, object] = {
        "id": 1,
        "title": None,
        "starts_at": "2026-12-28T18:30:00",
        "boards": ["planning-board"],
        "location": None,
        "status": "Scheduled",
        "url": URL,
        "has_agenda": True,
        "has_minutes": False,
        "has_recording": False,
        "has_transcript": False,
    }
    meeting.update(meeting_changes)
    return {
        "generated_at": "2026-12-22T06:00:00",
        "boards": [
            {
                "name": "Planning Board",
                "slug": "planning-board",
                "held_by_year": {"2025": 22},
                "last_held": "2026-12-08",
            }
        ],
        "meetings": [meeting],
    }


def write(export: Path, data: object) -> None:
    (export / "meetings.json").write_text(json.dumps(data))


def test_a_meetings_file_with_only_public_fields_passes(tmp_path: Path):
    write(tmp_path, meetings_file())

    assert check_meetings(tmp_path) == []


@pytest.mark.parametrize(
    "key",
    ["text", "pages", "file_name", "transcript_text", "applicant", "applicant_name"],
)
def test_a_key_that_could_carry_private_words_fails_without_printing_its_value(
    tmp_path: Path, key: str
):
    write(tmp_path, meetings_file(**{key: "ZZ Placeholder Resident"}))

    problems = check_meetings(tmp_path)

    assert problems
    assert "ZZ Placeholder Resident" not in " ".join(problems)


def test_a_link_to_the_govinity_portal_passes(tmp_path: Path):
    write(tmp_path, meetings_file())

    assert check_links(tmp_path) == []


def test_a_signed_download_url_fails_the_link_check(tmp_path: Path):
    write(tmp_path, meetings_file(url="https://files.example.com/doc-1?signature=x"))

    assert check_links(tmp_path) != []
