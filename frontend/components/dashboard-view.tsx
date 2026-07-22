"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Area, AreaChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowDownToLine, Banknote, ChartNoAxesCombined, CircleDollarSign, MousePointerClick, PackageCheck, ShoppingCart, Target } from "lucide-react";
import { api, downloadReport } from "@/lib/api";
import { formatDateTime, formatMoney, formatNumber, formatPercent, formatRatio } from "@/lib/format";
import type { Dashboard } from "@/types";
import { DataBadge, EmptyState, ErrorState, LoadingState, PageHeader } from "@/components/ui";

function MetricCard({ label, value, hint, icon: Icon, tone = "purple" }: { label: string; value: string; hint: string; icon: typeof Banknote; tone?: "purple" | "green" | "amber" }) {
  const tones = { purple: "bg-purple-50 text-purple-700", green: "bg-emerald-50 text-emerald-700", amber: "bg-amber-50 text-amber-700" };
  return <div className="card p-4"><div className="flex items-start justify-between"><div><p className="text-xs font-semibold text-[#7b7180]">{label}</p><p className="mt-2 text-[22px] font-bold tracking-tight">{value}</p></div><div className={`grid h-9 w-9 place-items-center rounded-xl ${tones[tone]}`}><Icon className="h-4 w-4"/></div></div><p className="mt-2 text-[11px] text-[#9a909f]">{hint}</p></div>;
}

