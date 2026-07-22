"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { BarChart3, Boxes, ChevronRight, CircleGauge, DatabaseZap, FileSearch, KeyRound, Lightbulb, LogOut, Settings, ShieldAlert, ShieldCheck, Tags } from "lucide-react";
import { clearToken, getToken } from "@/lib/api";
import { DataBadge } from "@/components/ui";

const navigation = [
  { href: "/dashboard", label: "仪表盘", icon: CircleGauge },
  { href: "/products", label: "商品管理", icon: Boxes },
  { href: "/products/own", label: "自有商品", icon: ShieldCheck },
  { href: "/products/competitor", label: "竞品监控", icon: FileSearch },
  { href: "/campaigns", label: "活动分析", icon: BarChart3 },
  { href: "/keywords", label: "关键词与搜索簇", icon: Tags },
  { href: "/recommendations", label: "推荐中心", icon: Lightbulb },
  { href: "/data-quality", label: "数据质量", icon: ShieldAlert },
  { href: "/system", label: "同步与系统状态", icon: DatabaseZap },
  { href: "/settings", label: "设置", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  useEffect(() => { if (!getToken()) router.replace("/login"); }, [router]);
  const logout = () => { clearToken(); router.push("/login"); };
  return <div className="min-h-screen">
    <aside className="desktop-nav fixed inset-y-0 left-0 z-30 w-[248px] bg-[#261330] px-4 py-5 text-white">
      <div className="flex items-center gap-3 px-2 pb-6">
        <div className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-[#9e3bcc] to-[#d52379] font-black">WB</div>
        <div><p className="font-bold tracking-tight">Ad Intelligence</p><p className="text-[11px] text-white/55">广告洞察工作台</p></div>
      </div>
      <div className="mb-4 rounded-xl border border-white/10 bg-white/[.06] p-3"><div className="flex items-center gap-2 text-xs font-semibold text-[#f0d8f9]"><KeyRound className="h-3.5 w-3.5" />本地管理员空间</div><p className="mt-1.5 text-[11px] leading-5 text-white/45">只读模式 · Europe/Moscow</p></div>
      <nav className="space-y-1">
        {navigation.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || (href !== "/dashboard" && pathname.startsWith(`${href}/`));
          return <Link key={href} href={href} className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-[13px] font-medium transition-colors ${active ? "bg-white text-[#32133d]" : "text-white/68 hover:bg-white/8 hover:text-white"}`}><Icon className="h-4 w-4" />{label}{active && <ChevronRight className="ml-auto h-3.5 w-3.5" />}</Link>;
        })}
      </nav>
      <button onClick={logout} className="absolute bottom-5 left-4 right-4 flex items-center gap-3 rounded-xl border border-white/10 px-3 py-2.5 text-sm text-white/60 hover:bg-white/8 hover:text-white"><LogOut className="h-4 w-4" />退出</button>
    </aside>
    <main className="app-main min-h-screen md:ml-[248px]">
      <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-[#e8e3ec] bg-[#f7f5f8]/95 px-5 backdrop-blur md:px-8"><div><p className="text-xs font-semibold text-[#7b7180]">WB Ad Intelligence</p><p className="text-[11px] text-[#a097a5]">数据最后同步状态以页面显示为准</p></div><div className="flex items-center gap-2"><DataBadge type="demo" /><span className="hidden text-xs text-[#7b7180] sm:inline">所有写操作已禁用</span></div></header>
      <div className="mx-auto max-w-[1540px] p-5 md:p-8">{children}</div>
    </main>
  </div>;
}
