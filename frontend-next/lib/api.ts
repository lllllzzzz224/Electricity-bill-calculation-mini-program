import type {
  AgentAskCommunicationScripts,
  AgentAskContext,
  AgentAskRequest,
  AgentAskResponse,
  AgentInsightsOutput,
  EstimateResponse,
  LedgerListResponse,
  RagAdviceRequest,
  RagAdviceResponse,
  ResultResponse,
  WattsonAskResponse
} from "@/types/api";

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
  retrieved_contexts?: Record<string, unknown>[];
}): Promise<AgentInsightsOutput> {
  const res = await fetch(`${API_BASE_URL}/api/v1/agent/insights`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  return parseJson<AgentInsightsOutput>(res);
}

export async function getRagAdvice(payload: RagAdviceRequest): Promise<RagAdviceResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/rag/advice`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  return parseJson<RagAdviceResponse>(res);
}

const DEFAULT_SCRIPTS: AgentAskCommunicationScripts = {
  landlord: "您好，我想核对本月电价口径和分摊方式，方便确认账单。",
  roommate: "我们先记录一周高耗电设备使用时长，再一起核对结果。",
  self_note: "先复核铭牌字段，再记录 7 天使用时长，避免误判。"
};

const DEFAULT_FOLLOW_UP_QUESTIONS = [
  "为什么这个月电费更高？",
  "哪个设备最可疑？",
  "我该如何和房东沟通电价？"
];

function normalizeContexts(raw: unknown): AgentAskContext[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .map((item) => {
      if (!item || typeof item !== "object") return null;
      const obj = item as Record<string, unknown>;
      const source = typeof obj.source === "string" ? obj.source : "unknown";
      const title = typeof obj.title === "string" ? obj.title : source;
      const content = typeof obj.content === "string" ? obj.content : "";
      const score = typeof obj.score === "number" ? obj.score : 0;
      return { source, title, content, score };
    })
    .filter((x): x is AgentAskContext => !!x);
}

function normalizeScripts(raw: unknown): AgentAskCommunicationScripts {
  if (!raw || typeof raw !== "object") return DEFAULT_SCRIPTS;
  const obj = raw as Record<string, unknown>;
  return {
    landlord: typeof obj.landlord === "string" ? obj.landlord : DEFAULT_SCRIPTS.landlord,
    roommate: typeof obj.roommate === "string" ? obj.roommate : DEFAULT_SCRIPTS.roommate,
    self_note: typeof obj.self_note === "string" ? obj.self_note : DEFAULT_SCRIPTS.self_note
  };
}

function normalizeStringList(raw: unknown, max = 3): string[] {
  if (!Array.isArray(raw)) return [];
  const out: string[] = [];
  for (const item of raw) {
    const text = String(item ?? "").trim();
    if (text && !out.includes(text)) out.push(text);
    if (out.length >= max) break;
  }
  return out;
}

function fallbackAnswer(question: string): string {
  if (question.includes("房东") || question.includes("电价")) {
    return "建议先和房东确认电价口径（单价、阶梯、分摊方式）并保留截图。";
  }
  if (question.includes("可疑") || question.includes("设备")) {
    return "建议先从账本月费用最高的设备开始排查，再补拍铭牌复核关键字段。";
  }
  if (question.includes("置信") || question.includes("靠谱")) {
    return "这次识别可用于初步估算，但仍建议复核关键字段后再定结论。";
  }
  return "当前证据不足以给出确定结论，建议先补拍清晰铭牌并完善关键字段。";
}

function normalizeAskResponse(parsed: AgentAskResponse, question: string): WattsonAskResponse {
  return {
    success: Boolean(parsed.success),
    mode: parsed.mode || "fallback",
    answer: parsed.answer || fallbackAnswer(question),
    suggested_actions: normalizeStringList(parsed.suggested_actions, 3),
    communication_scripts: normalizeScripts(parsed.communication_scripts),
    used_contexts: normalizeContexts(parsed.used_contexts),
    confidence_note: parsed.confidence_note || "",
    follow_up_questions: normalizeStringList(parsed.follow_up_questions, 3),
    debug: parsed.debug || { provider: "unknown", fallback_used: false, temperature: null }
  };
}

export async function askWattson(payload: AgentAskRequest): Promise<WattsonAskResponse> {
  try {
    const res = await fetch(`${API_BASE_URL}/api/v1/agent/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: payload.question,
        ledger_summary: payload.ledger_summary ?? null,
        devices: payload.devices ?? [],
        tenant_context: payload.tenant_context ?? null,
        recent_result: payload.recent_result ?? null,
        top_k: payload.top_k ?? 5
      })
    });
    const parsed = await parseJson<AgentAskResponse>(res);
    return normalizeAskResponse(parsed, payload.question);
  } catch (_) {
    return {
      success: true,
      mode: "fallback",
      answer: fallbackAnswer(payload.question),
      suggested_actions: [
        "补拍设备铭牌，保证关键字段清晰可见",
        "记录 7 天使用时长并与账本对比",
        "与房东确认电价和分摊规则"
      ],
      communication_scripts: DEFAULT_SCRIPTS,
      used_contexts: [],
      confidence_note: "当前已使用本地兜底建议，请先完成复核再下结论。",
      follow_up_questions: DEFAULT_FOLLOW_UP_QUESTIONS,
      debug: { provider: "fallback", fallback_used: true, temperature: null }
    };
  }
}
