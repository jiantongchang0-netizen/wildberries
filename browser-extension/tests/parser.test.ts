import { JSDOM } from "jsdom";
import { describe, expect, it } from "vitest";

import {
  extractNmIdFromUrl,
  parseMoney,
  parseProductDocument,
  parseRating,
  parseReviewCount,
  parseSearchDocument
} from "../src/shared/parser";
import { supportedPageType } from "../src/shared/security";

const productUrl = "https://www.wildberries.ru/catalog/573332999/detail.aspx";

function documentFor(html: string, url = productUrl): Document {
  return new JSDOM(html, { url }).window.document;
}

describe("public product parser", () => {
  it("accepts a correct product URL and extracts nmId", () => {
    expect(supportedPageType(productUrl)).toBe("product");
    expect(extractNmIdFromUrl(productUrl)).toBe(573332999);
  });

  it("rejects non-Wildberries pages", () => {
    expect(supportedPageType("https://example.com/catalog/573332999/detail.aspx")).toBeNull();
    expect(extractNmIdFromUrl("https://example.com/catalog/573332999/detail.aspx")).toBeNull();
  });

  it("prefers public JSON-LD fields", () => {
    const doc = documentFor(`
      <script type="application/ld+json">
        {
          "@context":"https://schema.org",
          "@type":"Product",
          "sku":"573332999",
          "name":"JSON-LD 商品",
          "brand":{"@type":"Brand","name":"公开品牌"},
          "image":["https://images.example/item.jpg"],
          "aggregateRating":{"ratingValue":"4.8","reviewCount":"1234"},
          "offers":{
            "@type":"Offer",
            "price":"1299",
            "highPrice":"1999",
            "availability":"https://schema.org/InStock",
            "seller":{"name":"公开卖家"}
          }
        }
      </script>
      <main><h1>DOM 商品</h1></main>
    `);
    const payload = parseProductDocument(doc, productUrl);
    expect(payload.fields.nm_id?.value).toBe(573332999);
    expect(payload.fields.title?.value).toBe("JSON-LD 商品");
    expect(payload.fields.title?.source).toBe("json_ld");
    expect(payload.fields.current_price?.value).toBe(1299);
    expect(payload.fields.rating?.value).toBe(4.8);
    expect(payload.fields.review_count?.value).toBe(1234);
  });

  it("uses stable semantic DOM fallbacks", () => {
    const doc = documentFor(`
      <main>
        <h1 itemprop="name">DOM 公开商品</h1>
        <span itemprop="brand">DOM 品牌</span>
        <meta itemprop="price" content="2 499 ₽">
        <span itemprop="ratingValue">4,6</span>
        <span itemprop="reviewCount">98 отзывов</span>
        <img itemprop="image" src="https://images.example/dom.jpg">
      </main>
    `);
    const payload = parseProductDocument(doc, productUrl);
    expect(payload.fields.title?.value).toBe("DOM 公开商品");
    expect(payload.fields.title?.source).toBe("visible_dom");
    expect(payload.fields.current_price?.value).toBe(2499);
    expect(payload.fields.rating?.value).toBe(4.6);
    expect(payload.fields.review_count?.value).toBe(98);
  });

  it("parses Russian money, rating and review formats", () => {
    expect(parseMoney("1 299,50 ₽")).toBe(1299.5);
    expect(parseMoney("неизвестно")).toBeNull();
    expect(parseRating("4,9 из 5")).toBe(4.9);
    expect(parseRating("6 из 5")).toBeNull();
    expect(parseReviewCount("12 345 отзывов")).toBe(12345);
    expect(parseReviewCount("-")).toBeNull();
  });

  it("keeps unknown fields null instead of zero", () => {
    const payload = parseProductDocument(
      documentFor("<main><h1>Only title</h1></main>"),
      productUrl
    );
    expect(payload.fields.current_price?.value).toBeNull();
    expect(payload.fields.original_price?.value).toBeNull();
    expect(payload.fields.rating?.value).toBeNull();
    expect(payload.fields.review_count?.value).toBeNull();
  });

  it("blocks an nmId mismatch", () => {
    const doc = documentFor(`
      <script type="application/ld+json">
        {"@type":"Product","sku":"573333000","name":"Mismatch"}
      </script>
    `);
    expect(() => parseProductDocument(doc, productUrl)).toThrow(/nmId/);
  });

  it("marks uncertain fields with low confidence warnings", () => {
    const payload = parseProductDocument(
      documentFor("<main><h1>Only title</h1></main>"),
      productUrl
    );
    expect(payload.fields.delivery_text?.confidence).toBe("low");
    expect(payload.fields.delivery_text?.warning).toContain("人工确认");
  });
});

describe("current search page parser", () => {
  const searchUrl =
    "https://www.wildberries.ru/catalog/0/search.aspx?search=%D1%82%D0%B5%D1%81%D1%82";

  it("records only the currently loaded page position", () => {
    const doc = documentFor(
      `
        <main>
          <article><a href="/catalog/111/detail.aspx">A</a></article>
          <article><a href="/catalog/573332999/detail.aspx">Target</a></article>
          <article><a href="/catalog/333/detail.aspx">C</a></article>
        </main>
      `,
      searchUrl
    );
    const payload = parseSearchDocument(doc, searchUrl, {
      keyword: "тест",
      region: "Москва",
      targetNmId: 573332999,
      pageNumber: 1
    });
    expect(payload.fields.organic_position?.value).toBe(2);
    expect(payload.fields.page_number?.value).toBe(1);
    expect(payload.fields.sponsored_detected?.value).toBeNull();
    expect(payload.fields.sponsored_position?.value).toBeNull();
  });

  it("keeps promotion status null when no reliable public marker exists", () => {
    const doc = documentFor(
      '<article><a href="/catalog/573332999/detail.aspx">Target</a></article>',
      searchUrl
    );
    const payload = parseSearchDocument(doc, searchUrl, {
      keyword: "тест",
      region: "Москва",
      targetNmId: 573332999,
      pageNumber: 1
    });
    expect(payload.fields.sponsored_detected?.value).toBeNull();
    expect(payload.fields.sponsored_detected?.warning).toContain("保持未知");
  });
});
