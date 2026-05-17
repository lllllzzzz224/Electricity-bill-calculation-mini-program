export type BillModel = {
  min_yuan: number;
  default_yuan: number;
  max_yuan: number;
};

export type EnergyModel = {
  min_kwh: number;
  default_kwh: number;
  max_kwh: number;
};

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
  bill?: BillModel | null;
  energy?: EnergyModel | null;
};

export type EstimateResponse = EstimateData;

export type ResultResponse = {
  success: boolean;
  request_id: string;
  data: EstimateData;
};

export type LedgerItem = {
  id: string;
  name: string;
  device_type: string;
  monthly_yuan?: number | null;
  monthly_kwh?: number | null;
  risk_level?: "low" | "medium" | "high" | "unknown";
  algorithm_path?: string | null;
  confidence?: number | null;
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

export type LedgerListResponse = {
  success: boolean;
  devices: LedgerItem[];
  summary: LedgerSummary;
};

export type AgentInsightsOutput = {
  headline: string;
  summary: string;
  insights: string[];
  actions: string[];
  warnings: string[];
  confidence_notes: string[];
};
