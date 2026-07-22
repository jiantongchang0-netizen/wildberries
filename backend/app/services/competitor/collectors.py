from __future__ import annotations

import asyncio
import html
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


@dataclass(frozen=True)
class PublicProductData:
    nm_id: int
    title: str | None
    brand: str | None
    seller_name: str | None
    current_price: Decimal | None
    original_price: Decimal | None
    discount_percent: Decimal | None
    rating: Decimal | None
    review_count: int | None
    promotion_labels: list[str]
    availability_status: str | None
    delivery_text: str | None
    image_url: str | None
    sponsored_detected: bool | None
    observed_at: datetime
    evidence: dict[str, object]


class PublicCollector(Protocol):
    async def collect_product(self, nm_id: int, *, region: str) -> PublicProductData: ...


class FixturePublicCollector:
    async def collect_product(self, nm_id: int, *, region: str) -> PublicProductData:
        return PublicProductData(
            nm_id=nm_id,
            title=f"Демо-товар {nm_id}",
            brand="DEMO",
            seller_name="Fixture Seller",
            current_price=Decimal("1990"),
            original_price=Decimal("2490"),
            discount_percent=Decimal("0.20"),
            rating=Decimal("4.7"),
            review_count=1234,
            promotion_labels=["演示公开促销标签"],
            availability_status="available",
            delivery_text="演示配送信息",
            image_url=None,
            sponsored_detected=None,
            observed_at=datetime.now(UTC),
            evidence={"source": "demo", "region": region},
        )


class PublicCollectionBlocked(RuntimeError):
    def __init__(self, reason: str, *, evidence: dict[str, object] | None = None) -> None:
        super().__init__(reason)
        self.status = "blocked"
        self.evidence = evidence or {}


class PublicPageStructureChanged(RuntimeError):
    pass


def _decimal(value: object) -> Decimal | None:
    try:
        return Decimal(str(value)) if value is not None else None
    except Exception:
        return None


def _find_product_json(value: object) -> dict[str, object] | None:
    if isinstance(value, dict):
        kind = value.get("@type")
        if kind == "Product" or (isinstance(kind, list) and "Product" in kind):
            return value
        for item in value.values():
            found = _find_product_json(item)
            if found:
                return found
    if isinstance(value, list):
        for item in value:
            found = _find_product_json(item)
            if found:
                return found
    return None


def parse_public_json_ld(texts: list[str]) -> dict[str, object]:
    product: dict[str, object] | None = None
    for text in texts:
        try:
            product = _find_product_json(json.loads(text))
        except (json.JSONDecodeError, TypeError):
            continue
        if product:
            break
    if not product:
        return {}
    offer_value = product.get("offers")
    if isinstance(offer_value, list):
        offer = next((item for item in offer_value if isinstance(item, dict)), {})
    else:
        offer = offer_value if isinstance(offer_value, dict) else {}
    rating_value = product.get("aggregateRating")
    rating = rating_value if isinstance(rating_value, dict) else {}
    brand_value = product.get("brand")
    brand = brand_value.get("name") if isinstance(brand_value, dict) else brand_value
    seller_value = offer.get("seller")
    seller = seller_value.get("name") if isinstance(seller_value, dict) else None
    image_value = product.get("image")
    image_url = image_value[0] if isinstance(image_value, list) and image_value else image_value
    current_price = _decimal(offer.get("price") or offer.get("lowPrice"))
    original_price = _decimal(offer.get("highPrice"))
    discount = None
    if current_price is not None and original_price and original_price > 0:
        discount = (original_price - current_price) / original_price
    availability = offer.get("availability")
    return {
        "title": product.get("name"),
        "brand": brand,
        "seller_name": seller,
        "current_price": current_price,
        "original_price": original_price,
        "discount_percent": discount,
        "rating": _decimal(rating.get("ratingValue")),
        "review_count": int(rating["reviewCount"])
        if str(rating.get("reviewCount", "")).isdigit()
        else None,
        "availability_status": str(availability).rsplit("/", 1)[-1] if availability else None,
        "image_url": str(image_url) if image_url else None,
    }


def page_is_blocked(*, url: str, title: str, body_text: str) -> bool:
    content = f"{url} {title} {body_text}".lower()
    markers = (
        "captcha",
        "капча",
        "подтвердите, что вы не робот",
        "доступ ограничен",
        "access denied",
        "security check",
    )
    return any(marker in content for marker in markers)


