import type {
  CapturedField,
  CapturedValue,
  FieldConfidence,
  FieldSource,
  ObservationPayload,
  SearchReadInput
} from "./types";
import { supportedPageType, WILDBERRIES_HOST } from "./security";

export const SELECTOR_VERSION = "chrome-visible-dom.v1";

function captured(
  value: CapturedValue,
  source: FieldSource,
  confidence: FieldConfidence,
  warning: string | null = null
): CapturedField {
  return {
    value,
    source,
    confidence,
    selector_version: SELECTOR_VERSION,
    warning
  };
}

export function extractNmIdFromUrl(rawUrl: string): number | null {
  try {
    const url = new URL(rawUrl);
    if (url.protocol !== "https:" || url.hostname !== WILDBERRIES_HOST) return null;
    const match = url.pathname.match(/\/catalog\/(\d+)\/detail\.aspx(?:\/|$)/i);
    return match ? Number.parseInt(match[1] ?? "", 10) : null;
  } catch {
    return null;
  }
}

function normalizedNumberText(value: string): string {
  return value
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, "")
    .replace(",", ".");
}

export function parseMoney(value: string | null | undefined): number | null {
  if (!value) return null;
  const match = normalizedNumberText(value).match(/-?\d+(?:\.\d+)?/);
  if (!match) return null;
  const parsed = Number.parseFloat(match[0]);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

export function parseRating(value: string | null | undefined): number | null {
  if (!value) return null;
  const match = normalizedNumberText(value).match(/\d+(?:\.\d+)?/);
  if (!match) return null;
  const parsed = Number.parseFloat(match[0]);
  return Number.isFinite(parsed) && parsed >= 0 && parsed <= 5 ? parsed : null;
}

export function parseReviewCount(value: string | null | undefined): number | null {
  if (!value) return null;
  const digits = value.replace(/\u00a0/g, "").replace(/\s+/g, "").match(/\d+/)?.[0];
  if (!digits) return null;
  const parsed = Number.parseInt(digits, 10);
  return Number.isSafeInteger(parsed) && parsed >= 0 ? parsed : null;
}

function parsePercent(value: string | null | undefined): number | null {
  if (!value) return null;
  const match = normalizedNumberText(value).match(/-?\d+(?:\.\d+)?/);
  if (!match) return null;
  const parsed = Number.parseFloat(match[0]);
  if (!Number.isFinite(parsed) || parsed < 0 || parsed > 100) return null;
  return parsed / 100;
}

function elementValue(element: Element | null): string | null {
  if (!element) return null;
  const content = element.getAttribute("content");
  const aria = element.getAttribute("aria-label");
  const text = element.textContent;
  return (content ?? aria ?? text)?.replace(/\s+/g, " ").trim() || null;
}

function firstValue(doc: Document, selectors: string[]): string | null {
  for (const selector of selectors) {
    const value = elementValue(doc.querySelector(selector));
    if (value) return value;
  }
  return null;
}

function findProductObject(value: unknown): Record<string, unknown> | null {
  if (Array.isArray(value)) {
    for (const item of value) {
      const found = findProductObject(item);
      if (found) return found;
    }
    return null;
  }
  if (!value || typeof value !== "object") return null;
  const record = value as Record<string, unknown>;
  const type = record["@type"];
  if (type === "Product" || (Array.isArray(type) && type.includes("Product"))) return record;
  for (const item of Object.values(record)) {
    const found = findProductObject(item);
    if (found) return found;
  }
  return null;
}

function readJsonLdProduct(doc: Document): Record<string, unknown> | null {
  for (const script of doc.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      const found = findProductObject(JSON.parse(script.textContent ?? ""));
      if (found) return found;
    } catch {
      // Malformed public JSON-LD is ignored; visible DOM fallbacks remain available.
    }
  }
  return null;
}

