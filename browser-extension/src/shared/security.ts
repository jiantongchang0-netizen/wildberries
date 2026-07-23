export const API_BASE = "http://localhost:8000/api/v1";
export const WILDBERRIES_HOST = "www.wildberries.ru";

export function supportedPageType(rawUrl: string): "product" | "search" | null {
  try {
    const url = new URL(rawUrl);
    if (url.protocol !== "https:" || url.hostname !== WILDBERRIES_HOST) return null;
    if (/\/catalog\/\d+\/detail\.aspx(?:\/|$)/i.test(url.pathname)) return "product";
    if (
      url.pathname.toLowerCase().endsWith("/search.aspx") ||
      url.pathname.toLowerCase().includes("/search/")
    ) {
      return "search";
    }
    return null;
  } catch {
    return null;
  }
}

export function safeDeviceName(value: string): string {
  return [...value]
    .filter((character) => {
      const code = character.charCodeAt(0);
      return code > 31 && code !== 127;
    })
    .join("")
    .trim()
    .slice(0, 160);
}

export function assertLocalApiUrl(rawUrl: string): void {
  const url = new URL(rawUrl);
  if (url.protocol !== "http:" || url.hostname !== "localhost" || url.port !== "8000") {
    throw new Error("扩展只允许连接本机 localhost:8000");
  }
}

export function shouldReadForMessage(message: unknown): message is { type: "READ_CURRENT_PAGE" } {
  return (
    typeof message === "object" &&
    message !== null &&
    "type" in message &&
    (message as { type?: unknown }).type === "READ_CURRENT_PAGE"
  );
}
