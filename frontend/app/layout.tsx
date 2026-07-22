import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "WB Ad Intelligence",
  description: "Wildberries 广告分析与竞品公开监控",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}

