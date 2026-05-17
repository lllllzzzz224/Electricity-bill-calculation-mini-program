import type { LedgerItem } from "@/types/api";

export function DeviceCard({
  item,
  onDelete
}: {
  item: LedgerItem;
  onDelete?: (id: string) => void;
}) {
  return (
    <div className="card">
      <div><b>{item.name}</b></div>
      <div className="muted">device_type: {item.device_type}</div>
      <div>monthly_yuan: {item.monthly_yuan == null ? "-" : `¥ ${item.monthly_yuan.toFixed(2)}`}</div>
      <div>monthly_kwh: {item.monthly_kwh == null ? "-" : `${item.monthly_kwh.toFixed(3)} kWh`}</div>
      <div>risk_level: {item.risk_level || "-"}</div>
      <div>algorithm_path: {item.algorithm_path || "-"}</div>
      <div>confidence: {item.confidence == null ? "-" : item.confidence.toFixed(4)}</div>
      {onDelete ? (
        <button className="btn btn-danger" onClick={() => onDelete(item.id)} type="button">
          删除
        </button>
      ) : null}
    </div>
  );
}
