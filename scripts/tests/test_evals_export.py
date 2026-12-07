"""`ai-eval-cases`, on the real test database and a tiny map. Text here is made up;
"Qxname" stands for a real surname."""

from datetime import date, datetime

import pytest
from locations.osm import Feature, Road, Snapshot
from postgres.models.incident_type_category import IncidentTypeCategory
from postgres.models.log_entry import LogEntry
from postgres_testing.location_rows import add_row

from scripts.evals import labels
from scripts.evals.normalize import (
    load_incident_types,
    load_locations,
    load_place_matches,
)

NOW = datetime(2026, 12, 7)
LAT, LNG = 43.64, -72.25


@pytest.fixture
def export_dir(tmp_path, monkeypatch):
    market = Feature(
        "way/1", "Example Market", "10", "Sample Avenue", "shop=yes", True, LAT, LNG
    )
    road = Road(
        "way/9", "Sample Avenue", (1, 2), ((LAT, LNG - 0.001), (LAT, LNG + 0.001))
    )
    snapshot_dir = tmp_path / "osm"
    snapshot_dir.mkdir()
    snapshot = Snapshot("2026-12-07", [market], [road])
    (snapshot_dir / "snapshot-2026-12-07.json").write_text(snapshot.to_json())
    monkeypatch.setattr(labels, "SNAPSHOT_DIR", snapshot_dir)
    monkeypatch.setattr(labels, "EXPORT_DIR", tmp_path / "eval-cases")
    return tmp_path / "eval-cases"


def add_pin(session, name: str, **columns) -> None:
    pin = {
        "kind": "place",
        "street": "SAMPLE AVE",
        "lat": LAT,
        "lng": LNG,
        "geocoded_via": "manual",
    }
    add_row(session, name.upper(), name=name, **pin | columns)


def add_code(session, code: str, entries: int, source: str = "human") -> None:
    session.add(
        IncidentTypeCategory(
            raw_incident_type=code,
            normalized_type=f"Name of {code}",
            source=source,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    for number in range(entries):
        session.add(
            LogEntry(
                source_url="https://example.com/log.pdf",
                case_number=f"{code}-{number}",
                log_date=date(2026, 12, 1),
                incident_type=code,
                created_at=NOW,
                updated_at=NOW,
            )
        )
    session.commit()


def test_export_takes_a_safe_pin_and_leaves_out_the_rest(
    db_session, export_dir, capsys
):
    add_pin(db_session, "Example Market, 10 Sample Ave")
    add_pin(db_session, "Example Market Rear, Sample Ave", spelling_names_person=True)
    add_pin(db_session, "Example Market Lobby, Sample Ave", names_person=True)
    add_pin(db_session, "Example Market House, Sample Ave")
    add_pin(db_session, "Qxname, Sample Ave")
    add_pin(db_session, "Example Market Front, Sample Ave", geocoded_via="osm")
    add_pin(db_session, "Example Market Floor, Sample Ave", privacy_hold=True)

    assert labels.main(["export"]) == 0

    cases = load_place_matches(export_dir / "place_match").cases
    pins = [case for case in cases if str(case.name).startswith("pin-")]
    assert [(p.name, p.inputs.log_name) for p in pins] == [("pin-1", "Example Market")]
    assert pins[0].inputs.street == "SAMPLE AVE"
    assert pins[0].metadata is not None and pins[0].metadata.ref == "way/1"
    assert labels.check_cases(export_dir) == []
    printed = capsys.readouterr().out
    # The flagged and held locations and the map pin are not read at all.
    assert "1 pins used, 2 left out." in printed
    assert "Example Market" not in printed
    written = " ".join(path.read_text() for path in export_dir.rglob("*.json"))
    assert "Qxname" not in written


def test_export_takes_a_persons_incident_type_names_for_common_codes(
    db_session, export_dir
):
    add_code(db_session, "COMMON", entries=5)
    add_code(db_session, "RARE", entries=4)
    add_code(db_session, "GUESSED", entries=5, source="ai")

    assert labels.main(["export"]) == 0

    [case] = load_incident_types(export_dir / "incident_type").cases
    assert case.name == "human-1"
    assert case.inputs.raw_values == ["COMMON"]
    assert case.inputs.names_in_use == ["Name of COMMON"]


def test_export_leaves_out_a_code_that_may_describe_a_person(
    db_session, export_dir, capsys
):
    add_code(db_session, "SAMPLE CODE", entries=5)
    add_code(db_session, "99 YO SAMPLE", entries=5)
    add_code(db_session, "CHILD SAMPLE", entries=5)
    add_code(db_session, "SAMPLE FEMALE", entries=5)
    add_code(db_session, "JUVENILE SAMPLE", entries=5)

    assert labels.main(["export"]) == 0

    [case] = load_incident_types(export_dir / "incident_type").cases
    assert case.inputs.raw_values == ["SAMPLE CODE"]
    assert case.inputs.names_in_use == ["Name of SAMPLE CODE"]
    printed = capsys.readouterr().out
    assert "4 incident types left out." in printed
    assert "SAMPLE" not in printed


def test_check_refuses_a_code_that_may_describe_a_person(tmp_path):
    (tmp_path / "incident_type").mkdir()
    (tmp_path / "incident_type" / "human-1.json").write_text(
        '{"name": "human-1", "items": [{"raw": "SAMPLE CODE"}, {"raw": "SAMPLE 99"},'
        ' {"raw": "SAMPLE CHILD"}]}'
    )

    assert labels.check_cases(tmp_path) == [
        "incident_type/human-1.json: items[1].raw: word 2",
        "incident_type/human-1.json: items[2].raw: word 2",
    ]


def test_the_exported_templates_load_and_meet_the_location_minimums(
    db_session, export_dir
):
    assert labels.main(["export"]) == 0

    raws = [
        raw
        for case in load_locations(export_dir / "location").cases
        for raw in case.inputs.raw_values
    ]
    assert len(raws) == len(set(raws))
    assert labels.gate_shortfalls("normalize-location", export_dir) == []
    # Templates alone are short of 20 place matches; pins make up the rest.
    assert labels.gate_shortfalls("normalize-place-match", export_dir) == [
        "items: 15 of 20"
    ]


def test_a_second_export_drops_the_files_of_the_first(db_session, export_dir):
    add_code(db_session, "COMMON", entries=5)
    assert labels.main(["export"]) == 0
    stale = export_dir / "place_match" / "pin-9.json"
    stale.write_text("{}")

    assert labels.main(["export"]) == 0

    assert not stale.exists()


def test_check_exits_one_and_names_the_field_without_the_word(
    tmp_path, monkeypatch, capsys
):
    (tmp_path / "location").mkdir()
    (tmp_path / "location" / "bad.json").write_text(
        '{"name": "template-1", "items": [{"raw": "QXNAME"}], "qxname": 1}'
    )
    monkeypatch.setattr(labels, "CASES_DIR", tmp_path)

    assert labels.main(["check"]) == 1

    printed = capsys.readouterr().out
    assert "location/bad.json: items[0].raw: word 1" in printed
    assert "location/bad.json: case: unknown field" in printed
    assert "qxname" not in printed.lower()
