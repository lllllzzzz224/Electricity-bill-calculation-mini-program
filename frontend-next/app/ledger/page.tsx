"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { DeviceCard } from "@/components/DeviceCard";
import { SummaryPanel } from "@/components/SummaryPanel";
import { clearLedgerDevices, deleteLedgerDevice, getLedgerDevices } from "@/lib/api";
import { formatYuan, ledgerDeviceLabel } from "@/lib/display";
import type { LedgerListResponse } from "@/types/api";

export default function LedgerPage() {
  const [data, setData] = useState<LedgerListResponse | null>(null);
  const [err, setErr] = useState("");

  async function loadAll() {
    setErr("");
    try {
      const ledger = await getLedgerDevices();
      setData(ledger);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "账本加载失败");
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  const highestCost = useMemo(() => {
    if (!data?.devices.length) return "暂无设备";
    const top = [...data.devices].sort((a, b) => Number(b.monthly_yuan || 0) - Number(a.monthly_yuan || 0))[0];
    return `${ledgerDeviceLabel(top)} · ${formatYuan(top.monthly_yuan)}/月`;
  }, [data]);

  async function onDelete(deviceId: string) {
    if (!confirm("确定要删除这台设备吗？")) return;
    try {
      await deleteLedgerDevice(deviceId);
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "删除失败");
    }
  }

  async function onClear() {
    if (!confirm("确定要清空账本吗？")) return;
    try {
      await clearLedgerDevices();
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "清空失败");
    }
  }

  return (
    <div>
      <section className="card">
        <div className="actions" style={{ justifyContent: "space-between", alignItems: "center" }}>
          <h1 style={{ margin: 0 }}>我的账本</h1>
          <div className="wattson-avatar">W</div>
        </div>
        <p className="muted">Wattson 观察：当前最高月费用设备是 {highestCost}</p>
      </section>

      <div className="actions" style={{ marginBottom: 12 }}>
        <Link href="/upload" className="btn btn-main">
          添加设备
        </Link>
        <Link href="/ask" className="btn btn-lite">
          去问侦探
        </Link>
        <button className="btn btn-danger" type="button" onClick={() => void onClear()}>
          清空账本
        </button>
      </div>

      {err ? <p className="err">{err}</p> : null}

      {data ? (
        <>
          <SummaryPanel summary={data.summary} />
          {data.devices.length === 0 ? (
            <div className="card">
              <h3>账本为空</h3>
              <p className="muted">先添加一台设备，我就能开始帮你排查电费。</p>
              <Link href="/upload" className="btn btn-main">
                去添加
              </Link>
            </div>
          ) : (
            <div className="card">
              <h3>设备列表</h3>
              <div className="grid grid-2">
                {data.devices
                  .slice()
                  .sort((a, b) => Number(b.monthly_yuan || 0) - Number(a.monthly_yuan || 0))
                  .map((item) => (
                    <DeviceCard key={item.id} item={item} onDelete={(id) => void onDelete(id)} />
                  ))}
              </div>
            </div>
          )}
        </>
      ) : (
        <div className="card">加载中...</div>
      )}
    </div>
  );
}
