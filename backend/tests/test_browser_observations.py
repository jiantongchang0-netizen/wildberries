from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    BrowserDevice,
    Product,
    ProductSnapshot,
    SearchPositionObservation,
)


def _field(
    value: object,
    *,
    source: str = "visible_dom",
    confidence: str = "high",
    warning: str | None = None,
) -> dict[str, object]:
    return {
        "value": value,
        "source": source,
        "confidence": confidence,
        "selector_version": "extension-parser.v1",
        "warning": warning,
    }


def _pair(
    client: TestClient, auth_headers: dict[str, str], name: str = "Test Chrome"
) -> tuple[str, int]:
    issued = client.post("/api/v1/browser-observations/pairing-codes", headers=auth_headers)
    assert issued.status_code == 201
    paired = client.post(
        "/api/v1/browser-observations/pair",
        json={
            "pairing_code": issued.json()["pairing_code"],
            "device_name": name,
        },
    )
    assert paired.status_code == 201
    return paired.json()["device_token"], paired.json()["device_id"]


def _product_payload(nm_id: int, *, confirmed: bool = False) -> dict[str, object]:
    return {
        "observation_type": "product",
        "source_url": f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
        "client_observed_at": datetime.now(UTC).isoformat(),
        "confirmed": confirmed,
        "create_competitor": False,
        "fields": {
            "nm_id": _field(nm_id, source="json_ld"),
            "title": _field("公开商品", source="json_ld"),
            "brand": _field(None, confidence="low"),
            "current_price": _field("1 299 ₽"),
            "original_price": _field(None),
            "discount_percent": _field(None),
            "rating": _field("4,8"),
            "review_count": _field("1 234"),
            "seller_name": _field(None),
            "availability_status": _field("InStock"),
            "delivery_text": _field(None),
            "promotion_labels": _field([]),
            "main_image_url": _field(None),
            "region": _field("Москва", source="manual"),
            "notes": _field(None, source="manual"),
        },
    }


