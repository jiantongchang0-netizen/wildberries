"use client";

import { useEffect, useMemo, useState } from "react";
import { Play, RefreshCw, Save, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api";
import { formatDateTime, formatMoney } from "@/lib/format";
import { useData } from "@/lib/use-data";
import { DataBadge, ErrorState, LoadingState } from "@/components/ui";
import type {
  CollectionJob,
  CompetitorCollectionStatus,
  CompetitorMonitoringConfig,
  Product,
} from "@/types";

const finalStatuses = new Set(["success", "partial_success", "failed", "blocked", "cancelled"]);
const frequencyLabels = {
  manual: "仅手动",
  daily: "每天一次",
  twice_daily: "每天两次",
  weekly: "每周一次",
};
const statusLabels: Record<string, string> = {
  queued: "排队中",
  running: "采集中",
  success: "成功",
  partial_success: "部分成功",
  failed: "失败",
  blocked: "访问受限",
  cancelled: "已取消",
  not_found: "关键词搜索未找到商品",
  parsing_failed: "页面结构变化",
};
const confidenceLabels = { low: "低", medium: "中", high: "高" };

type FormState = Pick<
  CompetitorMonitoringConfig,
  | "enabled"
  | "region"
  | "collection_frequency"
  | "max_search_pages"
  | "collect_product_page"
  | "collect_search_position"
  | "save_evidence"
> & { keywordsText: string };

function formFromConfig(config: CompetitorMonitoringConfig): FormState {
  return {
    enabled: config.enabled,
    region: config.region,
    keywordsText: config.keywords.join("\n"),
    collection_frequency: config.collection_frequency,
    max_search_pages: config.max_search_pages,
    collect_product_page: config.collect_product_page,
    collect_search_position: config.collect_search_position,
    save_evidence: config.save_evidence,
  };
}

function jobClass(status: string) {
  if (status === "success") return "bg-emerald-50 text-emerald-700";
  if (status === "failed" || status === "blocked") return "bg-rose-50 text-rose-700";
  return "bg-amber-50 text-amber-700";
}

function evidenceName(path: string | null) {
  return path?.split(/[\\/]/).pop() ?? null;
}

export function CompetitorMonitorCard({ product }: { product: Product }) {
  const { data, loading, error, reload } = useData<CompetitorCollectionStatus>(
    `/competitors/${product.id}/collection-status`,
  );
  const [form, setForm] = useState<FormState | null>(null);
  const [saving, setSaving] = useState(false);
  const [collecting, setCollecting] = useState(false);
  const [message, setMessage] = useState("");
  const [activeJob, setActiveJob] = useState<CollectionJob | null>(null);

  useEffect(() => {
    if (data?.config) setForm(formFromConfig(data.config));
    if (data?.latest_job) setActiveJob(data.latest_job);
  }, [data]);

  useEffect(() => {
    if (!activeJob || finalStatuses.has(activeJob.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const current = await api<CollectionJob>(`/collection-jobs/${activeJob.id}`);
        setActiveJob(current);
        if (finalStatuses.has(current.status)) {
          window.clearInterval(timer);
          setCollecting(false);
          await reload();
        }
      } catch {
        window.clearInterval(timer);
        setCollecting(false);
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [activeJob, reload]);

  const active = activeJob && !finalStatuses.has(activeJob.status);
  const keywordCount = useMemo(
    () => form?.keywordsText.split(/\n|,/).map((item) => item.trim()).filter(Boolean).length ?? 0,
    [form?.keywordsText],
  );

  if (loading && !data) return <LoadingState label="正在读取竞品监控状态" />;
  if (error || !data || !form) return <ErrorState message={error || "监控状态不可用"} retry={reload} />;

  const save = async () => {
    setSaving(true); setMessage("");
    try {
      const keywords = form.keywordsText.split(/\n|,/).map((item) => item.trim()).filter(Boolean);
      const saved = await api<CompetitorMonitoringConfig>(
        `/competitors/${product.id}/monitoring-config`,
        {
          method: "PATCH",
          body: JSON.stringify({ ...form, keywords, keywordsText: undefined }),
        },
      );
      setForm(formFromConfig(saved));
      setMessage("监控设置已保存");
      await reload();
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "设置保存失败");
    } finally {
      setSaving(false);
    }
  };

  const collect = async () => {
    setCollecting(true); setMessage("");
    try {
      const queued = await api<{job_id: number; status: CollectionJob["status"]}>(
        `/competitors/${product.id}/collect`,
        { method: "POST", body: "{}" },
      );
      const current = await api<CollectionJob>(`/collection-jobs/${queued.job_id}`);
      setActiveJob(current);
      setMessage(`采集任务 #${queued.job_id} 已创建`);
      if (finalStatuses.has(current.status)) {
        setCollecting(false);
        await reload();
      }
    } catch (caught) {
      setCollecting(false);
      setMessage(caught instanceof Error ? caught.message : "采集任务创建失败");
    }
  };

  return <article className="card overflow-hidden">
    <header className="flex flex-col gap-3 border-b border-[#eee9f1] p-5 lg:flex-row lg:items-start lg:justify-between">
      <div>
        <div className="flex flex-wrap items-center gap-2"><DataBadge type="public"/><DataBadge type="estimate"/>{!data.snapshots.length&&<DataBadge type="missing"/>}</div>
        <h2 className="mt-3 text-lg font-bold">{data.product.title ?? `nmId ${data.product.nm_id}`}</h2>
        <p className="mt-1 text-xs text-[#8d8491]">地区 {data.config.region} · 公开页面观察，不是官方 API 数据</p>
      </div>
      <button className="btn-secondary flex items-center gap-2" onClick={()=>void reload()}><RefreshCw className="h-4 w-4"/>刷新</button>
    </header>

    {!data.public_collection_enabled&&<div className="m-5 flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><ShieldAlert className="mt-0.5 h-5 w-5 shrink-0"/><div><p className="font-bold">公开采集未启用</p><p className="mt-1">可以保存设置，但“立即采集”保持禁用。启用前不会访问 Wildberries。</p></div></div>}
    {data.config.auto_paused&&<div className="mx-5 mt-5 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">连续失败达到阈值，自动监控已暂停。检查失败原因后可重新启用。</div>}

    <div className="grid gap-5 p-5 xl:grid-cols-[.9fr_1.1fr]">
      <section>
        <h3 className="font-bold">监控设置</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <label className="text-xs font-semibold">地区<input aria-label="地区" className="field mt-1" value={form.region} onChange={(event)=>setForm({...form,region:event.target.value})}/></label>
          <label className="text-xs font-semibold">采集频率<select aria-label="采集频率" className="field mt-1" value={form.collection_frequency} onChange={(event)=>setForm({...form,collection_frequency:event.target.value as FormState["collection_frequency"]})}>{Object.entries(frequencyLabels).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
          <label className="text-xs font-semibold">最大搜索页数<input aria-label="最大搜索页数" className="field mt-1" type="number" min={1} max={3} value={form.max_search_pages} onChange={(event)=>setForm({...form,max_search_pages:Number(event.target.value)})}/></label>
          <label className="flex items-center gap-2 pt-5 text-sm"><input type="checkbox" checked={form.enabled} onChange={(event)=>setForm({...form,enabled:event.target.checked})}/>启用自动监控</label>
        </div>
        <label className="mt-3 block text-xs font-semibold">关键词（每行一个，最多 20 个）<textarea aria-label="关键词" className="field mt-1 min-h-28" value={form.keywordsText} onChange={(event)=>setForm({...form,keywordsText:event.target.value})}/><span className="mt-1 block font-normal text-[#8d8491]">当前 {keywordCount} 个；未配置时只采集商品页面。</span></label>
        <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
          <label className="flex items-center gap-2"><input type="checkbox" checked={form.collect_product_page} onChange={(event)=>setForm({...form,collect_product_page:event.target.checked})}/>采集商品页面</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={form.collect_search_position} onChange={(event)=>setForm({...form,collect_search_position:event.target.checked})}/>采集关键词排名</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={form.save_evidence} onChange={(event)=>setForm({...form,save_evidence:event.target.checked})}/>保存脱敏证据</label>
        </div>
        <div className="mt-4 flex flex-wrap gap-2"><button className="btn-secondary flex items-center gap-2" disabled={saving} onClick={()=>void save()}><Save className="h-4 w-4"/>{saving?"保存中…":"保存设置"}</button><button className="btn-primary flex items-center gap-2 disabled:cursor-not-allowed disabled:opacity-50" disabled={!data.public_collection_enabled||Boolean(active)||collecting} onClick={()=>void collect()}><Play className="h-4 w-4"/>{active||collecting?"采集中…":"立即采集"}</button></div>
        {message&&<p role="status" className="mt-3 text-sm text-[#6f269e]">{message}</p>}
      </section>

      <section>
        <h3 className="font-bold">状态与活跃度</h3>
        <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3">
          <div className="rounded-xl bg-[#faf7fc] p-3"><p className="text-xs text-[#887e8d]">活跃度</p><p className="mt-1 text-2xl font-black text-[#6f269e]">{data.activity.score ?? "—"}<span className="text-xs"> / 100</span></p></div>
          <div className="rounded-xl bg-[#faf7fc] p-3"><p className="text-xs text-[#887e8d]">样本 / 时间点</p><p className="mt-1 font-bold">{data.activity.sample_count} / {data.activity.distinct_timepoints}</p></div>
          <div className="rounded-xl bg-[#faf7fc] p-3"><p className="text-xs text-[#887e8d]">置信度</p><p className="mt-1 font-bold">{confidenceLabels[data.activity.confidence]}</p></div>
          <div className="rounded-xl bg-[#faf7fc] p-3"><p className="text-xs text-[#887e8d]">采集字段</p><p className="mt-1 font-bold">{data.collected_field_count}</p></div>
          <div className="rounded-xl bg-[#faf7fc] p-3"><p className="text-xs text-[#887e8d]">连续失败</p><p className="mt-1 font-bold">{data.config.consecutive_failures}</p></div>
          <div className="rounded-xl bg-[#faf7fc] p-3"><p className="text-xs text-[#887e8d]">关键词</p><p className="mt-1 font-bold">{data.config.keywords.length}</p></div>
        </div>
        <p className="mt-3 text-sm text-[#756d7b]">{data.activity.explanation}</p>
        <p className="mt-2 text-xs text-amber-800">{data.activity.disclaimer}</p>
        <details className="mt-3 rounded-lg bg-[#faf7fc] p-3 text-xs"><summary className="cursor-pointer font-semibold">查看计算依据</summary><p className="mt-2 text-[#756d7b]">{data.activity.formula}</p></details>
        <dl className="mt-4 grid gap-2 text-xs sm:grid-cols-2"><div><dt className="text-[#918796]">观察日期范围</dt><dd>{data.activity.first_observed_at&&data.activity.last_observed_at?`${formatDateTime(data.activity.first_observed_at)} 至 ${formatDateTime(data.activity.last_observed_at)}`:"尚无有效观察"}</dd></div><div><dt className="text-[#918796]">最后采集</dt><dd>{formatDateTime(data.config.last_collected_at)}</dd></div><div><dt className="text-[#918796]">下次计划</dt><dd>{formatDateTime(data.config.next_collection_at)}</dd></div></dl>
        {activeJob&&<div className="mt-4 rounded-xl border border-[#eee9f1] p-3 text-sm"><div className="flex items-center justify-between"><span className="font-semibold">任务 #{activeJob.id}</span><span className={`rounded-full px-2 py-1 text-xs font-semibold ${jobClass(activeJob.status)}`}>{statusLabels[activeJob.status]??activeJob.status}</span></div>{activeJob.error_message&&<p className="mt-2 text-rose-700">{activeJob.error_message}</p>}<p className="mt-2 text-xs text-[#8d8491]">新增 {activeJob.records_created} · 更新 {activeJob.records_updated} · {activeJob.duration_ms==null?"耗时未知":`${activeJob.duration_ms} ms`}</p>{evidenceName(activeJob.evidence_path)&&<p className="mt-1 text-xs text-sky-700">证据：{evidenceName(activeJob.evidence_path)}</p>}</div>}
      </section>
    </div>

    <section className="border-t border-[#eee9f1] p-5"><h3 className="font-bold">快照历史</h3><div className="mt-3 overflow-x-auto"><table className="data-table"><thead><tr><th>时间</th><th>价格</th><th>折扣</th><th>评分 / 评论</th><th>公开促销标签</th><th>内容版本</th><th>状态</th></tr></thead><tbody>{data.snapshots.length?data.snapshots.map((row)=><tr key={row.id}><td>{formatDateTime(row.observed_at)}</td><td>{formatMoney(row.price)}</td><td>{row.discount_percent==null?"—":`${(row.discount_percent*100).toFixed(1)}%`}</td><td>{row.rating??"—"} / {row.review_count??"—"}</td><td>{row.promotion_labels?.join("、")||"—"}</td><td className="font-mono text-xs">{row.payload_hash?.slice(0,8)??"—"}</td><td>{statusLabels[row.collection_status]??row.collection_status}</td></tr>):<tr><td colSpan={7}>暂无公开商品快照</td></tr>}</tbody></table></div></section>
    <section className="border-t border-[#eee9f1] p-5"><h3 className="font-bold">关键词排名历史</h3><p className="mt-1 text-xs text-[#8d8491]">结果受地区、时间、未登录状态和个性化影响；推广位无法可靠识别时保持未知。</p><div className="mt-3 overflow-x-auto"><table className="data-table"><thead><tr><th>时间</th><th>关键词</th><th>地区</th><th>自然排名</th><th>公开推广标识</th><th>页码</th><th>状态</th><th>证据</th></tr></thead><tbody>{data.rankings.length?data.rankings.map((row)=><tr key={row.id}><td>{formatDateTime(row.observed_at)}</td><td>{row.keyword}</td><td>{row.region}</td><td>{row.organic_position??"未找到"}</td><td>{row.sponsored_detected==null?"未知":row.sponsored_detected?"检测到":"未检测到"}</td><td>{row.page_number??"—"}</td><td>{statusLabels[row.collection_status]??row.collection_status}</td><td>{row.evidence?<details><summary className="cursor-pointer text-sky-700">查看证据</summary><pre className="mt-2 max-w-72 whitespace-pre-wrap text-[10px]">{JSON.stringify(row.evidence,null,2)}</pre></details>:"—"}</td></tr>):<tr><td colSpan={8}>暂无关键词排名观察</td></tr>}</tbody></table></div></section>
  </article>;
}
