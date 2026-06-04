"use client";

import { useMemo, useState } from "react";
import type { AgentInsightsOutput } from "@/types/api";

type QuestionKey = "why_high_bill" | "which_suspect" | "is_reliable" | "landlord_rate" | "ac_saving";

const QUESTION_BUTTONS: Array<{ key: QuestionKey; label: string }> = [
  { key: "why_high_bill", label: "为什么这个月电费高？" },
  { key: "which_suspect", label: "哪个设备最可疑？" },
  { key: "is_reliable", label: "这个识别结果靠谱吗？" },
  { key: "landlord_rate", label: "怎么和房东确认电价？" },
  { key: "ac_saving", label: "怎么降低空调电费？" }
];

function fallbackAnswer(key: QuestionKey): string {
  if (key === "why_high_bill") return "可能由使用时长增加、电价口径变化或关键字段不完整共同导致。";
  if (key === "which_suspect") return "当前信息不足，建议先补拍铭牌或手动填写功率后再判断。";
  if (key === "is_reliable") return "这次结果可靠性一般，建议优先复核铭牌功率和型号。";
  if (key === "landlord_rate") return "建议直接确认：电价单价、分摊方式、是否可查看电表读数。";
  return "空调先从设定温度、连续运行时长和滤网清洁三个方向优化。";
}

function copyText(text: string) {
  void navigator.clipboard.writeText(text);
}

export function DetectiveReport({
  report,
  loading,
  error,
  empty
}: {
  report: AgentInsightsOutput | null;
  loading: boolean;
  error: string;
  empty: boolean;
}) {
  const [selected, setSelected] = useState<QuestionKey | null>(null);
  const mode = report?.mode === "reliable" ? "reliable" : "investigate";
  const qa = report?.qa_answers || {};

  const answer = useMemo(() => {
    if (!selected) return "";
    return qa[selected] || fallbackAnswer(selected);
  }, [qa, selected]);

  if (empty) {
    return (
      <section className="card">
        <h3>Wattson 电费侦探</h3>
        <p className="muted">先添加账本设备，我再开始排查电费问题。</p>
      </section>
    );
  }

  if (loading) {
    return (
      <section className="card">
        <h3>Wattson 电费侦探</h3>
        <p className="muted">Wattson 正在分析你的账本数据...</p>
      </section>
    );
  }

  if (error) {
    return (
      <section className="card">
        <h3>Wattson 电费侦探</h3>
        <p className="warn">报告生成失败：{error}</p>
      </section>
    );
  }

  if (!report) {
    return (
      <section className="card">
        <h3>Wattson 电费侦探</h3>
        <p className="muted">暂无可展示报告。</p>
      </section>
    );
  }

  const landlord = report.communication_scripts?.landlord || report.tenant_script;
  const roommate = report.communication_scripts?.roommate || "先做一周记录，再一起看哪些时段耗电更高。";
  const selfCheck = report.communication_scripts?.self_check || "先复核铭牌字段，再记录 7 天使用时长。";

  return (
    <div>
      <section className="card">
        <h3>电费侦探结论</h3>
        <p>{report.wattson_status || "我是 Wattson，正在给你梳理可执行的排查路径。"}</p>
        <p className="muted">当前模式：{mode === "reliable" ? "明确结论" : "需要排查"}</p>
        <p>{mode === "reliable" ? `最可疑设备：${report.suspect_summary || "-"}` : "最可疑设备：暂不下结论"}</p>
      </section>

      <section className="card">
        <h3>下一步怎么做</h3>
        <ol>
          {report.next_actions
            .slice()
            .sort((a, b) => a.priority - b.priority)
            .slice(0, 3)
            .map((item) => (
              <li key={`${item.priority}-${item.action}`}>
                <b>{item.action}</b>
              </li>
            ))}
        </ol>
      </section>

      <section className="card">
        <h3>你可以继续问我</h3>
        <div className="actions" style={{ marginTop: 8 }}>
          {QUESTION_BUTTONS.map((q) => (
            <button key={q.key} className="btn btn-lite" type="button" onClick={() => setSelected(q.key)}>
              {q.label}
            </button>
          ))}
        </div>
        {selected ? <p style={{ marginTop: 10 }}>{answer}</p> : <p className="muted">点击任意问题查看回答。</p>}
      </section>

      <section className="card">
        <h3>沟通话术</h3>
        <div style={{ display: "grid", gap: 10 }}>
          <div>
            <p>
              <b>发给房东</b>
            </p>
            <p>{landlord}</p>
          </div>
          <div>
            <p>
              <b>发给室友</b>
            </p>
            <p>{roommate}</p>
          </div>
          <div>
            <p>
              <b>自查备忘</b>
            </p>
            <p>{selfCheck}</p>
          </div>
          <button
            className="btn btn-lite"
            type="button"
            onClick={() =>
              copyText(`发给房东：${landlord}\n发给室友：${roommate}\n自查备忘：${selfCheck}`)
            }
          >
            复制全部话术
          </button>
        </div>
      </section>

      <details className="card" style={{ marginTop: 12 }}>
        <summary className="muted">查看判断细节</summary>
        <p style={{ marginTop: 8 }}>{report.confidence_note || "暂无额外说明"}</p>
        {report.evidence.length ? (
          <ul>
            {report.evidence.map((e, i) => (
              <li key={`${e.label}-${i}`}>
                {e.label}：{e.value}（{e.reason}）
              </li>
            ))}
          </ul>
        ) : null}
        {report.rag_references.length ? (
          <ul>
            {report.rag_references.map((r, i) => (
              <li key={`${r.source}-${i}`}>
                {r.title}（用途：{r.used_for}）
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">当前报告基于账本和规则生成。</p>
        )}
        <p className="muted">provider: {report.debug.provider}</p>
        <p className="muted">fallback_used: {String(report.debug.fallback_used)}</p>
        <p className="muted">temperature: {report.debug.temperature ?? "-"}</p>
      </details>
    </div>
  );
}
