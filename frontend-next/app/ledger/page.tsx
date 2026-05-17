"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AgentInsightCards } from "@/components/AgentInsightCards";
import { DeviceCard } from "@/components/DeviceCard";
import { SummaryPanel } from "@/components/SummaryPanel";
import {
  clearLedgerDevices,
  deleteLedgerDevice,
  getAgentInsights,
  getLedgerDevices
} from "@/lib/api";
import type { AgentInsightsOutput, LedgerListResponse } from "@/types/api";

export default function LedgerPage() {
  const [data, setData] = useState<LedgerListResponse | null>(null);
  const [err, setErr] = useState("");
  const [insight, setInsight] = useState<AgentInsightsOutput | null>(null);
  const [insightErr, setInsightErr] = useState("");
  const [insightLoading, setInsightLoading] = useState(false);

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
    loadAll();
  }, []);

  useEffect(() => {
    if (!data) return;
    if (data.devices.length === 0) {
      setInsight(null);
      setInsightErr("");
      setInsightLoading(false);
      return;
    }
    setInsightLoading(true);
    setInsightErr("");
    const payload = {
      ledger_summary: {
        total_monthly_yuan: data.summary.total_monthly_yuan,
        total_monthly_kwh: data.summary.total_monthly_kwh,
        device_count: data.summary.device_count,
        max_devices: data.summary.max_devices,
        highest_cost_device_id: data.summary.highest_cost_device_id || null,
        highest_cost_ratio: data.summary.highest_cost_ratio || 0
      },
      devices: data.devices,
      rule_insights: [`ledger_device_count: ${data.summary.device_count}/${data.summary.max_devices}`],
      tenant_context: { page: "nextjs_ledger_dashboard" }
    };
    getAgentInsights(payload)
      .then(setInsight)
      .catch((e) => setInsightErr(e instanceof Error ? e.message : "洞察加载失败"))
      .finally(() => setInsightLoading(false));
  }, [data]);

  const highestCostDeviceName = useMemo(() => {
    if (!data?.summary.highest_cost_device_id) return "-";
    const hit = data.devices.find((x) => x.id === data.summary.highest_cost_device_id);
    return hit ? `${hit.name}（¥ ${Number(hit.monthly_yuan || 0).toFixed(2)}）` : "-";
  }, [data]);

  async function onDelete(deviceId: string) {
    if (!confirm("确认删除该设备？")) return;
    try {
      await deleteLedgerDevice(deviceId);
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "删除失败");
    }
  }

  async function onClear() {
    if (!confirm("确认清空账本？")) return;
    try {
      await clearLedgerDevices();
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "清空失败");
    }
  }

  return (
    <div>
      <h1>账本仪表盘</h1>
      <div className="actions" style={{ marginBottom: 12 }}>
        <Link href="/" className="btn btn-lite">首页</Link>
        <Link href="/upload" className="btn btn-main">添加电器</Link>
        <button className="btn btn-danger" type="button" onClick={onClear}>清空账本</button>
      </div>
      {err ? <p className="err">{err}</p> : null}
      {data ? (
        <>
          <SummaryPanel summary={data.summary} />
          <div className="card">
            <p>最贵设备: {highestCostDeviceName}</p>
            <p>risk_level: {data.devices.some((x) => x.risk_level === "high") ? "high" : data.devices.some((x) => x.risk_level === "medium") ? "medium" : data.devices.length ? "low/unknown" : "unknown"}</p>
            <p className="muted">最多支持 {data.summary.max_devices} 个设备（以后端返回为准）。</p>
          </div>
          {data.devices.length === 0 ? (
            <div className="card">
              <h3>账本为空</h3>
              <p className="muted">先添加一个电器。</p>
              <Link href="/upload" className="btn btn-main">去上传页</Link>
            </div>
          ) : (
            <div className="card">
              <h3>设备列表</h3>
              <div className="grid grid-2">
                {data.devices.map((item) => (
                  <DeviceCard key={item.id} item={item} onDelete={onDelete} />
                ))}
              </div>
            </div>
          )}
          <AgentInsightCards data={insight} loading={insightLoading} error={insightErr} />
        </>
      ) : (
        <div className="card">加载中...</div>
      )}
    </div>
  );
}
