import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetModules();
  vi.restoreAllMocks();
});

describe("content script initialization", () => {
  it("registers only a lazy listener and performs no parsing or network request", async () => {
    const parseProduct = vi.fn();
    const parseSearch = vi.fn();
    vi.doMock("../src/shared/parser", () => ({
      parseProductDocument: parseProduct,
      parseSearchDocument: parseSearch
    }));
    const addListener = vi.fn();
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    vi.stubGlobal("chrome", { runtime: { onMessage: { addListener } } });

    await import("../src/content");

    expect(addListener).toHaveBeenCalledTimes(1);
    expect(parseProduct).not.toHaveBeenCalled();
    expect(parseSearch).not.toHaveBeenCalled();
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
