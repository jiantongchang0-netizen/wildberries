import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { readCurrentPage } from "../src/content";
import { shouldReadForMessage } from "../src/shared/security";

const root = join(import.meta.dirname, "..");

describe("extension security boundaries", () => {
  it("uses only the minimum manifest permissions", () => {
    const manifest = JSON.parse(
      readFileSync(join(root, "manifest.json"), "utf8")
    ) as {
      permissions: string[];
      host_permissions: string[];
    };
    expect(manifest.permissions).toEqual(["activeTab", "storage"]);
    expect(manifest.host_permissions).toEqual([
      "https://www.wildberries.ru/*",
      "http://localhost:8000/*"
    ]);
  });

  it("contains no remote scripts or forbidden extension capabilities", () => {
    const manifest = readFileSync(join(root, "manifest.json"), "utf8");
    expect(manifest).not.toMatch(/https?:\/\/[^"]+\.js/);
    for (const forbidden of [
      '"cookies"',
      '"webRequest"',
      '"history"',
      '"tabs"',
      '"downloads"',
      '"debugger"',
      '"proxy"',
      '"declarativeNetRequest"'
    ]) {
      expect(manifest).not.toContain(forbidden);
    }
  });

  it("does not read browser credentials or page storage", () => {
    const sources = [
      "src/content.ts",
      "src/popup.ts",
      "src/options.ts",
      "src/shared/parser.ts",
      "src/shared/security.ts"
    ]
      .map((file) => readFileSync(join(root, file), "utf8"))
      .join("\n");
    expect(sources).not.toMatch(/document\s*\.\s*cookie/);
    expect(sources).not.toMatch(/\blocalStorage\s*\./);
    expect(sources).not.toMatch(/\bsessionStorage\s*\./);
    expect(sources).not.toMatch(/chrome\s*\.\s*cookies/);
    expect(sources).not.toMatch(/navigator\s*\.\s*webdriver/);
  });

  it("does not read the page before an explicit user message", () => {
    expect(shouldReadForMessage({ type: "PING" })).toBe(false);
    const response = readCurrentPage(
      { type: "PING" } as never,
      new DOMParser().parseFromString("<h1>Not read</h1>", "text/html"),
      "https://www.wildberries.ru/catalog/573332999/detail.aspx"
    );
    expect(response.ok).toBe(false);
  });
});
