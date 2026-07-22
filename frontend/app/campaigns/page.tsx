"use client";

import { useMemo, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { DataBadge, EmptyState, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import { formatDateTime, formatMoney } from "@/lib/format";
import { useData } from "@/lib/use-data";
import type { Campaign } from "@/types";

export default function CampaignsPage(){
  const {data,loading,error,reload}=useData<Campaign[]>("/campaigns"); const [status,setStatus]=useState("all"); const [payment,setPayment]=useState("all");
  const rows=useMemo(()=>data?.filter(r=>(status==="all"||r.status===status)&&(payment==="all"||r.payment_model===payment))??[],[data,status,payment]);
  return <AppShell><PageHeader eyebrow="Campaign performance" title="活动分析" description="筛选活动状态与支付模式。预算只对自有账户显示；竞品模式绝不会生成对手预算。" actions={<DataBadge type="official"/>}/><div className="card mb-4 flex flex-wrap gap-3 p-3"><select aria-label="状态筛选" className="field !w-auto" value={status} onChange={e=>setStatus(e.target.value)}><option value="all">全部状态</option><option value="active">投放中</option><option value="paused">已暂停</option></select><select aria-label="支付模式筛选" className="field !w-auto" value={payment} onChange={e=>setPayment(e.target.value)}><option value="all">全部支付模式</option><option value="cpm">CPM</option><option value="cpc">CPC</option></select><span className="ml-auto self-center text-xs text-[#8d8491]">{rows.length} 个活动</span></div><section className="card overflow-hidden">{loading?<div className="p-5"><LoadingState/></div>:error?<div className="p-5"><ErrorState message={error} retry={reload}/></div>:!rows.length?<EmptyState title="没有符合条件的活动"/>:<div className="overflow-x-auto"><table className="data-table"><thead><tr><th>活动</th><th>状态</th><th>支付模式</th><th>日预算</th><th>总预算</th><th>最后同步</th><th>来源</th></tr></thead><tbody>{rows.map(row=><tr key={row.id}><td><p className="font-semibold">{row.campaign_name}</p><p className="mt-1 text-xs text-[#948a99]">ID {row.external_campaign_id} · {row.campaign_type}</p></td><td><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${row.status==="active"?"bg-emerald-50 text-emerald-700":"bg-slate-100 text-slate-600"}`}>{row.status}</span></td><td className="uppercase">{row.payment_model??"—"}</td><td className="font-semibold">{formatMoney(row.daily_budget)}</td><td>{formatMoney(row.total_budget)}</td><td className="text-xs text-[#7d7382]">{formatDateTime(row.last_synced_at)}</td><td><DataBadge type="demo"/></td></tr>)}</tbody></table></div>}</section></AppShell>;
}

