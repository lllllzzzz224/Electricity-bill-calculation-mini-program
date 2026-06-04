type DetectiveState = "normal" | "warning" | "uncertain" | "safe";

const STATE_TEXT: Record<DetectiveState, string> = {
  normal: "正在分析账本和知识库证据",
  warning: "发现高耗电设备，建议优先排查",
  uncertain: "存在低置信度或知识库匹配不足",
  safe: "当前账本无明显高风险"
};

const STATE_COLOR: Record<DetectiveState, string> = {
  normal: "#0b6bcb",
  warning: "#b35a00",
  uncertain: "#7d4bca",
  safe: "#1d6e3d"
};

export function DetectiveAvatar({ state }: { state: DetectiveState }) {
  return (
    <div className="card" style={{ borderColor: STATE_COLOR[state] }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <div
          style={{
            width: 42,
            height: 42,
            borderRadius: "50%",
            background: STATE_COLOR[state],
            color: "#fff",
            display: "grid",
            placeItems: "center",
            fontWeight: 700
          }}
        >
          侦
        </div>
        <div>
          <div style={{ fontWeight: 700 }}>电费侦探工作台</div>
          <div className="muted">{STATE_TEXT[state]}</div>
        </div>
      </div>
    </div>
  );
}

export type { DetectiveState };
