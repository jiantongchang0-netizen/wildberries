"use client";

import { FormEvent, useState } from "react";
import { EyeOff, KeyRound, LockKeyhole, Save, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { BrowserCaptureSettings } from "@/components/browser-capture-settings";
import { DataBadge, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useData } from "@/lib/use-data";

type Account = {
  id: number;
  display_name: string;
  token_masked: string | null;
  token_category: string;
  status: string;
  last_sync_at: string | null;
  last_successful_cursor: string | null;
  promotion_access: boolean | null;
  analytics_access: boolean | null;
  account_access: boolean | null;
  last_validated_at: string | null;
  validation_failure_reason: string | null;
  created_at: string;
};

const permissionLabel = (value: boolean | null) => value === true ? "可访问" : value === false ? "不可访问" : "未验证";

export default function SettingsPage() {
  const accounts = useData<Account[]>("/accounts");
  const [name, setName] = useState("");
  const [token, setTokenValue] = useState("");
  const [category, setCategory] = useState("promotion");
  const [message, setMessage] = useState("");
  const [validating, setValidating] = useState<number | null>(null);
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setMessage("");
    try {
      await api<Account>("/accounts", { method: "POST", body: JSON.stringify({ display_name: name, token, token_category: category }) });
      setName(""); setTokenValue(""); setMessage("Token 已加密保存；页面不会回显原文。"); await accounts.reload();
    } catch (error) { setMessage(error instanceof Error ? error.message : "保存失败"); }
  };
  const validate = async (id: number) => {
    setValidating(id); setMessage("");
    try { await api(`/accounts/${id}/validate`, { method: "POST" }); setMessage("最小只读权限验证完成。"); await accounts.reload(); }
    catch (error) { setMessage(error instanceof Error ? error.message : "验证失败"); }
    finally { setValidating(null); }
  };
  return <AppShell>
    <PageHeader eyebrow="Configuration" title="设置" description="配置 Seller API 凭据并独立验证 Promotion、Analytics 与账户只读权限。" actions={<DataBadge type="official"/>}/>
    <div className="grid gap-5 xl:grid-cols-[1fr_1.2fr]">
      <section className="card p-5">
        <div className="mb-5 flex items-center gap-3"><div className="grid h-10 w-10 place-items-center rounded-xl bg-purple-50 text-purple-700"><KeyRound className="h-5 w-5"/></div><div><h2 className="font-bold">Wildberries Seller API Token</h2><p className="text-xs text-[#8d8491]">仅用于你有权访问的自有账户</p></div></div>
        <form onSubmit={submit} className="space-y-4">
          <label className="block text-xs font-semibold">账户显示名称<input className="field mt-1.5" required value={name} onChange={event=>setName(event.target.value)} placeholder="例如：主店铺"/></label>
          <label className="block text-xs font-semibold">Token 类别<select className="field mt-1.5" value={category} onChange={event=>setCategory(event.target.value)}><option value="promotion">Promotion</option><option value="analytics">Analytics</option><option value="combined">Combined / 多类别</option></select></label>
          <label className="block text-xs font-semibold">API Token<div className="relative mt-1.5"><input aria-label="API Token" className="field pr-10" required minLength={10} type="password" value={token} onChange={event=>setTokenValue(event.target.value)} placeholder="不会写入日志"/><EyeOff className="absolute right-3 top-3 h-4 w-4 text-[#968c9b]"/></div></label>
          <button className="btn-primary flex items-center gap-2"><Save className="h-4 w-4"/>加密保存</button>
        </form>
        {message&&<p className="mt-4 rounded-xl bg-[#f6f0f8] p-3 text-xs text-[#633178]">{message}</p>}
        <div className="mt-5 flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs leading-5 text-amber-900"><LockKeyhole className="mt-0.5 h-4 w-4 shrink-0"/><p>生产环境必须使用独立 Fernet 密钥。Token 不返回前端，这里只保存服务端掩码。</p></div>
      </section>
      <section className="card overflow-hidden">
        <div className="border-b border-[#eee9f1] p-5"><h2 className="font-bold">已配置账户</h2><p className="mt-1 text-xs text-[#8d8491]">权限状态来自最小只读接口验证，不把权限不足误报为服务宕机</p></div>
        {accounts.loading?<div className="p-5"><LoadingState/></div>:accounts.error?<div className="p-5"><ErrorState message={accounts.error} retry={accounts.reload}/></div>:<div className="divide-y divide-[#eee9f1]">{accounts.data?.length?accounts.data.map(account=><div className="p-5" key={account.id}>
          <div className="flex items-start justify-between gap-3"><div><p className="font-bold">{account.display_name}</p><p className="mt-1 text-xs text-[#8d8491]">{account.token_category} · {account.token_masked ?? "掩码不可用"}</p></div><button className="btn-secondary text-xs" disabled={validating===account.id} onClick={()=>validate(account.id)}>{validating===account.id?"验证中":"验证权限"}</button></div>
          <div className="mt-3 grid grid-cols-3 gap-2 text-xs"><div><p className="text-[#968c9b]">Promotion</p><p className="font-semibold">{permissionLabel(account.promotion_access)}</p></div><div><p className="text-[#968c9b]">Analytics</p><p className="font-semibold">{permissionLabel(account.analytics_access)}</p></div><div><p className="text-[#968c9b]">Account</p><p className="font-semibold">{permissionLabel(account.account_access)}</p></div></div>
          <p className="mt-3 text-xs text-[#978e9c]">最后验证 {formatDateTime(account.last_validated_at)} · 最后同步 {formatDateTime(account.last_sync_at)}</p>
          {account.validation_failure_reason&&<p className="mt-2 rounded-lg bg-rose-50 p-2 text-xs text-rose-700">{account.validation_failure_reason}</p>}
        </div>):<div className="p-8 text-center text-sm text-[#8d8491]">尚未配置真实账户；Demo 模式可正常运行。</div>}</div>}
      </section>
    </div>
    <BrowserCaptureSettings/>
    <section className="card mt-5 p-5"><div className="mb-4 flex items-center gap-3"><ShieldCheck className="h-5 w-5 text-emerald-700"/><h2 className="font-bold">安全默认值</h2></div><p className="text-sm text-[#756d7b]">默认时区 Europe/Moscow，货币 RUB，官方接口只读，公开采集默认关闭。Bearer 会话不使用 Cookie，因此当前 API 不暴露基于 Cookie 的 CSRF 面。</p></section>
  </AppShell>;
}
