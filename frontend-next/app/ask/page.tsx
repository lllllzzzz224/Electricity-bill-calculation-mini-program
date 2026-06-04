"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { askWattson, getLedgerDevices } from "@/lib/api";
import { formatYuan, isLowConfidence, ledgerDeviceLabel } from "@/lib/display";
import type { LedgerListResponse, WattsonAskResponse } from "@/types/api";

const FIXED_QUESTIONS = [
  "为什么这个月电费高？",
  "哪个设备最可疑？",
  "这个 OCR 识别不准我怎么办？",
  "我怎么跟室友说电费分摊？",
  "天气这么热空调开多少度省电？",
  "房东收 1.5 元一度合理吗？"
];

function normalizeDeviceForAsk(data: LedgerListResponse) {
  return data.devices.map((item) => ({
    id: item.id,
    name: ledgerDeviceLabel(item),
    device_type: item.device_type,
    monthly_yuan: item.monthly_yuan,
    monthly_kwh: item.monthly_kwh,
    confidence: item.confidence ?? null,
    risk_level: item.risk_level ?? null,
    diagnosis_mode: item.diagnosis_mode ?? null,
    fallback_required: item.fallback_required ?? false,
    needs_user_input: item.needs_user_input ?? false
  }));
}

function contextCategory(source: string): string {
  if (source.includes("tenant-electricity-disputes")) return "租房电费争议";
  if (source.includes("inverter-ac-saving-tips")) return "空调省电";
  if (source.includes("water-heater-saving-tips")) return "热水器省电";
  return "通用排查";
}

function contextPurpose(source: string): string {
  if (source.includes("tenant-electricity-disputes")) return "用于核对电价、分摊和电表口径";
  if (source.includes("inverter-ac-saving-tips")) return "用于空调节能设置和使用习惯建议";
  if (source.includes("water-heater-saving-tips")) return "用于热水器耗电排查建议";
  return "用于补充当前问题的通用排查依据";
}

function shouldShowScripts(result: WattsonAskResponse): boolean {
  const s = result.communication_scripts;
  return Boolean((s.landlord || "").trim() || (s.roommate || "").trim() || (s.self_note || "").trim());
}

