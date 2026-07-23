from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import mask_secret
from app.models import (
    BrowserDevice,
    BrowserPairingCode,
    Product,
    ProductSnapshot,
    SearchPositionObservation,
)
from app.schemas.api import (
    BrowserObservationCommitOut,
    BrowserObservationPayload,
    BrowserObservationPreviewOut,
    BrowserPairingCodeOut,
    BrowserPairOut,
)

DATA_SOURCE = "manual_browser_capture"
COLLECTOR_VERSION = "chrome-extension-v1"
DEVICE_PERMISSIONS = [
    "browser_observation:preview",
    "browser_observation:commit",
    "browser_observation:product_read",
]

PRODUCT_FIELDS = {
    "nm_id",
    "title",
    "brand",
    "seller_name",
    "current_price",
    "original_price",
    "discount_percent",
    "rating",
    "review_count",
    "availability_status",
    "delivery_text",
    "promotion_labels",
    "main_image_url",
    "region",
    "notes",
}
SEARCH_FIELDS = {
    "target_nm_id",
    "keyword",
    "region",
    "page_number",
    "organic_position",
    "sponsored_detected",
    "sponsored_position",
    "confidence",
}
PRODUCT_URL_RE = re.compile(r"/catalog/(\d+)/detail\.aspx(?:/|$)", re.IGNORECASE)


class BrowserObservationError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("；".join(errors))
        self.errors = errors


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _hash_secret(value: str, settings: Settings, *, scope: str) -> str:
    return hmac.new(
        settings.app_secret_key.encode(),
        f"{scope}:{value}".encode(),
        hashlib.sha256,
    ).hexdigest()


def hash_browser_device_token(token: str, settings: Settings) -> str:
    return _hash_secret(token, settings, scope="browser-device")


def _normalize_pairing_code(code: str) -> str:
    compact = re.sub(r"[^A-Z0-9]", "", code.upper())
    if len(compact) != 8:
        raise BrowserObservationError(["配对码格式不正确"])
    return compact


def create_pairing_code(
    db: Session, settings: Settings, *, created_by: str
) -> BrowserPairingCodeOut:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    compact = "".join(secrets.choice(alphabet) for _ in range(8))
    display = f"{compact[:4]}-{compact[4:]}"
    now = _now()
    expires_at = now + timedelta(seconds=settings.browser_pairing_code_ttl_seconds)
    for old in db.scalars(
        select(BrowserPairingCode).where(
            BrowserPairingCode.created_by == created_by,
            BrowserPairingCode.used_at.is_(None),
            BrowserPairingCode.revoked_at.is_(None),
        )
    ):
        old.revoked_at = now
    db.add(
        BrowserPairingCode(
            code_hash=_hash_secret(compact, settings, scope="browser-pairing"),
            created_by=created_by,
            expires_at=expires_at,
        )
    )
    db.commit()
    return BrowserPairingCodeOut(
        pairing_code=display,
        expires_at=expires_at,
        expires_in=settings.browser_pairing_code_ttl_seconds,
    )


def pair_browser_device(
    db: Session, settings: Settings, *, pairing_code: str, device_name: str
) -> tuple[BrowserDevice, BrowserPairOut]:
    compact = _normalize_pairing_code(pairing_code)
    code_hash = _hash_secret(compact, settings, scope="browser-pairing")
    record = db.scalar(select(BrowserPairingCode).where(BrowserPairingCode.code_hash == code_hash))
    now = _now()
    if (
        record is None
        or record.used_at is not None
        or record.revoked_at is not None
        or _aware(record.expires_at) < now
    ):
        raise BrowserObservationError(["配对码无效、已使用或已过期"])
    raw_token = f"wbo_{secrets.token_urlsafe(32)}"
    device = BrowserDevice(
        name=device_name.strip(),
        token_hash=hash_browser_device_token(raw_token, settings),
        token_masked=mask_secret(raw_token) or "••••••••",
        expires_at=now + timedelta(days=settings.browser_device_token_ttl_days),
    )
    db.add(device)
    db.flush()
    record.used_at = now
    record.device_id = device.id
    db.commit()
    db.refresh(device)
    return device, BrowserPairOut(
        device_id=device.id,
        device_name=device.name,
        device_token=raw_token,
        token_masked=device.token_masked,
        expires_at=device.expires_at,
        permissions=DEVICE_PERMISSIONS,
    )


def _text(value: Any, *, max_length: int) -> str | None:
    if value is None:
        return None
    text = str(value).replace("\u00a0", " ").strip()
    return text[:max_length] or None


