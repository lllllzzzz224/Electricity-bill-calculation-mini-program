import "./globals.css";
import type { Metadata } from "next";
import { AppBottomNav } from "@/components/AppBottomNav";

export const metadata: Metadata = {
  title: "电费侦探 Wattson",
  description: "拍铭牌识别功率，分析账本异常，给出租房电费建议"
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>
        <div className="app-shell">
          <main className="app-content">{children}</main>
          <AppBottomNav />
        </div>
      </body>
    </html>
  );
}
