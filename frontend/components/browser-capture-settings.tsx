"use client";

import { useState } from "react";
import { Chrome, Copy, Link2, ShieldCheck, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useData } from "@/lib/use-data";
import type { ProductSnapshot } from "@/types";

type PairingCode = {
  pairing_code: string;
  expires_at: string;
  expires_in: number;
};

type BrowserDevice = {
  id: number;
  name: string;
  token_masked: string;
  created_at: string;
  last_used_at: string | null;
  expires_at: string;
  revoked_at: string | null;
};

const confidenceText = (snapshot: ProductSnapshot) => {
  if (!snapshot.field_confidence) return "—";
  const values = Object.values(snapshot.field_confidence);
  const low = values.filter((value) => value === "low").length;
  const medium = values.filter((value) => value === "medium").length;
  const high = values.filter((value) => value === "high").length;
  return `高 ${high} · 中 ${medium} · 低 ${low}`;
};

export function BrowserCaptureSettings() {
  const devices = useData<BrowserDevice[]>("/browser-observations/devices");
  const recent = useData<ProductSnapshot[]>("/browser-observations/recent?limit=20");
  const [pairing, setPairing] = useState<PairingCode | null>(null);
  const [message, setMessage] = useState("");

  const generate = async () => {
    setMessage("");
    try {
      setPairing(await api<PairingCode>("/browser-observations/pairing-codes", { method: "POST", body: "{}" }));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "配对码生成失败");
    }
  };
  const copyCode = async () => {
    if (!pairing) return;
    await navigator.clipboard.writeText(pairing.pairing_code);
    setMessage("配对码已复制；请在 10 分钟内粘贴到扩展设置页。");
  };
  const revoke = async (id: number) => {
    await api(`/browser-observations/devices/${id}`, { method: "DELETE" });
    await devices.reload();
  };
  const removeSnapshot = async (id: number) => {
    if (!window.confirm("确认删除这条错误的浏览器人工采集快照？")) return;
    const reason = window.prompt("请输入删除原因（至少 3 个字符）", "人工确认数据有误");
    if (!reason || reason.trim().length < 3) return;
    await api(`/browser-observations/snapshots/${id}?deletion_reason=${encodeURIComponent(reason.trim())}`, { method: "DELETE" });
    await recent.reload();
  };

  return <section className="card mt-5 overflow-hidden">
    <div className="border-b border-[#eee9f1] p-5">
      <div className="flex items-center gap-3"><Chrome className="h-5 w-5 text-purple-700"/><div><h2 className="font-bold">Chrome 浏览器采集助手</h2><p className="mt-1 text-xs text-[#8d8491]">用户点击后读取当前页面公开内容；不读取 Cookie、登录凭据或后台数据。</p></div></div>
    </div>
    <div className="grid gap-5 p-5 xl:grid-cols-2">
      <div>
        <h3 className="font-semibold">安装与配对</h3>
        <ol className="mt-3 list-decimal space-y-1 pl-5 text-sm text-[#756d7b]">
          <li>打开 chrome://extensions 并开启开发者模式。</li>
          <li>选择“加载已解压的扩展程序”。</li>
          <li>选择项目中的 browser-extension/dist。</li>
          <li>在扩展设置页输入下方一次性配对码。</li>
        </ol>
        <div className="mt-4 flex flex-wrap gap-2"><button className="btn-primary flex items-center gap-2" onClick={()=>void generate()}><Link2 className="h-4 w-4"/>生成 10 分钟配对码</button>{pairing&&<button className="btn-secondary flex items-center gap-2" onClick={()=>void copyCode()}><Copy className="h-4 w-4"/>复制</button>}</div>
        {pairing&&<div className="mt-3 rounded-xl border border-purple-200 bg-purple-50 p-4"><p className="font-mono text-2xl font-black tracking-[.2em] text-purple-800">{pairing.pairing_code}</p><p className="mt-2 text-xs text-purple-700">有效至 {formatDateTime(pairing.expires_at)}，使用一次后立即失效。</p></div>}
        {message&&<p role="status" className="mt-3 text-xs text-[#6f269e]">{message}</p>}
      </div>
      <div>
        <h3 className="font-semibold">已配对设备</h3>
        <div className="mt-3 space-y-2">{devices.data?.length?devices.data.map(device=><div key={device.id} className="rounded-xl border border-[#eee9f1] p-3"><div className="flex items-start justify-between gap-3"><div><p className="font-semibold">{device.name}</p><p className="mt-1 text-xs text-[#8d8491]">{device.token_masked} · 最近使用 {formatDateTime(device.last_used_at)}</p><p className="mt-1 text-xs">到期 {formatDateTime(device.expires_at)} · {device.revoked_at?"已撤销":"仅限人工公开观察"}</p></div>{!device.revoked_at&&<button aria-label={`撤销 ${device.name}`} className="btn-secondary text-xs" onClick={()=>void revoke(device.id)}>撤销</button>}</div></div>):<p className="text-sm text-[#8d8491]">暂无配对设备。</p>}</div>
      </div>
    </div>
    <div className="border-t border-[#eee9f1] p-5">
      <div className="mb-3 flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-700"/><h3 className="font-semibold">最近浏览器人工采集</h3></div>
      <p className="mb-3 text-xs text-[#8d8491]">浏览器读取时间来自 Chrome；工作台保存时间由服务器生成。显示时区：浏览器当前时区。</p>
      <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>浏览器读取 / 工作台保存</th><th>商品</th><th>来源</th><th>字段置信度</th><th>解析警告</th><th>操作</th></tr></thead><tbody>{recent.data?.length?recent.data.map(snapshot=><tr key={snapshot.id}><td><span className="block">读取 {formatDateTime(snapshot.client_observed_at)}</span><span className="block text-xs text-[#8d8491]">保存 {formatDateTime(snapshot.observed_at)}</span></td><td>{snapshot.title??`商品 #${snapshot.product_id}`}</td><td><span className="rounded-full bg-sky-50 px-2 py-1 text-xs font-semibold text-sky-700">浏览器人工采集</span></td><td>{confidenceText(snapshot)}</td><td>{snapshot.parse_warnings?.join("；")||"—"}</td><td><button aria-label={`删除快照 ${snapshot.id}`} className="text-rose-700" onClick={()=>void removeSnapshot(snapshot.id)}><Trash2 className="h-4 w-4"/></button></td></tr>):<tr><td colSpan={6}>暂无浏览器人工采集记录</td></tr>}</tbody></table></div>
    </div>
  </section>;
}
