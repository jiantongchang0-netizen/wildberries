"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, BarChart3, Eye, LockKeyhole, ShieldCheck } from "lucide-react";
import { api, setToken } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("demo-admin");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setError(""); setLoading(true);
    try {
      const result = await api<{ access_token: string }>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
      setToken(result.access_token); router.push("/dashboard");
    } catch (caught) { setError(caught instanceof Error ? caught.message : "登录失败"); }
    finally { setLoading(false); }
  };
  return <main className="subtle-grid grid min-h-screen place-items-center bg-[#211029] p-5">
    <div className="grid w-full max-w-5xl overflow-hidden rounded-[28px] border border-white/10 bg-white shadow-2xl lg:grid-cols-[1.15fr_.85fr]">
      <section className="relative hidden min-h-[640px] flex-col justify-between overflow-hidden bg-[#31133f] p-12 text-white lg:flex">
        <div className="absolute -right-24 -top-28 h-96 w-96 rounded-full bg-[#b73bca]/25 blur-3xl" />
        <div className="relative"><div className="mb-12 grid h-12 w-12 place-items-center rounded-2xl bg-gradient-to-br from-[#9e3bcc] to-[#da247b] font-black">WB</div><p className="text-xs font-bold uppercase tracking-[.2em] text-fuchsia-200/70">Commerce intelligence</p><h1 className="mt-4 max-w-md text-4xl font-bold leading-tight tracking-tight">把广告、商品与公开竞争信号放在同一张图里。</h1><p className="mt-5 max-w-lg text-base leading-7 text-white/58">分析自有店铺官方数据，跟踪竞品公开变化。所有估算都有样本、证据和置信度。</p></div>
        <div className="relative grid gap-3 sm:grid-cols-3">{[[BarChart3,"广告效率"],[Eye,"公开观察"],[ShieldCheck,"默认只读"]].map(([Icon,label]) => { const C = Icon as typeof BarChart3; return <div key={label as string} className="rounded-2xl border border-white/10 bg-white/[.06] p-4"><C className="mb-3 h-5 w-5 text-fuchsia-300"/><p className="text-sm font-semibold">{label as string}</p></div>; })}</div>
      </section>
      <section className="flex min-h-[640px] flex-col justify-center p-8 sm:p-12">
        <div className="mx-auto w-full max-w-sm"><div className="mb-8"><div className="mb-4 grid h-11 w-11 place-items-center rounded-xl bg-[#f1e8f5] text-[#7c2db8] lg:hidden"><LockKeyhole className="h-5 w-5"/></div><h2 className="text-2xl font-bold tracking-tight">进入分析工作台</h2><p className="mt-2 text-sm leading-6 text-[#756d7b]">MVP 使用本地管理员身份验证。生产部署前请更换所有默认凭据。</p></div>
          <form onSubmit={submit} className="space-y-5"><label className="block"><span className="mb-1.5 block text-sm font-semibold">管理员账号</span><input aria-label="管理员账号" className="field" value={username} onChange={(e)=>setUsername(e.target.value)} autoComplete="username"/></label><label className="block"><span className="mb-1.5 block text-sm font-semibold">密码</span><input aria-label="密码" className="field" value={password} onChange={(e)=>setPassword(e.target.value)} type="password" autoComplete="current-password"/></label>{error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}<button disabled={loading} className="btn-primary flex w-full items-center justify-center gap-2 py-3 disabled:opacity-60">{loading ? "正在验证…" : "登录"}<ArrowRight className="h-4 w-4"/></button></form>
          <div className="mt-8 rounded-xl border border-purple-100 bg-purple-50/70 p-4 text-xs leading-5 text-purple-900"><strong>Demo 凭据：</strong> admin / demo-admin。演示数据不会被误认为真实 Wildberries 数据。</div>
        </div>
      </section>
    </div>
  </main>;
}

