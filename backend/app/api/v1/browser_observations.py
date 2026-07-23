from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import check_browser_rate_limit, require_admin
from app.db.session import get_db
from app.models import BrowserDevice, Product, ProductSnapshot
from app.schemas.api import (
    BrowserDeviceOut,
    BrowserExtensionConfigOut,
    BrowserObservationCommitOut,
    BrowserObservationPayload,
    BrowserObservationPreviewOut,
    BrowserPairingCodeOut,
    BrowserPairOut,
    BrowserPairRequest,
    BrowserProductObservationPayload,
    BrowserSearchObservationPayload,
    ProductOut,
    ProductSnapshotOut,
)
from app.services.browser_observations import (
    DEVICE_PERMISSIONS,
    BrowserObservationError,
    commit_observation,
    create_pairing_code,
    hash_browser_device_token,
    pair_browser_device,
    preview_observation,
)

browser_public_router = APIRouter(prefix="/browser-observations", tags=["browser-observations"])
browser_device_router = APIRouter(prefix="/browser-observations", tags=["browser-observations"])
browser_admin_router = APIRouter(
    prefix="/browser-observations",
    tags=["browser-observations"],
    dependencies=[Depends(require_admin)],
)

Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
device_bearer = HTTPBearer(auto_error=False)


def _client_id(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _ensure_enabled(settings: Settings) -> None:
    if not settings.browser_observation_enabled:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "浏览器人工观察功能已关闭",
        )


def _check_body_size(
    request: Request, payload: BrowserObservationPayload, settings: Settings
) -> None:
    declared = request.headers.get("content-length")
    if (
        declared
        and declared.isdigit()
        and int(declared) > settings.browser_observation_max_body_bytes
    ):
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "请求体超过大小限制")
    encoded = json.dumps(payload.model_dump(mode="json"), ensure_ascii=False).encode()
    if len(encoded) > settings.browser_observation_max_body_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "请求体超过大小限制")


def require_browser_device(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(device_bearer)],
    db: Db,
    settings: AppSettings,
) -> BrowserDevice:
    _ensure_enabled(settings)
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "浏览器采集助手尚未配对",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token_hash = hash_browser_device_token(credentials.credentials, settings)
    device = db.scalar(
        select(BrowserDevice).where(
            BrowserDevice.token_hash == token_hash,
            BrowserDevice.revoked_at.is_(None),
            BrowserDevice.expires_at > datetime.now(UTC),
        )
    )
    if device is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "浏览器设备令牌无效或已撤销",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return device


BrowserDeviceAuth = Annotated[BrowserDevice, Depends(require_browser_device)]


@browser_admin_router.post(
    "/pairing-codes", response_model=BrowserPairingCodeOut, status_code=status.HTTP_201_CREATED
)
def issue_pairing_code(
    db: Db,
    settings: AppSettings,
    admin: Annotated[str, Depends(require_admin)],
) -> BrowserPairingCodeOut:
    _ensure_enabled(settings)
    return create_pairing_code(db, settings, created_by=admin)


@browser_public_router.post(
    "/pair", response_model=BrowserPairOut, status_code=status.HTTP_201_CREATED
)
def pair_device(
    payload: BrowserPairRequest,
    request: Request,
    db: Db,
    settings: AppSettings,
) -> BrowserPairOut:
    _ensure_enabled(settings)
    check_browser_rate_limit(f"browser-pair:{_client_id(request)}", settings, limit=10)
    try:
        _, result = pair_browser_device(
            db,
            settings,
            pairing_code=payload.pairing_code,
            device_name=payload.device_name,
        )
    except BrowserObservationError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    return result


@browser_admin_router.get("/devices", response_model=list[BrowserDeviceOut])
def list_devices(db: Db) -> list[BrowserDevice]:
    return list(db.scalars(select(BrowserDevice).order_by(BrowserDevice.created_at.desc())).all())


@browser_admin_router.delete("/devices/{device_id}", response_model=BrowserDeviceOut)
def revoke_device(device_id: int, db: Db) -> BrowserDevice:
    device = db.get(BrowserDevice, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "浏览器设备不存在")
    if device.revoked_at is None:
        device.revoked_at = datetime.now(UTC)
        db.commit()
        db.refresh(device)
    return device


