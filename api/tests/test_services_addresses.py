from unittest.mock import MagicMock

from api.deps import NormalizationFilter, Paging
from api.services import addresses
from api.tests.sql import compile_pg, executed_stmt


def test_list_addresses_joins_normalizations_and_pages():
    db = MagicMock()
    db.scalar.return_value = 1
    db.execute.return_value.all.return_value = [
        MagicMock(
            location="TIMBERWOOD DR",
            count=5,
            normalized_address=None,
            kind=None,
            source=None,
            needs_review=None,
            names_person=None,
            lat=None,
            lng=None,
        )
    ]

    page = addresses.list_addresses(
        db, Paging(page=3, per_page=25), NormalizationFilter(None, None, None)
    )

    assert page.total == 1
    assert page.items[0].raw_address == "TIMBERWOOD DR"
    assert page.items[0].is_normalized is False
    compiled = compile_pg(executed_stmt(db))
    assert "LEFT OUTER JOIN location_spellings" in str(compiled)
    assert "ORDER BY count(*) DESC, log_entries.location" in str(compiled)
    assert compiled.params["param_1"] == 25
    assert compiled.params["param_2"] == 50