def _integer(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    cleaned = re.sub(r"[^\d-]", "", str(value))
    if not cleaned or cleaned == "-":
        return None
    try:
        return int(cleaned)
    except ValueError:
        return None


def _decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    cleaned = str(value).replace("\u00a0", " ").replace(" ", "").replace(",", ".")
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        result = Decimal(match.group())
        return result if result.is_finite() else None
    except InvalidOperation:
        return None


def _boolean(value: Any) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    return None


def _string_list(value: Any) -> list[str] | None:
    if value is None:
        return None
    raw = value if isinstance(value, list) else [value]
    result: list[str] = []
    seen: set[str] = set()
    for item in raw:
        normalized = _text(item, max_length=240)
        if normalized and normalized.casefold() not in seen:
            result.append(normalized)
            seen.add(normalized.casefold())
    return result or None


def _field_value(payload: BrowserObservationPayload, name: str) -> Any:
    field = payload.fields.get(name)
    return field.value if field is not None else None


def _validate_url(payload: BrowserObservationPayload, errors: list[str]) -> tuple[str, int | None]:
    parsed = urlparse(payload.source_url)
    if parsed.scheme != "https" or parsed.hostname != "www.wildberries.ru":
        errors.append("只允许 https://www.wildberries.ru 的当前公开页面")
        return payload.source_url, None
    if parsed.username or parsed.password:
        errors.append("页面 URL 不能包含凭据")
    if parsed.fragment:
        errors.append("页面 URL 不能包含 fragment")
    url_nm: int | None = None
    if payload.observation_type == "product":
        match = PRODUCT_URL_RE.search(parsed.path)
        if not match:
            errors.append("当前页面不是受支持的 Wildberries 商品详情页")
        else:
            url_nm = int(match.group(1))
    elif not (parsed.path.lower().endswith("/search.aspx") or "/search/" in parsed.path.lower()):
        errors.append("当前页面不是受支持的 Wildberries 搜索结果页")
    return payload.source_url, url_nm


def preview_observation(
    db: Session, payload: BrowserObservationPayload
) -> BrowserObservationPreviewOut:
    errors: list[str] = []
    warnings: list[str] = []
    allowed = PRODUCT_FIELDS if payload.observation_type == "product" else SEARCH_FIELDS
    unsupported = sorted(set(payload.fields) - allowed)
    if unsupported:
        errors.append(f"包含不允许的字段：{', '.join(unsupported)}")

    source_url, url_nm = _validate_url(payload, errors)
    client_observed_at = _aware(payload.client_observed_at)
    now = _now()
    if client_observed_at > now + timedelta(minutes=5):
        errors.append("观察时间不能晚于当前时间")
    elif client_observed_at < now - timedelta(days=7):
        warnings.append("观察时间早于 7 天，请确认")

    normalized: dict[str, Any] = {
        "source_url": source_url,
        "client_observed_at": client_observed_at,
    }
    if payload.observation_type == "product":
        nm_id = _integer(_field_value(payload, "nm_id"))
        normalized.update(
            {
                "nm_id": nm_id,
                "title": _text(_field_value(payload, "title"), max_length=500),
                "brand": _text(_field_value(payload, "brand"), max_length=240),
                "seller_name": _text(_field_value(payload, "seller_name"), max_length=240),
                "current_price": _decimal(_field_value(payload, "current_price")),
                "original_price": _decimal(_field_value(payload, "original_price")),
                "discount_percent": _decimal(_field_value(payload, "discount_percent")),
                "rating": _decimal(_field_value(payload, "rating")),
                "review_count": _integer(_field_value(payload, "review_count")),
                "availability_status": _text(
                    _field_value(payload, "availability_status"), max_length=80
                ),
                "delivery_text": _text(_field_value(payload, "delivery_text"), max_length=500),
                "promotion_labels": _string_list(_field_value(payload, "promotion_labels")),
                "main_image_url": _text(_field_value(payload, "main_image_url"), max_length=1000),
                "region": _text(_field_value(payload, "region"), max_length=160),
                "notes": _text(_field_value(payload, "notes"), max_length=4000),
            }
        )
        discount = normalized["discount_percent"]
        if isinstance(discount, Decimal):
            if discount < 0 or discount > 100:
                normalized["discount_percent"] = None
                errors.append("discount_percent 必须在 0–100 范围")
            elif discount > 1:
                normalized["discount_percent"] = discount / Decimal(100)
        if nm_id is None or nm_id <= 0:
            errors.append("nmId 缺失或无效")
        if url_nm is not None and nm_id is not None and url_nm != nm_id:
            errors.append("URL 中的 nmId 与页面公开数据不一致，已阻止保存")
        for name in ("current_price", "original_price"):
            value = normalized[name]
            if isinstance(value, Decimal) and value <= 0:
                normalized[name] = None
                warnings.append(f"{name} 为非正数，已按未知值处理")
        rating = normalized["rating"]
        if isinstance(rating, Decimal) and not Decimal(0) <= rating <= Decimal(5):
            normalized["rating"] = None
            errors.append("rating 必须在 0–5 范围")
        review_count = normalized["review_count"]
        if isinstance(review_count, int) and review_count < 0:
            normalized["review_count"] = None
            errors.append("review_count 不得为负数")
        image_url = normalized["main_image_url"]
        if image_url:
            image = urlparse(image_url)
            if image.scheme != "https" or not image.hostname or image.username or image.password:
                normalized["main_image_url"] = None
                errors.append("main_image_url 只允许不含凭据的 HTTPS URL")
        meaningful = (
            "title",
            "brand",
            "seller_name",
            "current_price",
            "rating",
            "review_count",
            "availability_status",
        )
        if not any(normalized[name] is not None for name in meaningful):
            errors.append("当前页面没有可保存的公开商品字段")
        product_nm_id = nm_id
    else:
        target_nm_id = _integer(_field_value(payload, "target_nm_id"))
        page_number = _integer(_field_value(payload, "page_number"))
        organic_position = _integer(_field_value(payload, "organic_position"))
        sponsored_position = _integer(_field_value(payload, "sponsored_position"))
        sponsored_detected = _boolean(_field_value(payload, "sponsored_detected"))
        normalized.update(
            {
                "target_nm_id": target_nm_id,
                "keyword": _text(_field_value(payload, "keyword"), max_length=500),
                "region": _text(_field_value(payload, "region"), max_length=160),
                "page_number": page_number,
                "organic_position": organic_position,
                "sponsored_detected": sponsored_detected,
                "sponsored_position": (sponsored_position if sponsored_detected is True else None),
                "confidence": _text(_field_value(payload, "confidence"), max_length=20) or "low",
            }
        )
        if target_nm_id is None or target_nm_id <= 0:
            errors.append("target_nm_id 缺失或无效")
        if not normalized["keyword"]:
            errors.append("keyword 不能为空")
        if not normalized["region"]:
            errors.append("region 不能为空")
        if page_number is None or page_number < 1:
            errors.append("page_number 必须至少为 1")
        if organic_position is not None and organic_position < 1:
            errors.append("organic_position 必须为正数或 null")
        product_nm_id = target_nm_id

    product = (
        db.scalar(select(Product).where(Product.nm_id == product_nm_id))
        if product_nm_id is not None
        else None
    )
    if product is not None and product.ownership_type != "competitor":
        errors.append("匹配商品不是 competitor，不能保存为竞品公开观察")
    low_confidence = sorted(
        name
        for name, field in payload.fields.items()
        if field.confidence == "low" and field.value is not None
    )
    for name, field in payload.fields.items():
        if field.warning:
            warnings.append(f"{name}: {field.warning}")
    if low_confidence:
        warnings.append(f"低置信度字段需要确认：{', '.join(low_confidence)}")
    return BrowserObservationPreviewOut(
        observation_type=payload.observation_type,
        valid=not errors,
        normalized_fields=normalized,
        field_metadata=payload.fields,
        errors=errors,
        warnings=list(dict.fromkeys(warnings)),
        low_confidence_fields=low_confidence,
        product_id=product.id if product else None,
        product_exists=product is not None,
        ownership_type=product.ownership_type if product else None,
        can_create_competitor=product is None and product_nm_id is not None,
    )


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    return value


def _payload_hash(observation_type: str, normalized: dict[str, Any]) -> str:
    content = {
        key: _json_value(value)
        for key, value in normalized.items()
        if key not in {"observed_at", "client_observed_at", "notes"}
    }
    encoded = json.dumps(
        {"observation_type": observation_type, "fields": content},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(encoded.encode()).hexdigest()


def _get_or_create_product(
    db: Session,
    preview: BrowserObservationPreviewOut,
    payload: BrowserObservationPayload,
) -> Product:
    nm_key = "nm_id" if payload.observation_type == "product" else "target_nm_id"
    nm_id = int(preview.normalized_fields[nm_key])
    product = db.scalar(select(Product).where(Product.nm_id == nm_id))
    if product is not None:
        if product.ownership_type != "competitor":
            raise BrowserObservationError(["匹配商品不是 competitor"])
        return product
    if not payload.create_competitor:
        raise BrowserObservationError(["商品不存在；请确认创建 competitor 商品"])
    product = Product(
        nm_id=nm_id,
        wb_url=f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
        ownership_type="competitor",
    )
    db.add(product)
    db.flush()
    return product


def commit_observation(
    db: Session, payload: BrowserObservationPayload
) -> BrowserObservationCommitOut:
    if not payload.confirmed:
        raise BrowserObservationError(["保存前必须由用户明确确认"])
    preview = preview_observation(db, payload)
    if not preview.valid:
        raise BrowserObservationError(preview.errors)
    product = _get_or_create_product(db, preview, payload)
    normalized = preview.normalized_fields
    observed_at = _now()
    client_observed_at = _aware(normalized["client_observed_at"])
    digest = _payload_hash(payload.observation_type, normalized)
    selector_versions = sorted(
        {field.selector_version for field in payload.fields.values() if field.selector_version}
    )
    selector_version = ",".join(selector_versions)[:120] or None
    field_confidence = {name: field.confidence for name, field in payload.fields.items()}

    if payload.observation_type == "product":
        existing = db.scalar(
            select(ProductSnapshot).where(
                ProductSnapshot.product_id == product.id,
                ProductSnapshot.data_source == DATA_SOURCE,
                ProductSnapshot.payload_hash == digest,
                ProductSnapshot.deleted_at.is_(None),
            )
        )
        if existing is not None:
            existing.last_seen_at = max(_aware(existing.last_seen_at), observed_at)
            db.commit()
            return BrowserObservationCommitOut(
                observation_type="product",
                product_id=product.id,
                snapshot_id=existing.id,
                observed_at=existing.observed_at,
                client_observed_at=client_observed_at,
                duplicate=True,
                existing_snapshot_id=existing.id,
            )
        snapshot = ProductSnapshot(
            product_id=product.id,
            observed_at=observed_at,
            client_observed_at=client_observed_at,
            price=normalized["current_price"],
            original_price=normalized["original_price"],
            discount_percent=normalized["discount_percent"],
            rating=normalized["rating"],
            review_count=normalized["review_count"],
            availability_status=normalized["availability_status"],
            delivery_text=normalized["delivery_text"],
            promotion_labels=normalized["promotion_labels"],
            raw_payload={
                "normalized_fields": _json_value(normalized),
                "field_metadata": {
                    name: field.model_dump(mode="json") for name, field in payload.fields.items()
                },
            },
            collection_status="success",
            data_source=DATA_SOURCE,
            collector_version=COLLECTOR_VERSION,
            selector_version=selector_version,
            source_url=normalized["source_url"],
            title=normalized["title"],
            brand=normalized["brand"],
            seller_name=normalized["seller_name"],
            main_image_url=normalized["main_image_url"],
            region=normalized["region"],
            notes=normalized["notes"],
            field_confidence=field_confidence,
            parse_warnings=preview.warnings or None,
            payload_hash=digest,
            first_seen_at=observed_at,
            last_seen_at=observed_at,
        )
        db.add(snapshot)
        for attribute, value in (
            ("title", normalized["title"]),
            ("brand", normalized["brand"]),
            ("seller_name", normalized["seller_name"]),
            ("current_price", normalized["current_price"]),
            ("original_price", normalized["original_price"]),
            ("discount_percent", normalized["discount_percent"]),
            ("rating", normalized["rating"]),
            ("review_count", normalized["review_count"]),
            ("image_url", normalized["main_image_url"]),
        ):
            if value is not None:
                setattr(product, attribute, value)
        db.commit()
        db.refresh(snapshot)
        return BrowserObservationCommitOut(
            observation_type="product",
            product_id=product.id,
            snapshot_id=snapshot.id,
            observed_at=snapshot.observed_at,
            client_observed_at=client_observed_at,
            duplicate=False,
        )

    existing_rank = db.scalar(
        select(SearchPositionObservation).where(
            SearchPositionObservation.product_id == product.id,
            SearchPositionObservation.data_source == DATA_SOURCE,
            SearchPositionObservation.payload_hash == digest,
        )
    )
    if existing_rank is not None:
        return BrowserObservationCommitOut(
            observation_type="search_position",
            product_id=product.id,
            ranking_id=existing_rank.id,
            observed_at=existing_rank.observed_at,
            client_observed_at=client_observed_at,
            duplicate=True,
        )
    ranking = SearchPositionObservation(
        product_id=product.id,
        keyword=normalized["keyword"],
        region=normalized["region"],
        observed_at=observed_at,
        client_observed_at=client_observed_at,
        organic_position=normalized["organic_position"],
        page_number=normalized["page_number"],
        sponsored_detected=normalized["sponsored_detected"],
        sponsored_position=normalized["sponsored_position"],
        evidence={
            "source_url": normalized["source_url"],
            "field_confidence": field_confidence,
            "manual_user_confirmation": True,
        },
        collection_status="success",
        selector_version=selector_version,
        collector_version=COLLECTOR_VERSION,
        data_source=DATA_SOURCE,
        source_url=normalized["source_url"],
        confidence=normalized["confidence"],
        parse_warnings=preview.warnings or None,
        payload_hash=digest,
    )
    db.add(ranking)
    db.commit()
    db.refresh(ranking)
    return BrowserObservationCommitOut(
        observation_type="search_position",
        product_id=product.id,
        ranking_id=ranking.id,
        observed_at=ranking.observed_at,
        client_observed_at=client_observed_at,
        duplicate=False,
    )
