import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Electricity Dashboard",
  description: "Next.js dashboard shell for FastAPI electricity app"
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>
        <main className="container">{children}</main>
      </body>
    </html>
  );
}
