"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { getResultById, saveEstimateToLedger } from "@/lib/api";
import { acTypeLabel, algorithmLabel, confidenceHint, estimateDeviceLabel, formatKwh, formatYuan, isLowConfidence } from "@/lib/display";
import type { EstimateData } from "@/types/api";

const INPUT_LABELS: Record<string, string> = {
  cycles: "本月洗衣次数",
  daily_kwh_24h: "冰箱24小时耗电量",
  hours_per_day: "日均使用时长",
  landlord_rate_yuan_per_kwh: "电价",
  power_w: "功率",
  rated_power_w: "额定功率"
};

function humanizeInputKey(key: string): string {
  return INPUT_LABELS[key] || key;
}

function extractNeededInputs(data: EstimateData): string[] {
  const values = new Set<string>();

  for (const item of data.next_input_labels || []) {
    if (typeof item === "string" && item.trim()) values.add(item.trim());
  }
  if (values.size > 0) return Array.from(values);

  const rawNeeds = (data as EstimateData & { needs_user_input?: unknown }).needs_user_input;
  if (typeof rawNeeds === "string" && rawNeeds.trim()) values.add(humanizeInputKey(rawNeeds.trim()));
  if (Array.isArray(rawNeeds)) {
    for (const item of rawNeeds) {
      if (typeof item === "string" && item.trim()) values.add(humanizeInputKey(item.trim()));
      if (item && typeof item === "object" && "field" in item) {
        const field = (item as { field?: unknown }).field;
        if (typeof field === "string" && field.trim()) values.add(humanizeInputKey(field.trim()));
      }
    }
  }
  if (rawNeeds && typeof rawNeeds === "object" && "field" in rawNeeds) {
    const field = (rawNeeds as { field?: unknown }).field;
    if (typeof field === "string" && field.trim()) values.add(humanizeInputKey(field.trim()));
  }
  for (const item of data.recommended_next_input || []) {
    if (typeof item === "string" && item.trim()) values.add(humanizeInputKey(item.trim()));
  }
  return Array.from(values);
}

function mapStateToTitle(state?: string | null): string {
  if (!state) return "";
  if (state === "usable") return "结果可用";
  if (state === "usable_with_review") return "建议复核";
  if (state === "needs_user_input") return "需要补充信息";
  if (state === "fallback_required") return "建议复核";
  if (state === "failed") return "识别失败";
  return "";
}