def _add_competitor(db: Session, nm_id: int) -> Product:
    product = Product(
        nm_id=nm_id,
        wb_url=f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx",
        ownership_type="competitor",
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


def test_preview_does_not_write_and_commit_deduplicates(
    client: TestClient,
    db: Session,
    auth_headers: dict[str, str],
) -> None:
    product = _add_competitor(db, 990000001)
    token, _ = _pair(client, auth_headers)
    device_headers = {"Authorization": f"Bearer {token}"}
    payload = _product_payload(product.nm_id)

    before = db.scalar(select(func.count(ProductSnapshot.id)))
    preview = client.post(
        "/api/v1/browser-observations/product/preview",
        headers=device_headers,
        json=payload,
    )
    assert preview.status_code == 200
    assert preview.json()["valid"] is True
    assert preview.json()["normalized_fields"]["current_price"] == "1299"
    assert preview.json()["normalized_fields"]["rating"] == "4.8"
    assert preview.json()["normalized_fields"]["review_count"] == 1234
    assert db.scalar(select(func.count(ProductSnapshot.id))) == before

    payload["confirmed"] = True
    committed = client.post(
        "/api/v1/browser-observations/product/commit",
        headers=device_headers,
        json=payload,
    )
    assert committed.status_code == 200
    assert committed.json()["data_source"] == "manual_browser_capture"
    assert committed.json()["duplicate"] is False
    snapshot_id = committed.json()["snapshot_id"]

    payload["client_observed_at"] = datetime.now(UTC).isoformat()
    duplicate = client.post(
        "/api/v1/browser-observations/product/commit",
        headers=device_headers,
        json=payload,
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["snapshot_id"] == snapshot_id
    assert duplicate.json()["duplicate"] is True
    assert db.scalar(select(func.count(ProductSnapshot.id))) == before + 1
    snapshot = db.get(ProductSnapshot, snapshot_id)
    assert snapshot is not None
    assert snapshot.collector_version == "chrome-extension-v1"
    assert snapshot.payload_hash
    assert snapshot.data_source == "manual_browser_capture"
    assert snapshot.client_observed_at is not None
    assert committed.json()["observed_at"] != committed.json()["client_observed_at"]


def test_nm_id_mismatch_is_blocked(
    client: TestClient,
    db: Session,
    auth_headers: dict[str, str],
) -> None:
    _add_competitor(db, 990000002)
    token, _ = _pair(client, auth_headers)
    payload = _product_payload(990000002)
    payload["source_url"] = "https://www.wildberries.ru/catalog/990000003/detail.aspx"
    preview = client.post(
        "/api/v1/browser-observations/product/preview",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert preview.status_code == 200
    assert preview.json()["valid"] is False
    assert any("nmId" in error for error in preview.json()["errors"])


def test_missing_product_requires_explicit_competitor_creation(
    client: TestClient,
    db: Session,
    auth_headers: dict[str, str],
) -> None:
    token, _ = _pair(client, auth_headers)
    headers = {"Authorization": f"Bearer {token}"}
    payload = _product_payload(990000004, confirmed=True)
    preview = client.post(
        "/api/v1/browser-observations/product/preview", headers=headers, json=payload
    )
    assert preview.status_code == 200
    assert preview.json()["can_create_competitor"] is True

    rejected = client.post(
        "/api/v1/browser-observations/product/commit", headers=headers, json=payload
    )
    assert rejected.status_code == 422
    payload["create_competitor"] = True
    created = client.post(
        "/api/v1/browser-observations/product/commit", headers=headers, json=payload
    )
    assert created.status_code == 200
    product = db.scalar(select(Product).where(Product.nm_id == 990000004))
    assert product is not None
    assert product.ownership_type == "competitor"


def test_pairing_token_scope_and_revocation(
    client: TestClient,
    db: Session,
    auth_headers: dict[str, str],
) -> None:
    product = _add_competitor(db, 990000005)
    token, device_id = _pair(client, auth_headers)
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/accounts", headers=headers).status_code == 401
    assert (
        client.get(
            f"/api/v1/browser-observations/products/{product.nm_id}",
            headers=headers,
        ).status_code
        == 200
    )
    revoked = client.delete(
        f"/api/v1/browser-observations/devices/{device_id}",
        headers=auth_headers,
    )
    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None
    assert (
        client.post(
            "/api/v1/browser-observations/product/preview",
            headers=headers,
            json=_product_payload(product.nm_id),
        ).status_code
        == 401
    )
    device = db.get(BrowserDevice, device_id)
    assert device is not None and device.revoked_at is not None


def test_pairing_code_is_one_time(client: TestClient, auth_headers: dict[str, str]) -> None:
    issued = client.post("/api/v1/browser-observations/pairing-codes", headers=auth_headers)
    code = issued.json()["pairing_code"]
    assert (
        client.post(
            "/api/v1/browser-observations/pair",
            json={"pairing_code": code, "device_name": "First"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/browser-observations/pair",
            json={"pairing_code": code, "device_name": "Second"},
        ).status_code
        == 400
    )


def test_new_pairing_code_revokes_previous_unused_code(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    first = client.post("/api/v1/browser-observations/pairing-codes", headers=auth_headers).json()[
        "pairing_code"
    ]
    client.post("/api/v1/browser-observations/pairing-codes", headers=auth_headers)
    rejected = client.post(
        "/api/v1/browser-observations/pair",
        json={"pairing_code": first, "device_name": "Expired pairing"},
    )
    assert rejected.status_code == 400


def test_disabled_switch_and_expired_device_are_rejected(
    client: TestClient,
    db: Session,
    auth_headers: dict[str, str],
) -> None:
    product = _add_competitor(db, 990000007)
    token, device_id = _pair(client, auth_headers)
    settings = get_settings()
    settings.browser_observation_enabled = False
    try:
        assert (
            client.post(
                "/api/v1/browser-observations/pairing-codes", headers=auth_headers
            ).status_code
            == 403
        )
    finally:
        settings.browser_observation_enabled = True
    device = db.get(BrowserDevice, device_id)
    assert device is not None
    device.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert (
        client.post(
            "/api/v1/browser-observations/product/preview",
            headers={"Authorization": f"Bearer {token}"},
            json=_product_payload(product.nm_id),
        ).status_code
        == 401
    )


def test_manual_search_observation_keeps_unknown_sponsored_null(
    client: TestClient,
    db: Session,
    auth_headers: dict[str, str],
) -> None:
    product = _add_competitor(db, 990000006)
    token, _ = _pair(client, auth_headers)
    payload = {
        "observation_type": "search_position",
        "source_url": "https://www.wildberries.ru/catalog/0/search.aspx?search=test",
        "client_observed_at": datetime.now(UTC).isoformat(),
        "confirmed": True,
        "fields": {
            "target_nm_id": _field(product.nm_id, source="manual"),
            "keyword": _field("test", source="manual"),
            "region": _field("Москва", source="manual"),
            "page_number": _field(1, source="manual"),
            "organic_position": _field(7),
            "sponsored_detected": _field(None, confidence="low"),
            "sponsored_position": _field(None, confidence="low"),
            "confidence": _field("medium"),
        },
    }
    committed = client.post(
        "/api/v1/browser-observations/search/commit",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert committed.status_code == 200
    ranking = db.get(SearchPositionObservation, committed.json()["ranking_id"])
    assert ranking is not None
    assert ranking.organic_position == 7
    assert ranking.sponsored_detected is None
    assert ranking.sponsored_position is None
    assert ranking.data_source == "manual_browser_capture"
