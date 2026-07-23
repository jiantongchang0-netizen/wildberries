import { parseProductDocument, parseSearchDocument } from "./shared/parser";
import { shouldReadForMessage } from "./shared/security";
import type { ContentReadRequest, ContentReadResponse } from "./shared/types";

export function readCurrentPage(
  request: ContentReadRequest,
  doc: Document = document,
  currentUrl: string = window.location.href
): ContentReadResponse {
  if (!shouldReadForMessage(request)) {
    return { ok: false, error: "未收到用户读取指令" };
  }
  try {
    const payload = request.search
      ? parseSearchDocument(doc, currentUrl, request.search)
      : parseProductDocument(doc, currentUrl);
    return { ok: true, payload };
  } catch (error) {
    return {
      ok: false,
      error: error instanceof Error ? error.message : "当前页面读取失败"
    };
  }
}

if (typeof chrome !== "undefined" && chrome.runtime?.onMessage) {
  chrome.runtime.onMessage.addListener(
    (message: ContentReadRequest, _sender, sendResponse: (response: ContentReadResponse) => void) => {
      if (!shouldReadForMessage(message)) return false;
      sendResponse(readCurrentPage(message));
      return false;
    }
  );
}
