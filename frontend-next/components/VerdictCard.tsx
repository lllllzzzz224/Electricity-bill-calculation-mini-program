import type { AgentVerdict } from "@/types/api";
import { RiskBadge } from "./RiskBadge";

export function VerdictCard({ verdict }: { verdict: AgentVerdict }) {
  return (
    <section className="card">
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "flex-start" }}>
        <div>
          <h3>电费结论</h3>
          <h4>{verdict.title}</h4>
        </div>
        <RiskBadge level={verdict.severity} />
      </div>
      <p>{verdict.one_sentence}</p>
    </section>
  );
}
