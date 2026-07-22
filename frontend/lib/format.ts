export function formatNumber(value: number | null | undefined) {
  return value == null ? "—" : new Intl.NumberFormat("zh-CN").format(value);
}

export function formatMoney(value: number | null | undefined, currency = "RUB") {
  return value == null
    ? "—"
    : new Intl.NumberFormat("ru-RU", { style: "currency", currency, maximumFractionDigits: 2 }).format(value);
}

export function formatPercent(value: number | null | undefined) {
  return value == null ? "—" : `${(value * 100).toFixed(2)}%`;
}

export function formatRatio(value: number | null | undefined) {
  return value == null ? "—" : `${value.toFixed(2)}×`;
}

export function formatDateTime(value: string | null | undefined) {
  if (!value) return "尚未同步";
  return new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

