import { API_BASE, assertLocalApiUrl, supportedPageType } from "./shared/security";
import type {
  CapturedField,
  CommitResponse,
  ContentReadRequest,
  ContentReadResponse,
  ObservationPayload,
  PreviewResponse,
  StoredDevice
} from "./shared/types";

const statusElement = document.querySelector<HTMLDivElement>("#status")!;
const fieldsElement = document.querySelector<HTMLDivElement>("#fields")!;
const searchInputs = document.querySelector<HTMLElement>("#search-inputs")!;
const readButton = document.querySelector<HTMLButtonElement>("#read")!;
const rereadButton = document.querySelector<HTMLButtonElement>("#reread")!;
const editButton = document.querySelector<HTMLButtonElement>("#edit")!;
const saveButton = document.querySelector<HTMLButtonElement>("#save")!;
const optionsButton = document.querySelector<HTMLButtonElement>("#options")!;
const cancelButton = document.querySelector<HTMLButtonElement>("#cancel")!;
let activeTabId: number | null = null;
let activeUrl = "";
let currentPayload: ObservationPayload | null = null;

function setStatus(message: string, isWarning = false): void {
  statusElement.textContent = message;
  statusElement.classList.toggle("warning", isWarning);
}

function inputValue(selector: string): string {
  return document.querySelector<HTMLInputElement>(selector)?.value.trim() ?? "";
}

function valueForInput(field: CapturedField): string {
  if (field.value === null) return "";
  if (Array.isArray(field.value)) return field.value.join("、");
  return String(field.value);
}

function editedValue(raw: string, original: CapturedField): CapturedField["value"] {
  if (!raw.trim()) return null;
  if (Array.isArray(original.value)) {
    return raw
      .split(/[、,\n]/)
      .map((item) => item.trim())
      .filter(Boolean);
  }
  if (typeof original.value === "number") {
    const parsed = Number(raw.replace(",", "."));
    return Number.isFinite(parsed) ? parsed : null;
  }
  if (typeof original.value === "boolean") {
    if (raw === "true") return true;
    if (raw === "false") return false;
    return null;
  }
  return raw.trim();
}

function renderFields(payload: ObservationPayload): void {
  fieldsElement.replaceChildren();
  for (const [name, field] of Object.entries(payload.fields)) {
    const label = document.createElement("label");
    label.textContent = name;
    const input = document.createElement("input");
    input.className = "field";
    input.value = valueForInput(field);
    input.dataset.field = name;
    input.addEventListener("input", () => {
      if (field.source !== "manual" && field.original_parsed_value === undefined) {
        field.original_parsed_value = field.value;
      }
      field.value = editedValue(input.value, field);
      field.source = "manual";
      field.manual_value = field.value;
      field.confidence = "high";
      field.warning = null;
    });
    const meta = document.createElement("div");
    meta.className = "meta";
    for (const text of [field.source, field.confidence]) {
      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = text;
      meta.append(badge);
    }
    if (field.warning) {
      const warning = document.createElement("span");
      warning.className = "warning";
      warning.textContent = field.warning;
      meta.append(warning);
    }
    label.append(input, meta);
    fieldsElement.append(label);
  }
}

async function activeTab(): Promise<chrome.tabs.Tab | null> {
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
  return tabs[0] ?? null;
}

async function readPage(): Promise<void> {
  if (activeTabId === null) return;
  const pageType = supportedPageType(activeUrl);
  if (!pageType) {
    setStatus("当前页面不受支持。请打开 Wildberries 商品详情页或搜索结果页。", true);
    return;
  }
  const request: ContentReadRequest =
    pageType === "search"
      ? {
          type: "READ_CURRENT_PAGE",
          search: {
            keyword: inputValue("#search-keyword"),
            region: inputValue("#search-region"),
            targetNmId: Number.parseInt(inputValue("#search-target"), 10),
            pageNumber: Number.parseInt(inputValue("#search-page"), 10)
          }
        }
      : { type: "READ_CURRENT_PAGE" };
  if (
    request.search &&
    (!request.search.keyword ||
      !request.search.region ||
      !Number.isInteger(request.search.targetNmId) ||
      request.search.targetNmId <= 0 ||
      !Number.isInteger(request.search.pageNumber) ||
      request.search.pageNumber <= 0)
  ) {
    setStatus("请先填写关键词、地区、目标 nmId 和当前页码。", true);
    return;
  }
  setStatus("正在读取当前已加载页面…");
  try {
    const response = (await chrome.tabs.sendMessage(
      activeTabId,
      request
    )) as ContentReadResponse;
    if (!response.ok) throw new Error(response.error);
    currentPayload = response.payload;
    renderFields(response.payload);
    rereadButton.disabled = false;
    editButton.disabled = false;
    saveButton.disabled = false;
    setStatus(`读取完成：${response.payload.observation_type === "product" ? "商品页" : "当前搜索页"}。请检查低置信度字段后保存。`);
  } catch (error) {
    setStatus(error instanceof Error ? error.message : "读取失败", true);
  }
}

