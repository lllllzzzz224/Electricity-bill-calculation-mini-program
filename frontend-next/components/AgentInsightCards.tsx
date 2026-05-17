import type { AgentInsightsOutput } from "@/types/api";

function firstOrDash(items: string[] | undefined): string {
  return items && items.length ? items[0] : "-";
}

function toList(items: string[] | undefined): JSX.Element {
  const lines = items && items.length ? items : ["-"];
  return (
    <ul>
      {lines.map((x, i) => (
        <li key={`${x}-${i}`}>{x}</li>
      ))}
    </ul>
  );
}

export function AgentInsightCards({
  data,
  loading,
  error
}: {
  data: AgentInsightsOutput | null;
  loading: boolean;
  error: string;
}) {
  return (
    <div className="card">
      <h3>Agent 洞察</h3>
      <div className="muted">{loading ? "生成中..." : error || "已更新"}</div>
      <div className="grid grid-2">
        <div className="card">
          <h4>1. 侦探结论</h4>
          <p>{data ? `${data.headline}：${data.summary}` : "-"}</p>
        </div>
        <div className="card">
          <h4>2. 电费刺客</h4>
          <p>{data ? firstOrDash(data.insights) : "-"}</p>
        </div>
        <div className="card">
          <h4>3. 租房建议</h4>
          {data ? toList(data.actions) : toList(undefined)}
        </div>
        <div className="card">
          <h4>4. 风险提醒</h4>
          {data ? toList([...(data.warnings || []), ...(data.confidence_notes || [])]) : toList(undefined)}
        </div>
      </div>
    </div>
  );
}
