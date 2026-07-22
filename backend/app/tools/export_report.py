from __future__ import annotations

import argparse
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from app.db.session import SessionLocal
from app.services.exports.report import build_csv, build_excel


def main() -> int:
    parser = argparse.ArgumentParser(description="Export reports directly from the configured DB")
    parser.add_argument("--date-from", type=date.fromisoformat)
    parser.add_argument("--date-to", type=date.fromisoformat)
    parser.add_argument("--output-dir", type=Path, default=Path("../outputs"))
    args = parser.parse_args()
    end = args.date_to or datetime.now(UTC).date()
    start = args.date_from or end - timedelta(days=29)
    if end < start or (end - start).days > 365:
        raise SystemExit("Date range must be ordered and at most 365 days")
    directory = args.output_dir.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    stem = f"wb-ad-intelligence_{start}_{end}"
    with SessionLocal() as db:
        excel = build_excel(db, start, end)
        csv_data = build_csv(db, start, end)
    excel_path = directory / f"{stem}.xlsx"
    csv_path = directory / f"{stem}.csv"
    excel_path.write_bytes(excel)
    csv_path.write_bytes(csv_data)
    print(f"Excel: {excel_path}")
    print(f"CSV: {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
