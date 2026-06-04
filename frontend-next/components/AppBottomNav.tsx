"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const tabs = [
  { href: "/", label: "首页", icon: "🏠" },
  { href: "/upload", label: "拍照", icon: "📷" },
  { href: "/ledger", label: "账本", icon: "📒" },
  { href: "/ask", label: "问侦探", icon: "🕵️" },
  { href: "/me", label: "我的", icon: "👤" }
];

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  if (href === "/upload") return pathname.startsWith("/upload") || pathname.startsWith("/result/");
  return pathname.startsWith(href);
}

export function AppBottomNav() {
  const pathname = usePathname();

  return (
    <nav className="bottom-nav" aria-label="主导航">
      {tabs.map((tab) => {
        const active = isActive(pathname, tab.href);
        return (
          <Link key={tab.href} href={tab.href} className={active ? "bottom-nav-item active" : "bottom-nav-item"}>
            <span className="bottom-nav-icon" aria-hidden="true">
              {tab.icon}
            </span>
            <span>{tab.label}</span>
          </Link>
        );
      })}
    </nav>
  );
}
