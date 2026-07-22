import { AlertTriangle, Database, LoaderCircle } from "lucide-react";

export function DataBadge({ type }: { type: "official" | "public" | "estimate" | "demo" | "missing" }) {
  const labels = {
    official: "官方 API 数据",
    public: "公开观察数据",
    estimate: "估算",
    demo: "演示数据",
    missing: "无数据",
  };
  const colors = {
    official: "bg-emerald-50 text-emerald-700 border-emerald-200",
    public: "bg-sky-50 text-sky-700 border-sky-200",
    estimate: "bg-amber-50 text-amber-700 border-amber-200",
    demo: "bg-fuchsia-50 text-fuchsia-700 border-fuchsia-200",
    missing: "bg-slate-50 text-slate-600 border-slate-200",
  };
  return <span className={`inline-flex items-center rounded-full border px-2.5 py-1 text-[11px] font-semibold ${colors[type]}`}>{labels[type]}</span>;
}

export function LoadingState({ label = "正在读取数据" }: { label?: string }) {
  return <div className="card flex min-h-52 items-center justify-center gap-3 text-[#766d7b]"><LoaderCircle className="h-5 w-5 animate-spin" />{label}</div>;
}

export function ErrorState({ message, retry }: { message: string; retry?: () => void }) {
  return <div className="card flex min-h-52 flex-col items-center justify-center gap-3 p-8 text-center"><AlertTriangle className="h-7 w-7 text-rose-600" /><div><p className="font-semibold">数据加载失败</p><p className="mt-1 text-sm text-[#756d7b]">{message}</p></div>{retry && <button className="btn-secondary" onClick={retry}>重新加载</button>}</div>;
}

export function EmptyState({ title = "暂无数据", description = "完成首次同步后，这里会显示数据。" }: { title?: string; description?: string }) {
  return <div className="flex min-h-48 flex-col items-center justify-center text-center"><Database className="mb-3 h-7 w-7 text-[#aa9fb0]" /><p className="font-semibold">{title}</p><p className="mt-1 max-w-md text-sm text-[#756d7b]">{description}</p></div>;
}

export function PageHeader({ eyebrow, title, description, actions }: { eyebrow?: string; title: string; description: string; actions?: React.ReactNode }) {
  return <div className="mb-6 flex flex-col justify-between gap-4 md:flex-row md:items-end"><div>{eyebrow && <p className="mb-1 text-xs font-bold uppercase tracking-[.15em] text-[#8c3caa]">{eyebrow}</p>}<h1 className="text-2xl font-bold tracking-tight text-[#24182b]">{title}</h1><p className="mt-1.5 max-w-2xl text-sm leading-6 text-[#756d7b]">{description}</p></div>{actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}</div>;
}