class PlaywrightPublicCollector:
    """Low-rate public-page collector with no login, CAPTCHA solving, stealth or evasion."""

    selector_version = "public-product-jsonld.v1"

    def __init__(self) -> None:
        self._cache: dict[tuple[int, str], tuple[float, PublicProductData]] = {}
        self._lock = asyncio.Lock()
        self._last_request = 0.0

    async def _save_failure_artifacts(self, page, nm_id: int, reason: str) -> dict[str, object]:  # type: ignore[no-untyped-def]
        settings = get_settings()
        evidence: dict[str, object] = {"selector_version": self.selector_version}
        try:
            directory = Path(settings.public_collection_artifact_dir).resolve()
            directory.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            prefix = directory / f"{stamp}-{nm_id}"
            screenshot = prefix.with_suffix(".png")
            summary = prefix.with_suffix(".html")
            title = await page.title()
            body = (await page.locator("body").inner_text(timeout=2_000))[:20_000]
            summary.write_text(
                "<!doctype html><meta charset='utf-8'><title>Collector failure summary</title>"
                f"<h1>{html.escape(reason)}</h1><p>URL: {html.escape(page.url)}</p>"
                f"<p>Title: {html.escape(title)}</p><pre>{html.escape(body)}</pre>",
                encoding="utf-8",
            )
            evidence["summary_path"] = str(summary)
            try:
                await page.screenshot(path=str(screenshot), full_page=False)
                evidence["screenshot_path"] = str(screenshot)
            except Exception as exc:
                evidence["screenshot_error"] = type(exc).__name__
        except Exception as exc:
            evidence["artifact_error"] = type(exc).__name__
        return evidence

    async def collect_product(self, nm_id: int, *, region: str) -> PublicProductData:
        settings = get_settings()
        if not settings.public_collection_enabled:
            raise RuntimeError("Public collection is disabled by configuration")
        cache_key = (nm_id, region)
        cached = self._cache.get(cache_key)
        if cached and time.monotonic() - cached[0] < settings.public_collection_cache_seconds:
            return cached[1]
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise RuntimeError(
                "Install the optional collector dependencies to use Playwright"
            ) from exc
        async with self._lock:
            delay = settings.public_collection_min_interval_seconds - (
                time.monotonic() - self._last_request
            )
            if delay > 0:
                await asyncio.sleep(delay)
            url = f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx"
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=settings.playwright_headless)
                context = await browser.new_context(
                    locale="ru-RU", timezone_id=settings.default_timezone
                )
                page = await context.new_page()
                try:
                    response = await page.goto(url, wait_until="domcontentloaded", timeout=20_000)
                    self._last_request = time.monotonic()
                    if response is None or response.status >= 400:
                        evidence = await self._save_failure_artifacts(
                            page,
                            nm_id,
                            f"HTTP {response.status if response else 'unknown'}",
                        )
                        raise PublicCollectionBlocked(
                            "Public page access was limited; collection stopped",
                            evidence=evidence,
                        )
                    title_text = await page.title()
                    body_text = (await page.locator("body").inner_text(timeout=5_000))[:5_000]
                    if page_is_blocked(url=page.url, title=title_text, body_text=body_text):
                        evidence = await self._save_failure_artifacts(
                            page, nm_id, "CAPTCHA or access limitation detected"
                        )
                        raise PublicCollectionBlocked(
                            "CAPTCHA or access limitation detected; collection stopped",
                            evidence=evidence,
                        )
                    json_ld = await page.locator(
                        'script[type="application/ld+json"]'
                    ).all_text_contents()
                    parsed = parse_public_json_ld(json_ld)
                    h1 = await page.locator("h1").first.text_content(timeout=5_000)
                    title = parsed.get("title") or (h1.strip() if h1 else None)
                    if not title:
                        evidence = await self._save_failure_artifacts(
                            page, nm_id, "Expected semantic product fields were not found"
                        )
                        raise PublicPageStructureChanged(
                            f"Public page structure changed; evidence={evidence}"
                        )
                    result = PublicProductData(
                        nm_id=nm_id,
                        title=str(title),
                        brand=str(parsed["brand"]) if parsed.get("brand") else None,
                        seller_name=str(parsed["seller_name"])
                        if parsed.get("seller_name")
                        else None,
                        current_price=parsed.get("current_price"),  # type: ignore[arg-type]
                        original_price=parsed.get("original_price"),  # type: ignore[arg-type]
                        discount_percent=parsed.get("discount_percent"),  # type: ignore[arg-type]
                        rating=parsed.get("rating"),  # type: ignore[arg-type]
                        review_count=parsed.get("review_count"),  # type: ignore[arg-type]
                        promotion_labels=[],
                        availability_status=str(parsed["availability_status"])
                        if parsed.get("availability_status")
                        else None,
                        delivery_text=None,
                        image_url=str(parsed["image_url"]) if parsed.get("image_url") else None,
                        sponsored_detected=None,
                        observed_at=datetime.now(UTC),
                        evidence={
                            "source_url": url,
                            "region": region,
                            "selector_version": self.selector_version,
                            "logged_in": False,
                            "personalization_risk": True,
                            "sponsored_status": "unknown",
                        },
                    )
                    self._cache[cache_key] = (time.monotonic(), result)
                    return result
                finally:
                    await context.close()
                    await browser.close()
