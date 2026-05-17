import type { LedgerSummary } from "@/types/api";

export function SummaryPanel({ summary }: { summary: LedgerSummary }) {
  return (
    <div className="card">
      <h3>账本汇总</h3>
      <div className="grid grid-4">
        <div className="card">
          <div className="muted">总月电费</div>
          <div><b>¥ {summary.total_monthly_yuan.toFixed(2)}</b></div>
        </div>
        <div className="card">
          <div className="muted">总月耗电</div>
          <div><b>{summary.total_monthly_kwh.toFixed(3)} kWh</b></div>
        </div>
        <div className="card">
          <div className="muted">设备数量</div>
          <div><b>{summary.device_count}/{summary.max_devices}</b></div>
        </div>
        <div className="card">
          <div className="muted">低置信度项</div>
          <div><b>{summary.has_low_confidence_items ? "有" : "无"}</b></div>
        </div>
      </div>
    </div>
  );
}
