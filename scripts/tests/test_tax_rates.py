from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from scripts.ingest.tax_rates import SEED_FILE, read_seed

HEADER = "year,municipal,county,local_school,state_school,total,ratio,source_url\n"


def seed(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "rates.csv"
    path.write_text(HEADER + "".join(row + "\n" for row in rows))
    return path


def test_a_row_is_read_with_its_ratio(tmp_path):
    path = seed(
        tmp_path, "2030,5.00,1.00,3.00,1.00,10.00,95.5,https://example.org/rates"
    )

    [record] = read_seed(path)

    assert record.year == 2030
    assert record.total == Decimal("10.00")
    assert record.ratio == Decimal("95.5")


def test_a_blank_ratio_is_none(tmp_path):
    path = seed(tmp_path, "2030,5.00,1.00,3.00,1.00,10.00,,https://example.org/rates")

    assert read_seed(path)[0].ratio is None


def test_parts_that_do_not_add_to_the_total_are_rejected(tmp_path):
    path = seed(tmp_path, "2030,5.00,1.00,3.00,1.00,11.00,,https://example.org/rates")

    with pytest.raises(ValidationError, match="add to"):
        read_seed(path)


def test_the_committed_seed_is_valid_one_row_per_year_with_a_source():
    records = read_seed(SEED_FILE)

    years = [record.year for record in records]
    assert years == sorted(set(years))
    assert all(record.source_url.startswith("https://") for record in records)