@browser_device_router.get("/extension-config", response_model=BrowserExtensionConfigOut)
def extension_config(_: BrowserDeviceAuth, settings: AppSettings) -> BrowserExtensionConfigOut:
    return BrowserExtensionConfigOut(
        api_version="v1",
        max_body_bytes=settings.browser_observation_max_body_bytes,
        allowed_hosts=["https://www.wildberries.ru", "http://localhost:8000"],
        manual_capture_enabled=True,
        automatic_public_collection_enabled=settings.public_collection_enabled,
        permissions=DEVICE_PERMISSIONS,
    )


@browser_device_router.get("/products/{nm_id}", response_model=ProductOut)
def matching_competitor(nm_id: int, _: BrowserDeviceAuth, db: Db) -> Product:
    product = db.scalar(
        select(Product).where(
            Product.nm_id == nm_id,
            Product.ownership_type == "competitor",
        )
    )
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "未找到匹配的 competitor 商品")
    return product


@browser_device_router.post("/product/preview", response_model=BrowserObservationPreviewOut)
def preview_product_observation(
    payload: BrowserProductObservationPayload,
    request: Request,
    device: BrowserDeviceAuth,
    db: Db,
    settings: AppSettings,
) -> BrowserObservationPreviewOut:
    _check_body_size(request, payload, settings)
    check_browser_rate_limit(f"browser-device:{device.id}", settings)
    return preview_observation(db, payload)


@browser_device_router.post("/product/commit", response_model=BrowserObservationCommitOut)
def commit_product_observation(
    payload: BrowserProductObservationPayload,
    request: Request,
    device: BrowserDeviceAuth,
    db: Db,
    settings: AppSettings,
) -> BrowserObservationCommitOut:
    _check_body_size(request, payload, settings)
    check_browser_rate_limit(f"browser-device:{device.id}", settings)
    try:
        result = commit_observation(db, payload)
    except BrowserObservationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            str(exc),
        ) from exc
    device.last_used_at = datetime.now(UTC)
    db.commit()
    return result


@browser_device_router.post("/search/preview", response_model=BrowserObservationPreviewOut)
def preview_search_observation(
    payload: BrowserSearchObservationPayload,
    request: Request,
    device: BrowserDeviceAuth,
    db: Db,
    settings: AppSettings,
) -> BrowserObservationPreviewOut:
    _check_body_size(request, payload, settings)
    check_browser_rate_limit(f"browser-device:{device.id}", settings)
    return preview_observation(db, payload)


@browser_device_router.post("/search/commit", response_model=BrowserObservationCommitOut)
def commit_search_observation(
    payload: BrowserSearchObservationPayload,
    request: Request,
    device: BrowserDeviceAuth,
    db: Db,
    settings: AppSettings,
) -> BrowserObservationCommitOut:
    _check_body_size(request, payload, settings)
    check_browser_rate_limit(f"browser-device:{device.id}", settings)
    try:
        result = commit_observation(db, payload)
    except BrowserObservationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    device.last_used_at = datetime.now(UTC)
    db.commit()
    return result


@browser_admin_router.get("/recent", response_model=list[ProductSnapshotOut])
def recent_browser_observations(
    db: Db, limit: int = Query(default=20, ge=1, le=100)
) -> list[ProductSnapshot]:
    return list(
        db.scalars(
            select(ProductSnapshot)
            .where(
                ProductSnapshot.data_source == "manual_browser_capture",
                ProductSnapshot.deleted_at.is_(None),
            )
            .order_by(ProductSnapshot.observed_at.desc())
            .limit(limit)
        ).all()
    )


@browser_admin_router.delete("/snapshots/{snapshot_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_browser_snapshot(
    snapshot_id: int,
    db: Db,
    admin: Annotated[str, Depends(require_admin)],
    deletion_reason: str = Query(min_length=3, max_length=500),
) -> None:
    snapshot = db.get(ProductSnapshot, snapshot_id)
    if snapshot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "快照不存在")
    if snapshot.data_source != "manual_browser_capture":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "只能删除浏览器人工采集快照")
    snapshot.deleted_at = datetime.now(UTC)
    snapshot.deleted_by = admin
    snapshot.deletion_reason = deletion_reason
    db.commit()
