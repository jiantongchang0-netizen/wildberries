"use client";

import { AppShell } from "@/components/app-shell";
import { DataBadge, EmptyState, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import { useData } from "@/lib/use-data";
import { formatMoney } from "@/lib/format";
import type { PaginatedProducts } from "@/types";

export default function OwnProductsPage() {
  const {data,loading,error,reload}=useData<PaginatedProducts>("/products?ownership_type=own&page_size=100");
  return <AppShell><PageHeader eyebrow="Official seller data" title="自有商品分析" description="活动、搜索簇和销售漏斗只来自用户授权的官方 Seller API；当前演示模式使用明确标记的 fixtures。" actions={<DataBadge type="official"/>}/>{loading?<LoadingState/>:error?<ErrorState message={error} retry={reload}/>:!data?.items.length?<div className="card"><EmptyState/></div>:<div className="grid gap-4 lg:grid-cols-3">{data.items.map(product=><article className="card overflow-hidden" key={product.id}><div className="h-1 bg-gradient-to-r from-[#7c2db8] to-[#d12678]"/><div className="p-5"><div className="flex items-start justify-between gap-3"><div><p className="text-xs font-semibold text-[#8c3caa]">nmId {product.nm_id}</p><h2 className="mt-2 min-h-12 text-base font-bold leading-6">{product.title??"商品信息待首次同步"}</h2></div><DataBadge type={product.title?"demo":"missing"}/></div><div className="mt-5 grid grid-cols-3 gap-3 border-t border-[#eee9f1] pt-4"><div><p className="text-[11px] text-[#918796]">当前价</p><p className="mt-1 font-bold">{formatMoney(product.current_price)}</p></div><div><p className="text-[11px] text-[#918796]">评分</p><p className="mt-1 font-bold">{product.rating??"—"}</p></div><div><p className="text-[11px] text-[#918796]">评论</p><p className="mt-1 font-bold">{product.review_count??"—"}</p></div></div><div className="mt-4 rounded-xl bg-[#faf8fb] p-3 text-xs text-[#756d7b]">广告趋势与活动关联已在仪表盘和活动分析页聚合显示。</div></div></article>)}</div>}</AppShell>;
}

