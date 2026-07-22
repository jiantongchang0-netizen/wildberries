"use client";

import { FormEvent, useState } from "react";
import { CirclePlus, ExternalLink, Layers3 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { DataBadge, EmptyState, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { useData } from "@/lib/use-data";
import type { PaginatedProducts } from "@/types";

type ImportResult = { parsed: { input: string; is_valid: boolean; nm_id: number | null; reason: string | null; duplicate: boolean }; product: { id: number } | null };

export default function ProductsPage() {
  const { data, loading, error, reload } = useData<PaginatedProducts>("/products?page_size=100");
  const [inputs, setInputs] = useState("");
  const [ownership, setOwnership] = useState<"own"|"competitor">("own");
  const [results, setResults] = useState<ImportResult[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setSubmitting(true);
    try { const list = inputs.split(/\n|,/).map(v=>v.trim()).filter(Boolean); setResults(await api<ImportResult[]>("/products", { method:"POST", body:JSON.stringify({ inputs:list, ownership_type:ownership }) })); await reload(); }
    finally { setSubmitting(false); }
  };
  return <AppShell>
    <PageHeader eyebrow="Catalog" title="商品管理" description="批量添加标准链接、带查询参数的链接或直接 nmId。解析器只接受 Wildberries 域名，不会访问任意外部 URL。" actions={<DataBadge type="demo"/>}/>
    <div className="grid gap-5 xl:grid-cols-[.72fr_1.28fr]">
      <form onSubmit={submit} className="card self-start p-5"><div className="mb-4 flex items-center gap-3"><div className="grid h-9 w-9 place-items-center rounded-xl bg-purple-50 text-purple-700"><CirclePlus className="h-4 w-4"/></div><div><h2 className="font-bold">添加商品</h2><p className="text-xs text-[#8d8491]">每行一个链接或 nmId，最多 100 条</p></div></div><textarea aria-label="商品链接" required className="field min-h-36 resize-y" placeholder={"https://www.wildberries.ru/catalog/12345678/detail.aspx\n87654321"} value={inputs} onChange={(e)=>setInputs(e.target.value)}/><label className="mt-4 block text-xs font-semibold text-[#6f6675]">数据模式<select className="field mt-1.5" value={ownership} onChange={(e)=>setOwnership(e.target.value as typeof ownership)}><option value="own">自有商品 · 官方 API</option><option value="competitor">竞品 · 公开观察</option></select></label><button disabled={submitting} className="btn-primary mt-4 w-full">{submitting ? "正在解析…" : "解析并保存"}</button>{results.length>0&&<div className="mt-4 space-y-2">{results.map((result,index)=><div key={`${result.parsed.input}-${index}`} className={`rounded-xl border p-3 text-xs ${result.parsed.is_valid ? "border-emerald-200 bg-emerald-50" : "border-rose-200 bg-rose-50"}`}><p className="truncate font-semibold">{result.parsed.input}</p><p className="mt-1 opacity-75">{result.parsed.is_valid ? `nmId ${result.parsed.nm_id}${result.parsed.duplicate ? " · 已存在" : " · 已保存"}` : result.parsed.reason}</p></div>)}</div>}</form>
      <section className="card overflow-hidden"><div className="flex items-center justify-between border-b border-[#eee9f1] p-5"><div><h2 className="font-bold">已管理商品</h2><p className="mt-1 text-xs text-[#8d8491]">共 {data?.total ?? 0} 个商品</p></div><Layers3 className="h-5 w-5 text-[#8c3caa]"/></div>{loading ? <div className="p-5"><LoadingState/></div> : error ? <div className="p-5"><ErrorState message={error} retry={reload}/></div> : !data?.items.length ? <EmptyState title="尚未添加商品" description="从左侧添加一个 Wildberries 商品链接。"/> : <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>商品</th><th>类型</th><th>价格</th><th>评分 / 评论</th><th>更新</th><th></th></tr></thead><tbody>{data.items.map(product=><tr key={product.id}><td><p className="max-w-[300px] truncate font-semibold">{product.title ?? `nmId ${product.nm_id}`}</p><p className="mt-1 text-xs text-[#948a99]">{product.brand ?? "品牌无数据"} · {product.nm_id}</p></td><td><DataBadge type={product.ownership_type === "own" ? (product.title ? "demo" : "official") : "public"}/></td><td className="font-semibold">{formatMoney(product.current_price)}</td><td>{product.rating ?? "—"} / {product.review_count ?? "—"}</td><td className="text-xs text-[#7d7382]">{new Date(product.updated_at).toLocaleDateString("zh-CN")}</td><td><a aria-label="打开 Wildberries 商品" href={product.wb_url} target="_blank" rel="noreferrer" className="text-[#7c2db8]"><ExternalLink className="h-4 w-4"/></a></td></tr>)}</tbody></table></div>}</section>
    </div>
  </AppShell>;
}

