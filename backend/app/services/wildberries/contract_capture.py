from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

SENSITIVE_FIELD_NAMES = {
    "authorization",
    "cookie",
    "setcookie",
    "token",
    "accesstoken",
    "password",
    "secret",
    "sid",
    "tin",
    "inn",
    "sellerid",
    "supplierid",
    "accountid",
    "phone",
    "email",
}


def _normalized_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def sanitize_payload(value: Any, *, endpoint: str = "") -> Any:
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            normalized = _normalized_key(str(key))
            if normalized in SENSITIVE_FIELD_NAMES or (
                endpoint == "seller_info" and normalized in {"name", "trademark"}
            ):
                result[str(key)] = "[REDACTED]"
            else:
                result[str(key)] = sanitize_payload(item, endpoint=endpoint)
        return result
    if isinstance(value, list):
        return [sanitize_payload(item, endpoint=endpoint) for item in value]
    return value


def _schema_shape(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _schema_shape(item) for key, item in sorted(value.items())}
    if isinstance(value, list):
        shapes = {_canonical(_schema_shape(item)) for item in value}
        return [json.loads(item) for item in sorted(shapes)]
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    return "string"


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def schema_fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(_schema_shape(value)).encode()).hexdigest()


def anonymize_fixture(value: Any) -> Any:
    counters: dict[str, dict[str, int]] = {"nm": {}, "advert": {}, "generic": {}}

    def replace(item: Any, key: str = "") -> Any:
        if isinstance(item, Mapping):
            return {str(name): replace(data, str(name)) for name, data in item.items()}
        if isinstance(item, list):
            return [replace(data, key) for data in item]
        normalized = _normalized_key(key)
        if isinstance(item, int) and normalized in {"nmid", "nm"}:
            bucket, base = counters["nm"], 900_000_000
        elif isinstance(item, int) and normalized in {"advertid", "campaignid"}:
            bucket, base = counters["advert"], 800_000_000
        elif normalized in SENSITIVE_FIELD_NAMES:
            return "[REDACTED]"
        else:
            return item
        original = str(item)
        if original not in bucket:
            bucket[original] = base + len(bucket) + 1
        return bucket[original]

    return replace(sanitize_payload(value))
