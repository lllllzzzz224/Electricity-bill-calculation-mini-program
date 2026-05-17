import type { AgentInsightsOutput, LedgerListResponse, ResultResponse, EstimateResponse } from "@/types/api";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8790";

async function parseJson<T>(res: Response): Promise<T> {
  const data = await res.json();
  if (!res.ok) {
    const msg = data?.detail?.message || data?.message || `HTTP ${res.status}`;
    throw new Error(msg);
  }
  return data as T;
}

export async function getLedgerDevices(): Promise<LedgerListResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/ledger/devices`, { cache: "no-store" });
  return parseJson<LedgerListResponse>(res);
}

export async function estimateWithImage(fd: FormData): Promise<EstimateResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/prototype/estimate`, {
    method: "POST",
    body: fd
  });
  return parseJson<EstimateResponse>(res);
}

export async function getResultById(requestId: string): Promise<ResultResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/prototype/result/${encodeURIComponent(requestId)}`, {
    cache: "no-store"
  });
  return parseJson<ResultResponse>(res);
}

export async function saveEstimateToLedger(requestId: string): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/v1/ledger/devices`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ estimate_result: { request_id: requestId } })
  });
  await parseJson(res);
}

export async function deleteLedgerDevice(deviceId: string): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/v1/ledger/devices/${encodeURIComponent(deviceId)}`, {
    method: "DELETE"
  });
  await parseJson(res);
}

export async function clearLedgerDevices(): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/v1/ledger/devices`, { method: "DELETE" });
  await parseJson(res);
}

export async function getAgentInsights(payload: {
  ledger_summary: Record<string, unknown>;
  devices: Record<string, unknown>[];
  rule_insights?: string[];
  tenant_context?: Record<string, unknown>;
}): Promise<AgentInsightsOutput> {
  const res = await fetch(`${API_BASE_URL}/api/v1/agent/insights`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  return parseJson<AgentInsightsOutput>(res);
}