export default function ResultPage() {
  const params = useParams<{ requestId: string }>();
  const router = useRouter();
  const requestId = decodeURIComponent(params.requestId);
  const [data, setData] = useState<EstimateData | null>(null);
  const [err, setErr] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState("");

  useEffect(() => {
    getResultById(requestId)
      .then((res) => setData(res.data))
      .catch((e) => setErr(e instanceof Error ? e.message : "获取结果失败"));
  }, [requestId]);

  const summary = useMemo(() => {
    if (!data) return null;

    const hasBill = data.bill?.default_yuan != null;
    const hasEnergy = data.energy?.default_kwh != null;
    const hasEstimate = hasBill && hasEnergy;
    const missingInputs = extractNeededInputs(data);

    const hasNewContract =
      !!data.result_state ||
      typeof data.save_allowed === "boolean" ||
      !!data.user_status_title ||
      !!data.user_status_message ||
      (data.next_input_labels?.length || 0) > 0;

    let reviewStatus = "结果可靠";
    let primaryMessage = "";
    let canSave = hasEstimate;

    if (hasNewContract) {
      reviewStatus = data.user_status_title || mapStateToTitle(data.result_state) || reviewStatus;
      primaryMessage = data.user_status_message || "";
      if (missingInputs.length > 0) {
        primaryMessage = `还缺少：${missingInputs.join("、")}。`;
      }
      if (typeof data.save_allowed === "boolean") {
        canSave = data.save_allowed;
      }
      if (!hasEstimate && !primaryMessage) {
        primaryMessage = "暂时无法估算电费，请补充关键参数或重新拍摄铭牌。";
      }
    } else {
      const diagnosisNeedsReview = !!data.diagnosis_mode && data.diagnosis_mode !== "confident";
      if (data.success === false) {
        reviewStatus = "需要补充信息";
        primaryMessage = "识别结果不完整，请补充信息或重新拍摄铭牌。";
      } else if (data.fallback_required === true) {
        reviewStatus = "建议复核";
        primaryMessage = "当前结果触发兜底估算，建议补充关键参数后复核。";
      } else if (diagnosisNeedsReview) {
        reviewStatus = "建议复核";
        primaryMessage = "当前识别需要复核，请补充关键信息后重试。";
      } else if (!hasEstimate) {
        reviewStatus = "需要补充信息";
        primaryMessage = "暂时无法估算电费，请补充关键参数或重新拍摄铭牌。";
      } else if (isLowConfidence(data.confidence)) {
        reviewStatus = "建议复核";
      }
      if (missingInputs.length > 0) {
        primaryMessage = `还缺少：${missingInputs.join("、")}。`;
      }
    }

    return {
      deviceLabel: estimateDeviceLabel(data),
      acType: acTypeLabel(data),
      confidenceMessage: confidenceHint(data.confidence),
      algorithmText: algorithmLabel(data.algorithm_path, data.detected_device_type || data.device_type),
      reviewStatus,
      primaryMessage,
      hasEstimate,
      canSave
    };
  }, [data]);

  async function onSave() {
    if (!summary?.canSave) return;
    setSaveMsg("");
    setSaving(true);
    try {
      await saveEstimateToLedger(requestId);
      setSaveMsg("已保存到账本");
      router.push("/ledger");
    } catch (e) {
      setSaveMsg(e instanceof Error ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <section className="card">
        <div className="actions" style={{ justifyContent: "space-between", alignItems: "center" }}>
          <h1 style={{ margin: 0 }}>识别结果</h1>
          <div className="wattson-avatar">W</div>
        </div>
        <p className="muted">Wattson 判断：先看高费用设备，再做针对性排查。</p>
      </section>

      {err ? <p className="err">{err}</p> : null}

      {data && summary ? (
        <>
          <section className="card">
            <p>设备: <b>{summary.deviceLabel}</b></p>
            {summary.acType ? <p>空调类型: <b>{summary.acType}</b></p> : null}
            <p>预估月电费: <b>{formatYuan(data.bill?.default_yuan)}</b></p>
            <p>预估月耗电: <b>{formatKwh(data.energy?.default_kwh)}</b></p>
            <p>是否建议复核: <b>{summary.reviewStatus}</b></p>
            {summary.primaryMessage ? <p className="warn">{summary.primaryMessage}</p> : null}
            {summary.confidenceMessage ? <p className="warn">{summary.confidenceMessage}</p> : null}
            {data.device_mismatch_warning ? <p className="warn">{data.device_mismatch_warning}</p> : null}
          </section>

          <section className="card">
            <div className="actions">
              <button className="btn btn-main" disabled={saving || !summary.canSave} onClick={onSave} type="button">
                {saving ? "保存中..." : "保存到账本"}
              </button>
              <Link href="/upload" className="btn btn-lite">重新上传</Link>
              <Link href="/ledger" className="btn btn-lite">查看账本</Link>
            </div>
            {!summary.canSave ? <p className="muted">当前结果暂不能保存到账本，请先补充关键信息。</p> : null}
            {saveMsg ? <p className="muted">{saveMsg}</p> : null}
          </section>

          <section className="card">
            <details>
              <summary className="muted">开发调试信息</summary>
              <p>request_id: {requestId}</p>
              <p>result_state: {data.result_state || "-"}</p>
              <p>save_allowed: {typeof data.save_allowed === "boolean" ? String(data.save_allowed) : "-"}</p>
              <p>device_type: {data.device_type || "-"}</p>
              <p>detected_device_type: {data.detected_device_type || "-"}</p>
              <p>algorithm_path: {data.algorithm_path || "-"}</p>
              <p>algorithm_readable: {summary.algorithmText}</p>
              <p>confidence: {data.confidence == null ? "-" : data.confidence.toFixed(4)}</p>
              <p>power_w: {data.power_w == null ? "-" : data.power_w.toFixed(2)}</p>
              <p>bill.default_yuan: {data.bill ? data.bill.default_yuan.toFixed(2) : "-"}</p>
              <p>energy.default_kwh: {data.energy ? data.energy.default_kwh.toFixed(3) : "-"}</p>
              <p>next_input_labels: {(data.next_input_labels || []).join(", ") || "-"}</p>
              <pre style={{ whiteSpace: "pre-wrap" }}>{data.ocr_text || data.match_text || "-"}</pre>
            </details>
          </section>
        </>
      ) : (
        <div className="card">加载中...</div>
      )}
    </div>
  );
}
