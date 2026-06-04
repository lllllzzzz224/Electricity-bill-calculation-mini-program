import type { AgentNextAction } from "@/types/api";

export function NextActionList({ actions }: { actions: AgentNextAction[] }) {
  const sorted = [...actions].sort((a, b) => a.priority - b.priority);

  return (
    <section className="card">
      <h3>下一步怎么做</h3>
      {sorted.length ? (
        <ol>
          {sorted.map((item) => (
            <li key={`${item.priority}-${item.action}`}>
              <b>{item.action}</b>
              <div className="muted">{item.why}</div>
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">当前暂无可执行动作。</p>
      )}
    </section>
  );
}
