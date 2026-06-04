import type { AgentEvidenceItem } from "@/types/api";

export function EvidenceList({ evidence }: { evidence: AgentEvidenceItem[] }) {
  const items = evidence.length
    ? evidence
    : [{ label: "证据不足", value: "-", reason: "当前可用证据较少，建议继续补全账本和设备参数。" }];

  return (
    <section className="card">
      <h3>判定依据</h3>
      <div className="grid grid-2">
        {items.map((item, index) => (
          <div className="card" key={`${item.label}-${index}`}>
            <h4>{item.label}</h4>
            <p>
              <b>{item.value}</b>
            </p>
            <p className="muted">{item.reason}</p>
          </div>
        ))}
      </div>
    </section>
  );
}
