"use client";

import { AppShell } from "@/components/app-shell";
import { CompetitorMonitorCard } from "@/components/competitor-monitor-card";
import { DataBadge, EmptyState, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import { useData } from "@/lib/use-data";
import type { PaginatedProducts } from "@/types";

export default function CompetitorPage() {
  const { data, loading, error, reload } = useData<PaginatedProducts>(
    "/products?ownership_type=competitor&page_size=100",
  );
  return <AppShell>
    <PageHeader
      eyebrow="Public observation"
      title="竞品公开监控"
      description="配置地区、关键词和保守频率，手动或定时采集公开商品与排名观察。遇到验证码或访问限制会立即停止。"
      actions={<><DataBadge type="public"/><DataBadge type="estimate"/></>}
    />
    {loading ? <LoadingState/> : error ? <ErrorState message={error} retry={reload}/> : !data?.items.length ? <div className="card"><EmptyState title="暂无竞品" description="先在商品管理中添加 competitor 类型的 Wildberries 商品。"/></div> : <div className="space-y-5">{data.items.map((product)=><CompetitorMonitorCard key={product.id} product={product}/>)}</div>}
  </AppShell>;
}
