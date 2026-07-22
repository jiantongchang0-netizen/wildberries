from __future__ import annotations

from datetime import date, timedelta


def slice_date_range(date_from: date, date_to: date, max_days: int) -> list[tuple[date, date]]:
    if max_days < 1:
        raise ValueError("max_days must be positive")
    if date_to < date_from:
        raise ValueError("date_to must not be earlier than date_from")
    windows: list[tuple[date, date]] = []
    cursor = date_from
    while cursor <= date_to:
        end = min(cursor + timedelta(days=max_days - 1), date_to)
        windows.append((cursor, end))
        cursor = end + timedelta(days=1)
    return windows


def deduplicate(records: list[dict], key_fields: tuple[str, ...]) -> list[dict]:  # type: ignore[type-arg]
    output: dict[tuple[object, ...], dict] = {}  # type: ignore[type-arg]
    for record in records:
        key = tuple(record.get(field) for field in key_fields)
        output[key] = record
    return list(output.values())
