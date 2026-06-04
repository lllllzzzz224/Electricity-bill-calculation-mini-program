export type BillModel = { min_yuan: number; default_yuan: number; max_yuan: number };
export type EnergyModel = { min_kwh: number; default_kwh: number; max_kwh: number };

export type EstimateData = {
  success: boolean;
  request_id: string;
  device_type?: string | null;
  detected_device_type?: string | null;
  power_w?: number | null;
  confidence?: number | null;
  algorithm_path?: string | null;
  match_text?: string | null;
  ocr_text?: string | null;
  message?: string | null;
  fallback_required?: boolean;
  device_mismatch_warning?: string | null;
  diagnosis_mode?: "confident" | "needs_review" | "needs_user_input" | "fallback" | null;
  user_visible_status?: string | null;
  result_state?: "usable" | "usable_with_review" | "needs_user_input" | "fallback_required" | "failed" | null;
  save_allowed?: boolean;
  user_status_title?: string | null;
  user_status_message?: string | null;
  review_reasons?: string[];
  recommended_next_input?: string[];
  next_input_codes?: string[];
  next_input_labels?: string[];
  user_visible_warnings?: string[];
  bill?: BillModel | null;
  energy?: EnergyModel | null;
};

export type EstimateResponse = EstimateData;
export type ResultResponse = { success: boolean; request_id: string; data: EstimateData };

export type LedgerItem = {
  id: string;
  name: string;
  device_type: string;
  monthly_yuan?: number | null;
  monthly_kwh?: number | null;
  risk_level?: "low" | "medium" | "high" | "unknown";
  algorithm_path?: string | null;
  confidence?: number | null;
  fallback_required?: boolean;
  needs_user_input?: boolean;
  diagnosis_mode?: "confident" | "needs_review" | "needs_user_input" | "fallback" | null;
  user_visible_status?: string | null;
  review_reasons?: string[];
  recommended_next_input?: string[];
  user_visible_warnings?: string[];
};

export type LedgerSummary = {
  device_count: number;
  max_devices: number;
  total_monthly_kwh: number;
  total_monthly_yuan: number;
  highest_cost_device_id?: string | null;
  highest_cost_ratio?: number;
  has_low_confidence_items?: boolean;
};

export type LedgerListResponse = { success: boolean; devices: LedgerItem[]; summary: LedgerSummary };
export type Severity = "low" | "medium" | "high" | "unknown";
export type AgentMode = "reliable" | "investigate";

export type AgentVerdict = { title: string; severity: Severity; one_sentence: string };
export type AgentCostKiller = {
  device_id?: string | null;
  device_name?: string | null;
  monthly_yuan?: number | null;
  share_ratio?: number | null;
  reason: string;
};
export type AgentEvidenceItem = { label: string; value: string; reason: string };
export type AgentNextAction = { priority: number; action: string; why: string };
export type AgentRagReference = { source: string; title: string; used_for: string };
export type AgentDebug = { provider: string; fallback_used: boolean; temperature?: number | null };
export type CommunicationScripts = { landlord: string; roommate: string; self_check: string };

export type AgentInsightsOutput = {
  verdict: AgentVerdict;
  cost_killer: AgentCostKiller;
  evidence: AgentEvidenceItem[];
  next_actions: AgentNextAction[];
  tenant_script: string;
  confidence_note: string;
  rag_references: AgentRagReference[];
  debug: AgentDebug;
  wattson_status?: string | null;
  mode?: AgentMode | null;
  suspect_summary?: string | null;
  qa_answers?: Record<string, string>;
  communication_scripts?: CommunicationScripts | null;
};

export type RagRetrievedContext = { source: string; title: string; content: string; score: number };
export type RagAdviceResponse = {
  success: boolean;
  retrieved_contexts: RagRetrievedContext[];
  headline: string;
  summary: string;
  actions: string[];
  warnings: string[];
  provider: string;
  fallback_used: boolean;
};
export type RagAdviceRequest = {
  device_type: string;
  monthly_yuan: number;
  monthly_kwh: number;
  risk_level: string;
  question?: string;
  city?: string;
  tenant_context?: Record<string, unknown>;
};

export type AgentAskMode = "direct_answer" | "diagnosis" | "needs_more_info" | "fallback";
export type AgentAskCommunicationScripts = { landlord: string; roommate: string; self_note: string };
export type AgentAskContext = { source: string; title: string; content: string; score: number };
export type AgentAskDebug = { provider: string; fallback_used: boolean; temperature?: number | null };
export type AgentAskRequest = {
  question: string;
  ledger_summary?: Record<string, unknown> | null;
  devices?: Record<string, unknown>[];
  tenant_context?: Record<string, unknown> | null;
  recent_result?: Record<string, unknown> | null;
  top_k?: number;
};
export type AgentAskResponse = {
  success: boolean;
  mode: AgentAskMode;
  answer: string;
  suggested_actions: string[];
  communication_scripts: AgentAskCommunicationScripts;
  used_contexts: AgentAskContext[];
  confidence_note: string;
  follow_up_questions: string[];
  debug: AgentAskDebug;
};

export type QaAskRequest = {
  question: string;
  ledger_summary?: Record<string, unknown>;
  devices?: Record<string, unknown>[];
  tenant_context?: Record<string, unknown>;
};

export type QaAskContext = {
  source: string;
  title: string;
  content?: string;
  score?: number;
};

export type QaAskResponse = {
  success: boolean;
  answer?: string;
  summary?: string;
  actions?: string[];
  suggested_actions?: string[];
  confidence_note?: string;
  retrieved_contexts?: QaAskContext[];
};

export type WattsonAskResponse = AgentAskResponse;