async function getStoredDevice(): Promise<StoredDevice | null> {
  const result = await chrome.storage.local.get("wbBrowserDevice");
  return (result.wbBrowserDevice as StoredDevice | undefined) ?? null;
}

async function deviceRequest<T>(
  path: string,
  token: string,
  body: ObservationPayload
): Promise<T> {
  const url = `${API_BASE}${path}`;
  assertLocalApiUrl(url);
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify(body)
  });
  const data = (await response.json().catch(() => null)) as
    | { message?: string }
    | T
    | null;
  if (!response.ok) {
    throw new Error(
      data && typeof data === "object" && "message" in data
        ? data.message ?? `请求失败 (${response.status})`
        : `请求失败 (${response.status})`
    );
  }
  return data as T;
}

async function savePage(): Promise<void> {
  if (!currentPayload) return;
  const device = await getStoredDevice();
  if (!device) {
    setStatus("尚未与本地工作台配对，请先打开配对设置。", true);
    return;
  }
  setStatus("正在进行本地预览校验…");
  try {
    currentPayload.confirmed = false;
    const routeType = currentPayload.observation_type === "product" ? "product" : "search";
    const preview = await deviceRequest<PreviewResponse>(
      `/browser-observations/${routeType}/preview`,
      device.deviceToken,
      currentPayload
    );
    if (!preview.valid) {
      setStatus(`不能保存：\n${preview.errors.join("\n")}`, true);
      return;
    }
    const warningText = preview.warnings.length
      ? `\n\n警告：\n${preview.warnings.join("\n")}`
      : "";
    const createText = preview.can_create_competitor
      ? "\n\n本地尚无此商品，将创建 competitor 商品。"
      : "";
    if (!window.confirm(`确认把当前公开页面观察保存到本机工作台？${createText}${warningText}`)) {
      setStatus("已取消保存。");
      return;
    }
    currentPayload.confirmed = true;
    currentPayload.create_competitor = preview.can_create_competitor;
    const committed = await deviceRequest<CommitResponse>(
      `/browser-observations/${routeType}/commit`,
      device.deviceToken,
      currentPayload
    );
    const recordId = committed.snapshot_id ?? committed.ranking_id;
    setStatus(
      `保存成功：记录 #${recordId ?? "—"}\n工作台保存时间：${committed.observed_at}${committed.duplicate ? "\n内容重复，已复用现有记录。" : ""}`
    );
  } catch (error) {
    setStatus(error instanceof Error ? error.message : "保存失败", true);
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  const tab = await activeTab();
  activeTabId = tab?.id ?? null;
  activeUrl = tab?.url ?? "";
  const pageType = supportedPageType(activeUrl);
  searchInputs.classList.toggle("hidden", pageType !== "search");
  readButton.textContent = pageType === "search" ? "记录当前搜索结果" : "读取当前页面";
  if (!pageType) {
    readButton.disabled = true;
    setStatus("当前页面不受支持。请打开 Wildberries 商品详情页或搜索结果页。", true);
  }
});

readButton.addEventListener("click", () => void readPage());
rereadButton.addEventListener("click", () => void readPage());
editButton.addEventListener("click", () => {
  fieldsElement.querySelector<HTMLInputElement>("input")?.focus();
  setStatus("可直接修改字段；修改后的字段会标记为 manual / high。");
});
saveButton.addEventListener("click", () => void savePage());
optionsButton.addEventListener("click", () => void chrome.runtime.openOptionsPage());
cancelButton.addEventListener("click", () => window.close());
