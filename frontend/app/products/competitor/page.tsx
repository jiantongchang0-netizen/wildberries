"use client";

import { useEffect, useState } from "react";
import { Chrome } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { DataBadge, EmptyState, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { useData } from "@/lib/use-data";
import { formatDateTime, formatMoney } from "@/lib/format";
import type { PaginatedProducts } from "@/types";

type Activity={product_id:number;score:number|null;confidence:"low"|"medium"|"high";sample_count:number;last_observed_at:string|null;formula:string;disclaimer:string};
export default function CompetitorPage(){
  const {data,loading,error,reload}=useData<PaginatedProducts>("/products?ownership_type=competitor&page_size=100"); const [activities,setActivities]=useState<Record<number,Activity>>({});
  useEffect(()=>{if(data?.items.length) Promise.all(data.items.map(p=>api<Activity>(`/competitors/${p.id}/activity`))).then(rows=>setActivities(Object.fromEntries(rows.map(r=>[r.product_id,r])))).catch(()=>{});},[data]);
  return <AppShell><PageHeader eyebrow="Public observation" title="竞品公开监控" description="仅展示公开可见的价格、评价、排名和明确推广标签。活跃度不会被换算成费用、预算、CPC 或出价。" actions={<><DataBadge type="public"/><DataBadge type="estimate"/></>}/><section className="card mb-5 flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between"><div className="flex gap-3"><Chrome className="mt-0.5 h-5 w-5 shrink-0 text-purple-700"/><div><h2 className="font-bold">安装浏览器采集助手</h2><p className="mt-1 text-sm text-[#756d7b]">实验性自动采集受到 Wildberries browser_check 限制。请在正常 Chrome 中打开页面并主动点击扩展读取、预览、确认保存。</p></div></div><a className="btn-secondary shrink-0" href="/settings">前往设置与配对</a></section>{loading?<LoadingState/>:error?<ErrorState message={error} retry={reload}/>:!data?.items.length?<div className="card"><EmptyState title="暂无竞品"/></div>:<div className="grid gap-4 lg:grid-cols-3">{data.items.map(product=>{const activity=activities[product.id];return <article key={product.id} className="card p-5"><div className="flex items-start justify-between"><div><p className="text-xs font-semibold text-sky-700">公开观察 · Москва</p><h2 className="mt-2 min-h-12 font-bold leading-6">{product.title??`nmId ${product.nm_id}`}</h2></div><DataBadge type="public"/></div><div className="mt-5 flex items-end justify-between rounded-2xl bg-[#faf7fc] p-4"><div><p className="text-xs text-[#887e8d]">公开投放活跃度</p><p className="mt-1 text-3xl font-black text-[#6f269e]">{activity?.score??"—"}<span className="text-sm font-semibold text-[#998da0]"> / 100</span></p></div><DataBadge type="estimate"/></div><div className="mt-4 grid grid-cols-2 gap-3"><div><p className="text-[11px] text-[#918796]">价格</p><p className="mt-1 font-bold">{formatMoney(product.current_price)}</p></div><div><p className="text-[11px] text-[#918796]">样本 / 置信度</p><p className="mt-1 font-bold">{activity?`${activity.sample_count} / ${activity.confidence}`:"读取中"}</p></div></div><div className="mt-4 border-t border-[#eee9f1] pt-4 text-xs leading-5 text-[#756d7b]"><p>{activity?.formula??"正在计算公式…"}</p><p className="mt-2 text-[#9a671d]">{activity?.disclaimer??"估算，不是财务事实。"}</p><p className="mt-2 text-[#99909e]">最后观察 {formatDateTime(activity?.last_observed_at)}</p></div></article>})}</div>}</AppShell>;
}

