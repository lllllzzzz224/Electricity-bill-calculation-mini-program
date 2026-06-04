"use client";

import { useState } from "react";

export function TenantScriptCard({ script }: { script: string }) {
  const [copied, setCopied] = useState(false);

  async function copyScript() {
    try {
      await navigator.clipboard.writeText(script);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch (_) {
      setCopied(false);
    }
  }

  return (
    <section className="card">
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center" }}>
        <h3>可直接发送的话术</h3>
        <button className="btn btn-lite" type="button" onClick={copyScript}>
          {copied ? "已复制" : "复制话术"}
        </button>
      </div>
      <p>{script || "当前暂无可发送的话术。请先完成设备账本录入。"}</p>
    </section>
  );
}
