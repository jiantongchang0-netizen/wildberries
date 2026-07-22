const API_URL = "/backend-api";

export class ApiError extends Error {
  constructor(message: string, public status: number, public details?: unknown) {
    super(message);
  }
}

export function getToken() {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem("wb_admin_token");
}

export function setToken(token: string) {
  sessionStorage.setItem("wb_admin_token", token);
}

export function clearToken() {
  sessionStorage.removeItem("wb_admin_token");
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && typeof window !== "undefined") clearToken();
    throw new ApiError(body?.message ?? `请求失败 (${response.status})`, response.status, body?.details);
  }
  return body as T;
}

export async function downloadReport(kind: "excel" | "csv", dateFrom?: string, dateTo?: string) {
  const token = getToken();
  const params = new URLSearchParams();
  if (dateFrom) params.set("date_from", dateFrom);
  if (dateTo) params.set("date_to", dateTo);
  const response = await fetch(`${API_URL}/exports/${kind}?${params}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) throw new ApiError("导出失败", response.status);
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const filename = disposition.match(/filename="?([^";]+)"?/)?.[1] ?? `wb-ad-intelligence.${kind === "excel" ? "xlsx" : "csv"}`;
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}
