from datetime import date

import pytest

from app.services.wildberries.sync import deduplicate, slice_date_range


def test_date_slicing_respects_official_window() -> None:
    windows = slice_date_range(date(2026, 1, 1), date(2026, 3, 15), 31)
    assert windows == [
        (date(2026, 1, 1), date(2026, 1, 31)),
        (date(2026, 2, 1), date(2026, 3, 3)),
        (date(2026, 3, 4), date(2026, 3, 15)),
    ]


def test_date_slice_rejects_reverse_range() -> None:
    with pytest.raises(ValueError):
        slice_date_range(date(2026, 2, 1), date(2026, 1, 1), 31)


def test_deduplicate_last_record_wins() -> None:
    rows = [{"id": 1, "value": "old"}, {"id": 1, "value": "new"}, {"id": 2}]
    assert deduplicate(rows, ("id",)) == [{"id": 1, "value": "new"}, {"id": 2}]
