from datetime import UTC, datetime

from postgres.models.incident_type_category import IncidentTypeCategory


def test_incident_type_category_fields():
    now = datetime.now(UTC)
    cat = IncidentTypeCategory(
        raw_incident_type="Telephone Harassment",
        normalized_type=None,
        created_at=now,
        updated_at=now,
    )
    assert cat.raw_incident_type == "Telephone Harassment"
    assert cat.normalized_type is None
