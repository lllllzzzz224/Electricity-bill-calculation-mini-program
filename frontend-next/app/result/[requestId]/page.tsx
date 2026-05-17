"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getResultById, saveEstimateToLedger } from "@/lib/api";
import type { EstimateData } from "@/types/api";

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
      .catch((e) => setErr(e instanceof Error ? e.message : "加载失败"));
  }, [requestId]);

  async function onSave() {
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
      <h1>识别结果</h1>
      <div className="actions" style={{ marginBottom: 12 }}>
        <Link href="/upload" className="btn btn-lite">重新上传</Link>
        <Link href="/ledger" className="btn btn-lite">查看账本</Link>
      </div>
      {err ? <p className="err">{err}</p> : null}
      {data ? (
        <>
          <div className="card">
            <h3>结果信息</h3>
            <p>request_id: {requestId}</p>
            <p>device_type: {data.device_type || "-"}</p>
            <p>detected_device_type: {data.detected_device_type || "-"}</p>
            <p>algorithm_path: {data.algorithm_path || "-"}</p>
            <p>confidence: {data.confidence == null ? "-" : data.confidence.toFixed(4)}</p>
            <p>power_w: {data.power_w == null ? "-" : data.power_w.toFixed(2)}</p>
            <p className="warn">{data.device_mismatch_warning || ""}</p>
          </div>
          <div className="card">
            <h3>电费与能耗</h3>
            <p>bill.default_yuan: {data.bill ? `¥ ${data.bill.default_yuan.toFixed(2)}` : "-"}</p>
            <p>bill.range: {data.bill ? `¥ ${data.bill.min_yuan.toFixed(2)} ~ ¥ ${data.bill.max_yuan.toFixed(2)}` : "-"}</p>
            <p>energy.default_kwh: {data.energy ? `${data.energy.default_kwh.toFixed(3)} kWh` : "-"}</p>
            <p>energy.range: {data.energy ? `${data.energy.min_kwh.toFixed(3)} ~ ${data.energy.max_kwh.toFixed(3)} kWh` : "-"}</p>
          </div>
          <div className="card">
            <h3>OCR 文本</h3>
            <pre style={{ whiteSpace: "pre-wrap" }}>{data.ocr_text || data.match_text || "-"}</pre>
          </div>
          <div className="card">
            <button className="btn btn-main" disabled={saving} onClick={onSave} type="button">
              {saving ? "保存中..." : "保存到账本"}
            </button>
            {saveMsg ? <p className="muted">{saveMsg}</p> : null}
          </div>
        </>
      ) : (
        <div className="card">加载中...</div>
      )}
    </div>
  );
}