export function DashboardView() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const load = useCallback(async () => {
    setLoading(true); setError("");
    const params = new URLSearchParams(); if (dateFrom) params.set("date_from", dateFrom); if (dateTo) params.set("date_to", dateTo);
    try { const result = await api<Dashboard>(`/stats/dashboard?${params}`); setData(result); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "未知错误"); }
    finally { setLoading(false); }
  }, [dateFrom, dateTo]);
  useEffect(() => { void load(); }, [load]);
  const chartData = useMemo(() => data?.trend.map((item) => ({ ...item, shortDate: item.date.slice(5), drrPct: item.drr == null ? null : item.drr * 100, roasValue: item.roas })) ?? [], [data]);
  if (loading && !data) return <LoadingState label="正在汇总 30 天广告数据"/>;
  if (error && !data) return <ErrorState message={error} retry={load}/>;
  if (!data) return <EmptyState/>;
  const summary = data.summary;
  return <>
    <PageHeader eyebrow="Portfolio overview" title="广告经营仪表盘" description={`日期 ${data.date_from} — ${data.date_to} · ${data.timezone} · 缺失日期不会被折线连接`} actions={<><DataBadge type={data.source === "demo" ? "demo" : "official"}/><button className="btn-secondary flex items-center gap-2" onClick={()=>downloadReport("csv", data.date_from, data.date_to)}><ArrowDownToLine className="h-4 w-4"/>CSV</button><button className="btn-primary flex items-center gap-2" onClick={()=>downloadReport("excel", data.date_from, data.date_to)}><ArrowDownToLine className="h-4 w-4"/>Excel 报告</button></>}/>
    <div className="card mb-3 flex flex-col gap-3 p-3 sm:flex-row sm:items-center"><label className="flex items-center gap-2 text-xs font-semibold text-[#6f6675]">开始<input className="field !w-auto !py-2" type="date" value={dateFrom} onChange={(e)=>setDateFrom(e.target.value)}/></label><label className="flex items-center gap-2 text-xs font-semibold text-[#6f6675]">结束<input className="field !w-auto !py-2" type="date" value={dateTo} onChange={(e)=>setDateTo(e.target.value)}/></label><button className="btn-secondary sm:ml-auto" onClick={load}>应用日期</button><span className="text-xs text-[#8d8491]">最后成功同步 {formatDateTime(data.last_successful_sync_at)}</span></div>
    <div className="mb-5 grid gap-2 sm:grid-cols-2 xl:grid-cols-6">{[["覆盖日期",`${data.coverage_date_from ?? "未知"} — ${data.coverage_date_to ?? "未知"}`],["完整度",`${data.completeness_percent}%`],["异常",String(data.anomaly_count)],["Demo",data.is_demo?"是":"否"],["官方 API",data.official_api_data?"是":"否"],["包含估算",data.includes_estimates?"是":"否"]].map(([label,value])=><div key={label} className="rounded-xl border border-[#e8e3ec] bg-white px-3 py-2"><p className="text-[10px] font-semibold text-[#918696]">{label}</p><p className="mt-1 text-xs font-bold">{value}</p></div>)}</div>
    {error && <div className="mb-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">刷新失败，当前显示上一次数据：{error}</div>}
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <MetricCard label="广告花费" value={formatMoney(summary.spend)} hint="所选周期官方归因/演示" icon={Banknote}/><MetricCard label="广告销售额" value={formatMoney(summary.advertising_revenue)} hint="不等于全部销售收入" icon={CircleDollarSign} tone="green"/><MetricCard label="ROAS" value={formatRatio(summary.roas)} hint="广告收入 ÷ 广告花费" icon={ChartNoAxesCombined} tone="green"/><MetricCard label="DRR" value={formatPercent(summary.drr)} hint="花费 ÷ 广告收入" icon={Target} tone="amber"/><MetricCard label="曝光" value={formatNumber(summary.impressions)} hint="缺失值保留为空" icon={Target}/><MetricCard label="点击 / CTR" value={`${formatNumber(summary.clicks)} · ${formatPercent(summary.ctr)}`} hint="点击 ÷ 曝光" icon={MousePointerClick}/><MetricCard label="订单 / CPO" value={`${formatNumber(summary.orders)} · ${formatMoney(summary.cpo)}`} hint="花费 ÷ 订单" icon={PackageCheck} tone="green"/><MetricCard label="加购率" value={formatPercent(summary.add_to_cart_rate)} hint={`${formatNumber(summary.add_to_cart)} 次加购`} icon={ShoppingCart} tone="amber"/>
    </section>
    <section className="mt-5 grid gap-5 xl:grid-cols-[1.45fr_.85fr]">
      <div className="card p-5"><div className="mb-4 flex items-center justify-between"><div><h2 className="font-bold">花费与广告销售额趋势</h2><p className="mt-1 text-xs text-[#8d8491]">RUB · 缺口不插值</p></div><DataBadge type={data.source === "demo" ? "demo" : "official"}/></div><div className="h-[310px]"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData}><defs><linearGradient id="spendFill" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="#8b35bd" stopOpacity={.25}/><stop offset="95%" stopColor="#8b35bd" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="#eee9f1" vertical={false}/><XAxis dataKey="shortDate" tick={{fontSize:11,fill:"#8d8491"}} tickLine={false} axisLine={false}/><YAxis tick={{fontSize:11,fill:"#8d8491"}} tickLine={false} axisLine={false}/><Tooltip formatter={(value)=>formatMoney(Number(value))}/><Legend/><Area type="monotone" dataKey="spend" name="广告花费" stroke="#7c2db8" fill="url(#spendFill)" connectNulls={false}/><Line type="monotone" dataKey="advertising_revenue" name="广告销售额" stroke="#167c5a" dot={false} connectNulls={false}/></AreaChart></ResponsiveContainer></div></div>
      <div className="card p-5"><h2 className="font-bold">转化漏斗</h2><p className="mt-1 text-xs text-[#8d8491]">展示为不同数量级，不暗示线性关系</p><div className="mt-7 space-y-4">{[["曝光",summary.impressions,"100%","bg-purple-200"],["点击",summary.clicks,"72%","bg-purple-400"],["加购",summary.add_to_cart,"46%","bg-fuchsia-500"],["订单",summary.orders,"28%","bg-emerald-500"]].map(([label,value,width,color])=><div key={label as string}><div className="mb-1.5 flex justify-between text-xs"><span className="font-semibold">{label as string}</span><span className="text-[#7b7180]">{formatNumber(value as number)}</span></div><div className="h-2.5 rounded-full bg-[#f1edf3]"><div className={`h-full rounded-full ${color}`} style={{width: width as string}}/></div></div>)}</div><div className="mt-7 grid grid-cols-2 gap-3 border-t border-[#eee9f1] pt-5"><div><p className="text-xs text-[#8d8491]">商品</p><p className="mt-1 text-xl font-bold">{data.products_count}</p></div><div><p className="text-xs text-[#8d8491]">活动</p><p className="mt-1 text-xl font-bold">{data.campaigns_count}</p></div></div></div>
    </section>
    <section className="mt-5 card p-5"><div className="mb-4"><h2 className="font-bold">ROAS 与 DRR 趋势</h2><p className="mt-1 text-xs text-[#8d8491]">左轴 ROAS（倍数）· 右轴 DRR（百分比）</p></div><div className="h-[270px]"><ResponsiveContainer width="100%" height="100%"><LineChart data={chartData}><CartesianGrid stroke="#eee9f1" vertical={false}/><XAxis dataKey="shortDate" tick={{fontSize:11,fill:"#8d8491"}} axisLine={false} tickLine={false}/><YAxis yAxisId="left" tick={{fontSize:11,fill:"#8d8491"}} axisLine={false} tickLine={false}/><YAxis yAxisId="right" orientation="right" tick={{fontSize:11,fill:"#8d8491"}} axisLine={false} tickLine={false}/><Tooltip/><Legend/><Line yAxisId="left" dataKey="roasValue" name="ROAS" stroke="#167c5a" strokeWidth={2} dot={false} connectNulls={false}/><Line yAxisId="right" dataKey="drrPct" name="DRR %" stroke="#c26b0d" strokeWidth={2} dot={false} connectNulls={false}/></LineChart></ResponsiveContainer></div></section>
  </>;
}
