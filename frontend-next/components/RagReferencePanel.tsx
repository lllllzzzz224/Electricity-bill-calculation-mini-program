import type { AgentDebug, AgentRagReference } from "@/types/api";

function basename(source: string): string {
  const slash = source.lastIndexOf("/");
  return slash >= 0 ? source.slice(slash + 1) : source;
}

export function RagReferencePanel({
  references,
  debug
}: {
  references: AgentRagReference[];
  debug: AgentDebug;
}) {
  return (
    <section className="card">
      <h3>参考依据</h3>
      {references.length ? (
        <div className="grid grid-2">
          {references.map((ref, index) => (
            <div className="card" key={`${ref.source}-${index}`}>
              <h4>{basename(ref.source)}</h4>
              <p>{ref.title}</p>
              <p className="muted">{ref.used_for}</p>
            </div>
          ))}
        </div>
      ) : (
        <p className="muted">当前没有命中额外知识库依据，报告已基于账本与规则正常生成。</p>
      )}

      <details style={{ marginTop: 12 }}>
        <summary className="muted">开发调试信息</summary>
        <p>provider: {debug.provider}</p>
        <p>temperature: {debug.temperature == null ? "-" : debug.temperature}</p>
        <p>fallback_used: {String(debug.fallback_used)}</p>
      </details>
    </section>
  );
}
