"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getLedgerDevices } from "@/lib/api";
import type { LedgerListResponse } from "@/types/api";
import { SummaryPanel } from "@/components/SummaryPanel";
import { DeviceCard } from "@/components/DeviceCard";

export default function HomePage() {
  const [data, setData] = useState<LedgerListResponse | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    getLedgerDevices()
      .then(setData)
      .catch((e) => setErr(e instanceof Error ? e.message : "加载失败"));
  }, []);

  return (
    <div>
      <h1>Web Dashboard</h1>
      <div className="actions" style={{ marginBottom: 12 }}>
        <Link href="/upload" className="btn btn-main">添加电器</Link>
        <Link href="/ledger" className="btn btn-lite">查看账本</Link>
      </div>
      {err ? <p className="err">{err}</p> : null}
      {data ? <SummaryPanel summary={data.summary} /> : <div className="card">加载中...</div>}
      <div className="card">
        <h3>设备预览（最多 5 个）</h3>
        <div className="grid grid-2">
          {(data?.devices || []).slice(0, 5).map((item) => (
            <DeviceCard key={item.id} item={item} />
          ))}
        </div>
      </div>
    </div>
  );
}
