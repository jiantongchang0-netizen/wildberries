from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.services.wildberries.contract_capture import anonymize_fixture


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an anonymous fixture from a capture")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    source = args.input.resolve()
    destination = args.output or source.with_suffix(".fixture.json")
    data = json.loads(source.read_text(encoding="utf-8"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(anonymize_fixture(data), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Anonymous fixture: {destination.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
