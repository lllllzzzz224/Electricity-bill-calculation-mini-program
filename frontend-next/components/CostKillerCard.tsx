import type { AgentCostKiller } from "@/types/api";

export function CostKillerCard({ costKiller }: { costKiller: AgentCostKiller }) {
  const hasDevice = !!costKiller.device_name || costKiller.monthly_yuan != null;
  const monthlyText = costKiller.monthly_yuan == null ? "-" : `¥ ${costKiller.monthly_yuan.toFixed(2)}`;
  const shareText = costKiller.share_ratio == null ? "-" : `${(costKiller.share_ratio * 100).toFixed(1)}%`;

  return (
    <section className="card">
      <h3>最可能的电费刺客</h3>
      {hasDevice ? (
        <>
          <h4>{costKiller.device_name || "未命名设备"}</h4>
          <p>本月费用：{monthlyText}</p>
          <p>费用占比：{shareText}</p>
          <p>{costKiller.reason}</p>
        </>
      ) : (
        <p>{costKiller.reason || "当前无明显电费刺客。"}</p>
      )}
    </section>
  );
}
