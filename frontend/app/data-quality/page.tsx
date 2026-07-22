"use client";

import { AppShell } from "@/components/app-shell";
import { DataBadge, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import { formatDateTime, formatNumber, formatPercent } from "@/lib/format";
import { useData } from "@/lib/use-data";
import type { DataQualityReport, MetricReconciliationReport } from "@/types";

export default function DataQualityPage() {
  const quality = useData<DataQualityReport>("/data-quality");
  const reconciliation = useData<MetricReconciliationReport>("/stats/reconciliation");
  if (quality.loading && !quality.data) return <AppShell><LoadingState label="正在检查数据质量"/></AppShell>;
  if (quality.error || !quality.data) return <AppShell><ErrorState message={quality.error || "无质量报告"} retry={quality.reload}/></AppShell>;
  const report = quality.data;
  return <AppShell>
    <PageHeader eyebrow="Data assurance" title="数据质量与指标核对" description="异常记录只做标记，不会被自动删除；null 不会被替换为 0。" actions={<><DataBadge type={report.is_demo?"demo":"official"}/><span className="rounded-full border px-3 py-1 text-xs font-semibold">{report.status}</span></>}/>
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {[["覆盖日期",`${report.coverage_date_from ?? "未知"} — ${report.coverage_date_to ?? "未知"}`],["完整度",`${report.completeness_percent}%`],["异常数量",String(report.anomaly_count)],["最后成功同步",formatDateTime(report.last_successful_sync_at)]].map(([label,value])=><div key={label} className="card p-4"><p className="text-xs font-semibold text-[#8d8491]">{label}</p><p className="mt-2 font-bold">{value}</p></div>)}
    </section>
    <section className="card mt-5 overflow-hidden"><div className="border-b border-[#eee9f1] p-5"><h2 className="font-bold">质量问题</h2><p className="mt-1 text-xs text-[#8d8491]">日期缺口、重复、负花费、漏斗逻辑、时区、过期同步、schema 变化和采集失败</p></div><div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead className="bg-[#f7f4f8] text-[#756d7b]"><tr><th className="p-3">状态</th><th className="p-3">检查</th><th className="p-3">日期</th><th className="p-3">范围</th><th className="p-3">说明</th></tr></thead><tbody>{report.issues.length?report.issues.map((issue,index)=><tr className="border-t border-[#eee9f1]" key={`${issue.code}-${index}`}><td className="p-3 font-semibold">{issue.status}</td><td className="p-3">{issue.code}</td><td className="p-3">{issue.stat_date ?? "—"}</td><td className="p-3">{issue.scope}</td><td className="max-w-xl p-3 text-[#756d7b]">{issue.message}</td></tr>):<tr><td className="p-6 text-center text-[#756d7b]" colSpan={5}>所选范围未发现异常。</td></tr>}</tbody></table></div></section>
    <section className="card mt-5 overflow-hidden"><div className="border-b border-[#eee9f1] p-5"><h2 className="font-bold">指标核对</h2><p className="mt-1 text-xs text-[#8d8491]">货币 {reconciliation.data?.currency ?? "RUB"} · spend 税口径 {reconciliation.data?.spend_tax_treatment ?? "unknown"} · 广告归因订单不等于全部店铺订单</p></div>{reconciliation.loading?<div className="p-5"><LoadingState/></div>:reconciliation.error?<div className="p-5"><ErrorState message={reconciliation.error} retry={reconciliation.reload}/></div>:<div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead className="bg-[#f7f4f8] text-[#756d7b]"><tr><th className="p-3">指标</th><th className="p-3">平台原始值</th><th className="p-3">本地值</th><th className="p-3">差异</th><th className="p-3">差异 %</th><th className="p-3">可能原因</th></tr></thead><tbody>{reconciliation.data?.items.map(item=><tr className="border-t border-[#eee9f1]" key={item.metric}><td className="p-3 font-semibold">{item.metric}</td><td className="p-3">{formatNumber(item.platform_raw_value)}</td><td className="p-3">{formatNumber(item.local_value)}</td><td className="p-3">{formatNumber(item.difference)}</td><td className="p-3">{formatPercent(item.difference_percent)}</td><td className="max-w-lg p-3 text-[#756d7b]">{item.possible_reason}</td></tr>)}</tbody></table></div>}</section>
  </AppShell>;
}