export default function AskPage() {
  const [ledger, setLedger] = useState<LedgerListResponse | null>(null);
  const [question, setQuestion] = useState("");
  const [selected, setSelected] = useState("");
  const [result, setResult] = useState<WattsonAskResponse | null>(null);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    getLedgerDevices()
      .then(setLedger)
      .catch((e) => setErr(e instanceof Error ? e.message : "账本读取失败"));
  }, []);

  const hasLowConfidence = useMemo(() => {
    if (!ledger) return false;
    if (ledger.summary.has_low_confidence_items) return true;
    return ledger.devices.some((item) => {
      if (isLowConfidence(item.confidence)) return true;
      return item.diagnosis_mode === "needs_review" || item.diagnosis_mode === "needs_user_input";
    });
  }, [ledger]);

  const topDevice = useMemo(() => {
    if (!ledger?.devices.length) return null;
    return [...ledger.devices].sort((a, b) => Number(b.monthly_yuan || 0) - Number(a.monthly_yuan || 0))[0];
  }, [ledger]);

  async function submitAsk(nextQuestion: string) {
    const q = nextQuestion.trim();
    if (!q) return;
    setErr("");
    setLoading(true);
    try {
      const payload = {
        question: q,
        ledger_summary: ledger?.summary || null,
        devices: ledger ? normalizeDeviceForAsk(ledger) : [],
        tenant_context: {
          source_page: "ask_wattson",
          has_low_confidence: hasLowConfidence
        },
        recent_result: null,
        top_k: 3
      };
      const answer = await askWattson(payload);
      setResult(answer);
      setSelected(q);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "问侦探失败，请稍后再试");
    } finally {
      setLoading(false);
    }
  }

  function onPickFixedQuestion(q: string) {
    setQuestion(q);
    void submitAsk(q);
  }

  function onSubmitForm(e: FormEvent) {
    e.preventDefault();
    void submitAsk(question);
  }

  const showCompact =
    result?.mode === "needs_more_info" ||
    (result?.mode === "fallback" && (result.answer.includes("不在 Wattson 的电费排查范围内") || result.answer.includes("先不直接下结论")));

  return (
    <div>
      <section className="card">
        <div className="actions" style={{ justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <h1 style={{ margin: 0 }}>问侦探 Wattson</h1>
            <p className="muted" style={{ margin: "6px 0 0" }}>
              输入问题后，我会基于账本和知识依据给出可执行的电费排查建议。
            </p>
          </div>
          <div className="wattson-avatar">W</div>
        </div>
      </section>

      {hasLowConfidence ? (
        <section className="card">
          <p className="warn" style={{ marginTop: 0 }}>
            当前部分设备识别稳定性偏低，建议先复核铭牌后再做精确判断。
          </p>
          <div className="actions">
            <Link href="/upload" className="btn btn-main">
              去补拍铭牌
            </Link>
            <Link href="/ledger" className="btn btn-lite">
              查看账本
            </Link>
          </div>
        </section>
      ) : null}

      <section className="card">
        <h3 style={{ marginTop: 0 }}>固定问题</h3>
        <div className="grid">
          {FIXED_QUESTIONS.map((q) => (
            <button key={q} className={selected === q ? "btn btn-main" : "btn btn-lite"} type="button" onClick={() => onPickFixedQuestion(q)}>
              {q}
            </button>
          ))}
        </div>
      </section>

      <section className="card">
        <h3 style={{ marginTop: 0 }}>自定义提问</h3>
        <form onSubmit={onSubmitForm}>
          <input
            className="input"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="例如：房东收 1.5 元一度合理吗？"
          />
          <div className="actions" style={{ marginTop: 10 }}>
            <button className="btn btn-main" type="submit" disabled={loading || !question.trim()}>
              {loading ? "Wattson 分析中..." : "开始提问"}
            </button>
          </div>
        </form>
      </section>

      {err ? <p className="err">{err}</p> : null}

      {result ? (
        <section className="card">
          <h3 style={{ marginTop: 0 }}>Wattson 回答</h3>
          <p>{result.answer}</p>
          {result.confidence_note ? <p className="muted">{result.confidence_note}</p> : null}

          {!showCompact && result.suggested_actions.length > 0 ? (
            <>
              <h4>下一步建议</h4>
              <div className="grid">
                {result.suggested_actions.slice(0, 3).map((item, i) => (
                  <div className="card" key={`${item}-${i}`}>
                    {item}
                  </div>
                ))}
              </div>
            </>
          ) : null}

          {!showCompact && shouldShowScripts(result) ? (
            <>
              <h4>沟通话术</h4>
              <div className="grid">
                {(result.communication_scripts.landlord || "").trim() ? (
                  <div className="card">
                    <b>发给房东</b>
                    <p className="muted">{result.communication_scripts.landlord}</p>
                  </div>
                ) : null}
                {(result.communication_scripts.roommate || "").trim() ? (
                  <div className="card">
                    <b>发给室友</b>
                    <p className="muted">{result.communication_scripts.roommate}</p>
                  </div>
                ) : null}
                {(result.communication_scripts.self_note || "").trim() ? (
                  <div className="card">
                    <b>自查备忘</b>
                    <p className="muted">{result.communication_scripts.self_note}</p>
                  </div>
                ) : null}
              </div>
            </>
          ) : null}

          {!showCompact ? (
            <>
              <h4>参考依据</h4>
              {result.used_contexts.length ? (
                <div className="grid">
                  {result.used_contexts.map((ctx, idx) => (
                    <div className="card" key={`${ctx.source}-${idx}`}>
                      <b>{ctx.title || "知识条目"}</b>
                      <p className="muted">分类：{contextCategory(ctx.source)}</p>
                      <p className="muted">{contextPurpose(ctx.source)}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted">当前没有直接命中的知识依据，已基于账本与规则给出建议。</p>
              )}
            </>
          ) : null}
        </section>
      ) : null}

      <section className="card">
        <p className="muted">
          当前账本设备：{ledger?.devices.length ? `共 ${ledger.devices.length} 台` : "暂未添加设备"}
        </p>
        {topDevice ? (
          <p className="muted">
            最高月费用设备：{ledgerDeviceLabel(topDevice)} · {formatYuan(topDevice.monthly_yuan)}/月
          </p>
        ) : null}
      </section>
    </div>
  );
}