function objectValue(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function textValue(value: unknown): string | null {
  if (typeof value === "string") return value.trim() || null;
  if (typeof value === "number") return String(value);
  return null;
}

function jsonImage(value: unknown): string | null {
  if (typeof value === "string") return value;
  if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  return null;
}

function jsonSeller(value: unknown): string | null {
  if (typeof value === "string") return value;
  return textValue(objectValue(value).name);
}

function explicitPromotionLabels(doc: Document): string[] | null {
  const values = new Set<string>();
  const selectors = [
    '[role="note"]',
    '[role="status"]',
    '[aria-label*="акц" i]',
    '[aria-label*="скид" i]',
    '[data-testid*="badge" i]'
  ];
  for (const element of doc.querySelectorAll(selectors.join(","))) {
    const text = elementValue(element);
    if (text && /(акци|скидк|промокод)/i.test(text) && text.length <= 120) values.add(text);
  }
  return values.size ? [...values].slice(0, 20) : null;
}

export function parseProductDocument(doc: Document, sourceUrl: string): ObservationPayload {
  if (supportedPageType(sourceUrl) !== "product") {
    throw new Error("当前页面不是受支持的 Wildberries 商品详情页");
  }
  const urlNmId = extractNmIdFromUrl(sourceUrl);
  if (!urlNmId) throw new Error("无法从当前 URL 识别 nmId");

  const jsonProduct = readJsonLdProduct(doc);
  const offerRaw = jsonProduct?.offers;
  const offer = Array.isArray(offerRaw)
    ? objectValue(offerRaw.find((item) => item && typeof item === "object"))
    : objectValue(offerRaw);
  const aggregate = objectValue(jsonProduct?.aggregateRating);
  const brandRaw = jsonProduct?.brand;
  const jsonBrand =
    typeof brandRaw === "string" ? brandRaw : textValue(objectValue(brandRaw).name);
  const jsonNm = parseReviewCount(
    textValue(jsonProduct?.sku) ?? textValue(jsonProduct?.productID)
  );
  if (jsonNm !== null && jsonNm !== urlNmId) {
    throw new Error("URL 中的 nmId 与页面 JSON-LD 不一致，已阻止读取");
  }

  const titleJson = textValue(jsonProduct?.name);
  const titleDom = firstValue(doc, ['h1[itemprop="name"]', '[itemprop="name"]', "main h1"]);
  const currentJson = parseMoney(textValue(offer.price) ?? textValue(offer.lowPrice));
  const currentDom = parseMoney(
    firstValue(doc, [
      '[itemprop="price"]',
      '[data-testid="price-current"]',
      '[aria-label*="текущая цена" i]'
    ])
  );
  const originalJson = parseMoney(textValue(offer.highPrice));
  const originalDom = parseMoney(
    firstValue(doc, [
      '[data-testid="price-old"]',
      '[aria-label*="старая цена" i]',
      "del"
    ])
  );
  const ratingJson = parseRating(textValue(aggregate.ratingValue));
  const ratingDom = parseRating(
    firstValue(doc, [
      '[itemprop="ratingValue"]',
      '[aria-label*="рейтинг" i]',
      '[data-testid="rating"]'
    ])
  );
  const reviewsJson = parseReviewCount(textValue(aggregate.reviewCount));
  const reviewsDom = parseReviewCount(
    firstValue(doc, [
      '[itemprop="reviewCount"]',
      'a[href*="#reviews"]',
      '[aria-label*="отзыв" i]'
    ])
  );
  const jsonAvailability = textValue(offer.availability)?.split("/").pop() ?? null;
  const mainImageJson = jsonImage(jsonProduct?.image);
  const mainImageDom =
    doc.querySelector<HTMLMetaElement>('meta[property="og:image"]')?.content ??
    doc.querySelector<HTMLImageElement>('main img[itemprop="image"]')?.src ??
    null;

  const fields: Record<string, CapturedField> = {
    nm_id: captured(urlNmId, jsonNm ? "json_ld" : "visible_dom", "high"),
    title: captured(
      titleJson ?? titleDom,
      titleJson ? "json_ld" : "visible_dom",
      titleJson ? "high" : titleDom ? "medium" : "low",
      titleJson || titleDom ? null : "未识别商品标题"
    ),
    brand: captured(
      jsonBrand ?? firstValue(doc, ['[itemprop="brand"]', 'a[href*="/brands/"]']),
      jsonBrand ? "json_ld" : "visible_dom",
      jsonBrand ? "high" : "medium"
    ),
    seller_name: captured(
      jsonSeller(offer.seller) ??
        firstValue(doc, ['[itemprop="seller"]', 'a[href*="/seller/"]']),
      offer.seller ? "json_ld" : "visible_dom",
      offer.seller ? "high" : "medium"
    ),
    current_price: captured(
      currentJson ?? currentDom,
      currentJson !== null ? "json_ld" : "visible_dom",
      currentJson !== null ? "high" : currentDom !== null ? "medium" : "low",
      currentJson === null && currentDom === null ? "未识别当前价格" : null
    ),
    original_price: captured(
      originalJson ?? originalDom,
      originalJson !== null ? "json_ld" : "visible_dom",
      originalJson !== null ? "high" : originalDom !== null ? "medium" : "low"
    ),
    discount_percent: captured(
      originalJson && currentJson
        ? Math.max(0, (originalJson - currentJson) / originalJson)
        : parsePercent(firstValue(doc, ['[aria-label*="скидк" i]', '[data-testid="discount"]'])),
      originalJson && currentJson ? "json_ld" : "visible_dom",
      originalJson && currentJson ? "high" : "low"
    ),
    rating: captured(
      ratingJson ?? ratingDom,
      ratingJson !== null ? "json_ld" : "visible_dom",
      ratingJson !== null ? "high" : ratingDom !== null ? "medium" : "low"
    ),
    review_count: captured(
      reviewsJson ?? reviewsDom,
      reviewsJson !== null ? "json_ld" : "visible_dom",
      reviewsJson !== null ? "high" : reviewsDom !== null ? "medium" : "low"
    ),
    availability_status: captured(
      jsonAvailability ??
        firstValue(doc, ['[itemprop="availability"]', '[aria-label*="налич" i]']),
      jsonAvailability ? "json_ld" : "visible_dom",
      jsonAvailability ? "high" : "low"
    ),
    delivery_text: captured(
      firstValue(doc, [
        '[data-testid*="delivery" i]',
        '[aria-label*="достав" i]',
        '[aria-label*="получ" i]'
      ]),
      "visible_dom",
      "low",
      "配送文本容易随地区和时间变化，请人工确认"
    ),
    promotion_labels: captured(
      explicitPromotionLabels(doc),
      "visible_dom",
      "low",
      "仅记录当前页面明确显示的公开标签"
    ),
    main_image_url: captured(
      mainImageJson ?? mainImageDom,
      mainImageJson ? "json_ld" : "visible_dom",
      mainImageJson ? "high" : mainImageDom ? "medium" : "low"
    ),
    region: captured(null, "manual", "low", "请按当前页面实际地区填写"),
    notes: captured(null, "manual", "high")
  };
  return {
    observation_type: "product",
    source_url: sourceUrl,
    client_observed_at: new Date().toISOString(),
    fields,
    confirmed: false,
    create_competitor: false
  };
}

function nmIdFromProductAnchor(anchor: HTMLAnchorElement): number | null {
  const direct = anchor.closest<HTMLElement>("[data-nm-id]")?.dataset.nmId;
  const fromData = direct ? Number.parseInt(direct, 10) : null;
  if (fromData && fromData > 0) return fromData;
  return extractNmIdFromUrl(new URL(anchor.href, window.location.href).href);
}

export function parseSearchDocument(
  doc: Document,
  sourceUrl: string,
  input: SearchReadInput
): ObservationPayload {
  if (supportedPageType(sourceUrl) !== "search") {
    throw new Error("当前页面不是受支持的 Wildberries 搜索结果页");
  }
  const seen = new Set<number>();
  const cards: Array<{ nmId: number; element: Element }> = [];
  for (const anchor of doc.querySelectorAll<HTMLAnchorElement>(
    'a[href*="/catalog/"][href*="/detail.aspx"]'
  )) {
    const nmId = nmIdFromProductAnchor(anchor);
    if (!nmId || seen.has(nmId)) continue;
    seen.add(nmId);
    cards.push({
      nmId,
      element:
        anchor.closest("article, li, [role='listitem'], [data-nm-id]") ?? anchor
    });
  }
  const targetIndex = cards.findIndex((item) => item.nmId === input.targetNmId);
  const target = targetIndex >= 0 ? cards[targetIndex] : null;
  const sponsoredMarker = target
    ? /(реклама|sponsored|продвижение)/i.test(target.element.textContent ?? "")
    : false;
  const sponsoredPosition = sponsoredMarker
    ? cards
        .slice(0, targetIndex + 1)
        .filter((item) =>
          /(реклама|sponsored|продвижение)/i.test(item.element.textContent ?? "")
        ).length
    : null;
  const confidence: FieldConfidence = target ? "medium" : "low";
  const fields: Record<string, CapturedField> = {
    target_nm_id: captured(input.targetNmId, "manual", "high"),
    keyword: captured(input.keyword.trim() || null, "manual", "high"),
    region: captured(input.region.trim() || null, "manual", "high"),
    page_number: captured(input.pageNumber, "manual", "high"),
    organic_position: captured(
      target ? targetIndex + 1 : null,
      "visible_dom",
      confidence,
      target ? null : "当前已加载页面中未找到目标商品"
    ),
    sponsored_detected: captured(
      sponsoredMarker ? true : null,
      "visible_dom",
      sponsoredMarker ? "medium" : "low",
      sponsoredMarker ? null : "未发现可靠的公开推广标识，保持未知"
    ),
    sponsored_position: captured(
      sponsoredPosition,
      "visible_dom",
      sponsoredMarker ? "medium" : "low"
    ),
    confidence: captured(confidence, "visible_dom", confidence)
  };
  return {
    observation_type: "search_position",
    source_url: sourceUrl,
    client_observed_at: new Date().toISOString(),
    fields,
    confirmed: false,
    create_competitor: false
  };
}
