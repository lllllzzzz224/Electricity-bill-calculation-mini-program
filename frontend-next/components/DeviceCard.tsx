import { algorithmLabel, confidenceHint, formatKwh, formatYuan, ledgerDeviceLabel } from "@/lib/display";
import type { LedgerItem } from "@/types/api";

export function DeviceCard({
  item,
  onDelete
}: {
  item: LedgerItem;
  onDelete?: (id: string) => void;
}) {
  const lowConfidenceMessage = confidenceHint(item.confidence);

  return (
    <div className="card">
      <h4>{ledgerDeviceLabel(item)}</h4>
      <p>预计月电费：<b>{formatYuan(item.monthly_yuan)}</b></p>
      <p>预计月耗电：{formatKwh(item.monthly_kwh)}</p>
      <p className="muted">{algorithmLabel(item.algorithm_path, item.device_type)}</p>
      {lowConfidenceMessage ? <p className="warn">{lowConfidenceMessage}</p> : null}
      {onDelete ? (
        <button className="btn btn-danger" onClick={() => onDelete(item.id)} type="button">
          删除
        </button>
      ) : null}
      <details style={{ marginTop: 10 }}>
        <summary className="muted">开发调试信息</summary>
        <p>id: {item.id}</p>
        <p>device_type: {item.device_type}</p>
        <p>algorithm_path: {item.algorithm_path || "-"}</p>
        <p>confidence: {item.confidence == null ? "-" : item.confidence.toFixed(4)}</p>
        <p>risk_level: {item.risk_level || "-"}</p>
      </details>
    </div>
  );
}
