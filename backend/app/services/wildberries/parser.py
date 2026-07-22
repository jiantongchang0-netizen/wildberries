from __future__ import annotations

import re
from urllib.parse import urlsplit

from app.schemas.api import ParsedProduct

NM_ID_RE = re.compile(r"^[1-9]\d{4,14}$")
CATALOG_PATH_RE = re.compile(r"(?:^|/)catalog/([1-9]\d{4,14})(?:/|$)", re.IGNORECASE)
ALLOWED_HOSTS = {"wildberries.ru", "www.wildberries.ru", "m.wildberries.ru", "wb.ru"}


def _allowed_host(host: str | None) -> bool:
    if not host:
        return False
    normalized = host.lower().rstrip(".")
    return normalized in ALLOWED_HOSTS or normalized.endswith(".wildberries.ru")


def parse_product_input(raw: str) -> ParsedProduct:
    value = raw.strip()
    if not value:
        return ParsedProduct(input=raw, is_valid=False, reason="输入为空")
    if NM_ID_RE.fullmatch(value):
        nm_id = int(value)
        return ParsedProduct(
            input=raw,
            is_valid=True,
            nm_id=nm_id,
            normalized_url=f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
        )
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ParsedProduct(input=raw, is_valid=False, reason="URL 格式无效")
    if parsed.scheme not in {"http", "https"}:
        return ParsedProduct(input=raw, is_valid=False, reason="仅支持 HTTP/HTTPS URL")
    if parsed.username or parsed.password or parsed.port not in {None, 80, 443}:
        return ParsedProduct(input=raw, is_valid=False, reason="URL 包含不允许的认证信息或端口")
    if not _allowed_host(parsed.hostname):
        return ParsedProduct(input=raw, is_valid=False, reason="不是受支持的 Wildberries 域名")
    match = CATALOG_PATH_RE.search(parsed.path.rstrip("/") + "/")
    if not match:
        return ParsedProduct(input=raw, is_valid=False, reason="URL 中缺少可识别的 nmId")
    nm_id = int(match.group(1))
    return ParsedProduct(
        input=raw,
        is_valid=True,
        nm_id=nm_id,
        normalized_url=f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
    )


def parse_many(inputs: list[str]) -> list[ParsedProduct]:
    seen: set[int] = set()
    results: list[ParsedProduct] = []
    for raw in inputs:
        parsed = parse_product_input(raw)
        if parsed.nm_id is not None and parsed.nm_id in seen:
            parsed.duplicate = True
            parsed.reason = "本批次中重复的 nmId"
        elif parsed.nm_id is not None:
            seen.add(parsed.nm_id)
        results.append(parsed)
    return results
